"""Графики инноваций EKF2 по логу PX4 (.ulg).

Скрипт не привязан к версии прошивки: он перебирает те поля
estimator_innovation_test_ratios, которые реально есть в логе.
Отношение > 1 означает, что измерение отбраковано гейтом.

Пример:
    python3 scripts/px4/plot_innovations.py log.ulg --out results/figures
"""

from __future__ import annotations

import argparse
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

try:
    from pyulog import ULog
except ImportError as exc:  # pragma: no cover
    raise SystemExit("нужен pyulog: pip install pyulog") from exc

SKIP = {"timestamp", "timestamp_sample", "counter", "seq"}


def load_ratios(path: pathlib.Path):
    ulog = ULog(str(path))
    data = ulog.get_dataset("estimator_innovation_test_ratios").data
    t0 = data["timestamp"][0]
    t = (data["timestamp"] - t0) * 1e-6
    series = {}
    for key, values in data.items():
        if key in SKIP:
            continue
        arr = np.asarray(values, dtype=float)
        if arr.ndim == 1 and arr.size == t.size and np.isfinite(arr).any():
            series[key] = arr
    return t, series, ulog


def plot(t, series, out_dir: pathlib.Path, stem: str) -> None:
    keys = sorted(series)
    if not keys:
        raise SystemExit("в логе нет полей с тестовыми отношениями инноваций")

    cols = 3
    rows = int(np.ceil(len(keys) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(13, 2.4 * rows), sharex=True, squeeze=False)

    for ax, key in zip(axes.ravel(), keys):
        y = series[key]
        ax.plot(t, y, lw=0.8)
        ax.axhline(1.0, color="C3", ls="--", lw=1)
        ax.set_title(key, fontsize=9)
        ax.grid(alpha=0.3)
        ax.set_ylim(0, max(2.0, float(np.nanpercentile(y, 99.5)) * 1.1))

    for ax in axes.ravel()[len(keys):]:
        ax.axis("off")

    for ax in axes[-1]:
        ax.set_xlabel("время, с")

    fig.suptitle("EKF2: отношение инновации к порогу (> 1 — отбраковка)", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    out = out_dir / f"{stem}_innovations.png"
    fig.savefig(out, dpi=150)
    print(f"сохранено: {out}")


def summarize(t, series) -> None:
    print(f"{'поле':28s} {'>1, %':>7s} {'медиана':>9s} {'p99':>9s}")
    for key in sorted(series):
        y = series[key]
        frac = 100.0 * float(np.mean(y > 1.0))
        print(f"{key:28s} {frac:7.2f} {np.median(y):9.2f} {np.percentile(y, 99):9.2f}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("log", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("results/figures"))
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    t, series, ulog = load_ratios(args.log)
    print(f"лог: {args.log.name}, длительность {t[-1]:.1f} с, полей {len(series)}")
    summarize(t, series)
    plot(t, series, args.out, args.log.stem)


if __name__ == "__main__":
    main()
