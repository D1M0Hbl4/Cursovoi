"""Валидация оценщика дисперсии Аллана на синтетике с известными параметрами."""

from __future__ import annotations

import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from imu_noise.allan import adev, estimate_noise, segment_ci
from imu_noise.noise_model import NoiseParams, synthesize

FIG = pathlib.Path("results/figures")
TAB = pathlib.Path("results/tables")
FIG.mkdir(parents=True, exist_ok=True)
TAB.mkdir(parents=True, exist_ok=True)

CASES = {
    "mems_a": dict(arw=3.0e-4, rrw=2.0e-5),
    "mems_b": dict(arw=2.0e-3, rrw=1.0e-4),
}
FS = 200.0
DURATION = 3600.0
SEEDS = range(10)


def main() -> None:
    rows = []
    curves = {}

    for name, params in CASES.items():
        for seed in SEEDS:
            cfg = NoiseParams(fs=FS, duration=DURATION, seed=seed, **params)
            _, x = synthesize(cfg)
            taus, sigmas = adev(x, FS)
            est = estimate_noise(taus, sigmas, arw_window=(0.05, 1.0), rrw_window=(100.0, 1000.0))
            rows.append(
                {
                    "case": name,
                    "seed": seed,
                    "arw_true": params["arw"],
                    "arw_est": est.arw,
                    "arw_rel_err": est.arw / params["arw"] - 1.0,
                    "rrw_true": params["rrw"],
                    "rrw_est": est.rrw,
                    "rrw_rel_err": est.rrw / params["rrw"] - 1.0,
                    "slope_low": est.slope_low,
                    "slope_high": est.slope_high,
                }
            )
            if seed == 0:
                lo, hi = segment_ci(x, FS, taus, segments=8)
                curves[name] = (taus, sigmas, lo, hi)

    df = pd.DataFrame(rows)
    df.to_csv(TAB / "01_synthetic_validation.csv", index=False)

    summary = (
        df.groupby("case")
        .agg(
            arw_err_mean=("arw_rel_err", "mean"),
            arw_err_std=("arw_rel_err", "std"),
            rrw_err_mean=("rrw_rel_err", "mean"),
            rrw_err_std=("rrw_rel_err", "std"),
        )
        .reset_index()
    )
    summary.to_csv(TAB / "01_synthetic_summary.csv", index=False)

    fig, axes = plt.subplots(1, len(CASES), figsize=(11, 4.4))
    for ax, (name, (taus, sigmas, lo, hi)) in zip(axes, curves.items()):
        p = CASES[name]
        ax.loglog(taus, sigmas, "o", ms=3, label="оценка ADEV")
        ax.fill_between(taus, lo, hi, color="C0", alpha=0.2, label="95% ДИ по сегментам")
        ax.loglog(taus, p["arw"] / np.sqrt(taus), "--", color="C3", label="модель ARW")
        ax.loglog(taus, p["rrw"] * np.sqrt(taus / 3.0), "-.", color="C2", label="модель RRW")
        ax.set_xlabel(r"$\tau$, с")
        ax.set_ylabel(r"$\sigma(\tau)$")
        ax.set_title(f"{name}: ARW={p['arw']:.1e}, RRW={p['rrw']:.1e}")
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "01_adev_synthetic.png", dpi=160)

    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
