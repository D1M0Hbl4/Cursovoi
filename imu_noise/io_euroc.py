"""Чтение данных IMU в формате EuRoC MAV (mav0/imu0)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml


@dataclass
class ImuRecord:
    t: np.ndarray
    gyro: np.ndarray
    accel: np.ndarray

    @property
    def fs(self) -> float:
        dt = np.median(np.diff(self.t))
        return float(1.0 / dt)

    @property
    def duration(self) -> float:
        return float(self.t[-1] - self.t[0])


def read_imu_csv(path: str | Path) -> ImuRecord:
    data = np.loadtxt(path, delimiter=",", comments="#", ndmin=2)
    if data.shape[1] < 7:
        raise ValueError(f"ожидалось 7 колонок, получено {data.shape[1]}")
    t_ns = data[:, 0]
    t = (t_ns - t_ns[0]) * 1e-9
    gyro = data[:, 1:4]
    accel = data[:, 4:7]
    return ImuRecord(t=t, gyro=gyro, accel=accel)


def read_sensor_yaml(path: str | Path) -> dict:
    with open(path, "r", encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    imu = doc.get("imu0", doc)
    aliases = {
        "gyro_noise_density": ("gyroscope_noise_density", "gyro_noise_density"),
        "gyro_random_walk": ("gyroscope_random_walk", "gyro_random_walk"),
        "accel_noise_density": ("accelerometer_noise_density", "accel_noise_density"),
        "accel_random_walk": ("accelerometer_random_walk", "accel_random_walk"),
        "rate_hz": ("rate_hz", "update_rate"),
    }
    out = {}
    for key, names in aliases.items():
        for name in names:
            if name in imu:
                out[key] = float(imu[name])
                break
    return out


def finite_difference_noise(x: np.ndarray, fs: float) -> tuple[float, float]:
    """Оценка плотности белого шума по первым разностям.

    Для белого шума Var(x[k+1]-x[k]) = 2 * sigma_sample^2, а медленный дрейф
    и движение аппарата на такой разности почти не сказываются, поэтому оценка
    устойчива и на полётных записях.
    """
    d = np.diff(np.asarray(x, dtype=float))
    sigma_sample = np.std(d, ddof=1) / np.sqrt(2.0)
    density = sigma_sample / np.sqrt(fs)
    return float(density), float(sigma_sample)
