"""Автоматический полёт в PX4 SITL: взлёт, квадрат, посадка.

Скрипт нужен, чтобы запись полёта была воспроизводимой: одна команда,
фиксированный маршрут, метки времени фаз для монтажа и разбора лога.

Запуск (PX4 SITL уже поднят, порты проброшены):

    python3 scripts/px4/fly_mission.py --url udpin:0.0.0.0:14550

Печатает фазы с метками времени, чтобы их можно было сопоставить с видео.
"""

from __future__ import annotations

import argparse
import math
import time

from pymavlink import mavutil

PX4_OFFBOARD = 6 << 16
PX4_AUTO_LAND = (4 << 16) | 6
POSITION_ONLY = 0x0FF8


def log(message: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {message}", flush=True)


def connect(url: str, timeout: float):
    master = mavutil.mavlink_connection(url)
    log(f"жду heartbeat на {url}")
    master.wait_heartbeat(timeout=timeout)
    log(f"связь есть: system={master.target_system}, component={master.target_component}")
    return master


def send_position(master, x: float, y: float, z: float, yaw: float = 0.0) -> None:
    master.mav.set_position_target_local_ned_send(
        0,
        master.target_system,
        master.target_component,
        mavutil.mavlink.MAV_FRAME_LOCAL_NED,
        POSITION_ONLY,
        x, y, z,
        0, 0, 0,
        0, 0, 0,
        yaw, 0,
    )


def stream(master, x: float, y: float, z: float, seconds: float,
           rate_hz: float = 20.0, injections=(), t0: float | None = None) -> None:
    period = 1.0 / rate_hz
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        send_position(master, x, y, z)
        master.mav.heartbeat_send(
            mavutil.mavlink.MAV_TYPE_GCS, mavutil.mavlink.MAV_AUTOPILOT_INVALID, 0, 0, 0
        )
        if t0 is not None:
            elapsed = time.monotonic() - t0
            for item in injections:
                if not item["done"] and elapsed >= item["at"]:
                    set_param(master, item["name"], item["value"])
                    item["done"] = True
        time.sleep(period)


def wait_command_ack(master, command: int, timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        msg = master.recv_match(type="COMMAND_ACK", blocking=True, timeout=0.5)
        if msg and msg.command == command:
            return msg.result == mavutil.mavlink.MAV_RESULT_ACCEPTED
    return False


def set_param(master, name: str, value: float, timeout: float = 3.0) -> None:
    log(f"параметр {name} = {value}")
    master.mav.param_set_send(
        master.target_system, master.target_component,
        name.encode(), float(value), mavutil.mavlink.MAV_PARAM_TYPE_REAL32,
    )
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        msg = master.recv_match(type="PARAM_VALUE", blocking=True, timeout=0.5)
        if msg and msg.param_id.rstrip("\x00") == name:
            log(f"подтверждено: {name} = {msg.param_value}")
            return


def arm(master, force: bool = False) -> None:
    log("арминг" + (" (принудительный)" if force else ""))
    master.mav.command_long_send(
        master.target_system, master.target_component,
        mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM, 0,
        1, 21196 if force else 0, 0, 0, 0, 0, 0,
    )
    if not wait_command_ack(master, mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM):
        raise SystemExit("арминг отклонён")


def set_offboard(master) -> None:
    log("переход в OFFBOARD")
    master.mav.set_mode_send(
        master.target_system,
        mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
        PX4_OFFBOARD,
    )
    time.sleep(1.0)


def land(master) -> None:
    log("посадка")
    master.mav.set_mode_send(
        master.target_system,
        mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
        PX4_AUTO_LAND,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="udpin:0.0.0.0:14550")
    parser.add_argument("--altitude", type=float, default=2.5, help="высота, м")
    parser.add_argument("--side", type=float, default=3.0, help="сторона квадрата, м")
    parser.add_argument("--timeout", type=float, default=60.0)
    parser.add_argument("--param", action="append", default=[], metavar="NAME=VALUE")
    parser.add_argument("--force-arm", action="store_true")
    parser.add_argument("--inject", action="append", default=[], metavar="NAME=VALUE@SECONDS")
    args = parser.parse_args()

    master = connect(args.url, args.timeout)

    for item in args.param:
        name, _, value = item.partition("=")
        set_param(master, name.strip(), float(value))

    injections = []
    for item in args.inject:
        spec, _, when = item.partition("@")
        name, _, value = spec.partition("=")
        injections.append({"name": name.strip(), "value": float(value), "at": float(when), "done": False})

    t0 = time.monotonic()
    log("прогрев потока setpoint перед OFFBOARD")
    stream(master, 0.0, 0.0, -args.altitude, seconds=3.0, injections=injections, t0=t0)

    arm(master, force=args.force_arm)
    set_offboard(master)

    log(f"набор высоты {args.altitude} м")
    stream(master, 0.0, 0.0, -args.altitude, seconds=6.0, injections=injections, t0=t0)

    s = args.side
    corners = [(s, 0.0), (s, s), (0.0, s), (0.0, 0.0)]
    for index, (x, y) in enumerate(corners, start=1):
        log(f"сторона {index}/4 -> x={x:.1f} y={y:.1f}")
        stream(master, x, y, -args.altitude, seconds=4.0, injections=injections, t0=t0)

    land(master)
    log("ожидание посадки")
    time.sleep(10.0)
    log("готово")


if __name__ == "__main__":
    main()
