"""Сравнение ошибки EKF2 относительно ground truth в двух прогонах SITL.

Нужен для демонстрации темы: при шуме GPS и фиксированной R часть измерений
отбраковывается, оценка уходит от истины; адаптация R возвращает наблюдения.

    python3 scripts/px4/compare_gt.py --baseline ... --modified ... --out ...
"""

from __future__ import annotations

import argparse
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pyulog import ULog


def load(path: pathlib.Path):
    ulog = ULog(str(path))
    est = ulog.get_dataset("vehicle_local_position").data
    truth = ulog.get_dataset("vehicle_local_position_groundtruth").data
    ratios = ulog.get_dataset("estimator_innovation_test_ratios").data

    t_est = (est["timestamp"] - est["timestamp"][0]) * 1e-6
    t_truth = (truth["timestamp"] - est["timestamp"][0]) * 1e-6

    x = np.asarray(est["x"], dtype=float)
    y = np.asarray(est["y"], dtype=float)
    z = np.asarray(est["z"], dtype=float)

    tx = np.interp(t_est, t_truth, np.asarray(truth["x"], dtype=float))
    ty = np.interp(t_est, t_truth, np.asarray(truth["y"], dtype=float))
    tz = np.interp(t_est, t_truth, np.asarray(truth["z"], dtype=float))

    flight = z < -0.5
    horiz = np.hypot(x - tx, y - ty)
    vert = np.abs(z - tz)

    ratio = np.asarray(ratios["gps_hpos[0]"], dtype=float)
    flight_seconds = float(t_est[flight][-1] - t_est[flight][0]) if flight.any() else 0.0

    return {
        "t": t_est,
        "horiz": horiz,
        "vert": vert,
        "flight": flight,
        "ratio": ratio,
        "horiz_rmse": float(np.sqrt(np.mean(horiz[flight] ** 2))) if flight.any() else float("nan"),
        "vert_rmse": float(np.sqrt(np.mean(vert[flight] ** 2))) if flight.any() else float("nan"),
        "reject_share": float(np.mean(ratio > 1.0)),
        "flight_seconds": flight_seconds,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=pathlib.Path, required=True)
    parser.add_argument("--modified", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("results/figures/sitl_gt_compare.png"))
    parser.add_argument("--label-baseline", default="фиксированная R")
    parser.add_argument("--label-modified", default="адаптивная R")
    args = parser.parse_args()

    base = load(args.baseline)
    mod = load(args.modified)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4))
    for run, label, style in ((base, args.label_baseline, "-"), (mod, args.label_modified, "--")):
        axes[0].plot(run["t"], np.where(run["flight"], run["horiz"], np.nan), style, lw=1.0, label=label)
    axes[0].set_xlabel("время, с")
    axes[0].set_ylabel("горизонтальная ошибка, м")
    axes[0].set_title("Ошибка оценки относительно ground truth")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)

    labels = [args.label_baseline, args.label_modified]
    values = [100 * base["reject_share"], 100 * mod["reject_share"]]
    axes[1].bar(labels, values, color=["C3", "C2"])
    axes[1].set_ylabel("отклонено инноваций GPS, %")
    axes[1].set_title("Использование GPS-позиции")
    axes[1].grid(alpha=0.3, axis="y")

    fig.tight_layout()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, dpi=160)
    print(f"сохранено: {args.out}")

    for name, run in (("baseline", base), ("modified", mod)):
        print(f"{name:9s} полёт {run['flight_seconds']:.1f} с, "
              f"RMSE гориз. {run['horiz_rmse']:.2f} м, верт. {run['vert_rmse']:.2f} м, "
              f"отбраковано {100 * run['reject_share']:.1f}%")


if __name__ == "__main__":
    main()
