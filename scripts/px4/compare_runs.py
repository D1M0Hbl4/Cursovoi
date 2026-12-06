"""Сравнение двух полётов SITL: путь и отбраковка инноваций GPS.

Пример:
    python3 scripts/px4/compare_runs.py \
        --baseline results/sitl/logs/.../10_41_46.ulg \
        --modified results/sitl/logs/.../10_45_18.ulg \
        --out results/figures/sitl_compare.png

Метрика отбраковки — доля отсчётов, где отношение инновации к порогу > 1
(то есть измерение отклонено гейтом EKF2) во время полёта.
"""

from __future__ import annotations

import argparse
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from pyulog import ULog


def dataset(ulog: ULog, name: str):
    try:
        return ulog.get_dataset(name).data
    except Exception:
        return None


def flight_mask(z: np.ndarray, threshold: float = -0.5) -> np.ndarray:
    """Маска полёта; при нескольких полётах в логе берётся самый длинный отрезок."""
    raw = z < threshold
    best = raw
    best_len = 0
    start = None
    for i, flag in enumerate(np.append(raw, False)):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if i - start > best_len:
                best_len = i - start
                best = np.zeros_like(raw)
                best[start:i] = True
            start = None
    return best


def load_flight(path: pathlib.Path):
    ulog = ULog(str(path))
    pos = dataset(ulog, "vehicle_local_position")
    ratios = dataset(ulog, "estimator_innovation_test_ratios")

    t_pos = (pos["timestamp"] - pos["timestamp"][0]) * 1e-6
    z = np.asarray(pos["z"], dtype=float)
    mask = flight_mask(z)

    result = {
        "t": t_pos,
        "x": np.asarray(pos["x"], dtype=float),
        "y": np.asarray(pos["y"], dtype=float),
        "z": z,
        "mask": mask,
        "ratios": {},
        "duration": float(t_pos[mask][-1] - t_pos[mask][0]) if mask.any() else 0.0,
    }

    if ratios is not None:
        t_r = (ratios["timestamp"] - pos["timestamp"][0]) * 1e-6
        bounds = np.searchsorted(t_r, [t_pos[mask][0], t_pos[mask][-1]]) if mask.any() else [0, 0]
        for key in ("gps_hpos[0]", "gps_hpos[1]", "gps_vpos"):
            if key in ratios:
                values = np.asarray(ratios[key], dtype=float)
                seg = values[bounds[0]:bounds[1]]
                if seg.size:
                    result["ratios"][key] = float(np.mean(seg > 1.0))
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=pathlib.Path, required=True)
    parser.add_argument("--modified", type=pathlib.Path, required=True)
    parser.add_argument("--out", type=pathlib.Path, default=pathlib.Path("results/figures/sitl_compare.png"))
    parser.add_argument("--label-baseline", default="порог 5σ (штатный)")
    parser.add_argument("--label-modified", default="порог 1σ")
    args = parser.parse_args()

    base = load_flight(args.baseline)
    mod = load_flight(args.modified)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))

    for run, label, style in ((base, args.label_baseline, "-"), (mod, args.label_modified, "--")):
        axes[0].plot(run["x"][run["mask"]], run["y"][run["mask"]], style, label=label)
    axes[0].set_xlabel("x, м")
    axes[0].set_ylabel("y, м")
    axes[0].set_title("Путь в локальной системе координат (EKF2)")
    axes[0].grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    axes[0].axis("equal")

    keys = ["gps_hpos[0]", "gps_hpos[1]", "gps_vpos"]
    width = 0.35
    idx = np.arange(len(keys))
    axes[1].bar(idx - width / 2, [100 * base["ratios"].get(k, 0.0) for k in keys], width, label=args.label_baseline)
    axes[1].bar(idx + width / 2, [100 * mod["ratios"].get(k, 0.0) for k in keys], width, label=args.label_modified)
    axes[1].set_xticks(idx, keys, fontsize=8)
    axes[1].set_ylabel("отбраковано, % полёта")
    axes[1].set_title("Доля отклонённых измерений GPS")
    axes[1].grid(alpha=0.3, axis="y")
    axes[1].legend(fontsize=8)

    fig.tight_layout()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out, dpi=160)
    print(f"сохранено: {args.out}")

    for name, run in (("baseline", base), ("modified", mod)):
        print(f"{name:9s} полёт {run['duration']:.1f} с, " +
              ", ".join(f"{k}: {100 * v:.1f}%" for k, v in run["ratios"].items()))


if __name__ == "__main__":
    main()
