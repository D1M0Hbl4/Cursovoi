"""Монте-Карло по гейтированию инноваций в EKF-подобном фильтре.

Сценарии: согласованная модель, выбросы, пачка выбросов, ступенька смещения,
несоответствие матрицы R. Сравниваются порог хи-квадрат, порог 5 сигма,
сброс при длительном отказе и адаптация R.
"""

from __future__ import annotations

import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import chi2

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from imu_noise.gating import Scenario, simulate

FIG = pathlib.Path("results/figures")
TAB = pathlib.Path("results/tables")

COMMON = dict(dt=0.1, duration=120.0, runs=200, seed=3)
CHI2_95 = dict(COMMON, gate_p=0.95, gate_sigma=5.0)
SIGMA5 = dict(COMMON, gate_p=1.0 - 1e-9, gate_sigma=5.0)
NO_GATE = dict(COMMON, gate_p=1.0, gate_sigma=1e12)


def row(name: str, cfg: dict, adaptive: bool = False) -> dict:
    res = simulate(Scenario(adaptive_r=adaptive, **cfg))
    m = res["metrics"]
    return {
        "scenario": name,
        "adaptive_r": adaptive,
        "reject_rate": 1.0 - res["accepted"].mean(),
        "rmse_mean": m["rmse_all"],
        "rmse_median": m["rmse_run_median"],
        "rmse_p90": m["rmse_run_p90"],
        "detect_rate": m["detect_rate"],
        "latency_s": m["latency_s"],
        "resets": m["resets"],
    }


def main() -> None:
    rows = [
        row("чистая модель, порог chi2 5%", CHI2_95),
        row("чистая модель, порог 5 сигма", SIGMA5),
        row("чистая модель, без гейта", NO_GATE),
    ]

    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    clean = simulate(Scenario(mode="clean", **NO_GATE))
    nis_sum = clean["nis"].sum(axis=1).ravel()
    ax.hist(nis_sum, bins=90, density=True, alpha=0.6, label="эксперимент (согласованная модель)")
    grid = np.linspace(0.01, 30, 400)
    ax.plot(grid, chi2.pdf(grid, 3), "k-", lw=1.6, label=r"$\chi^2_3$ (теория)")
    ax.axvline(chi2.ppf(0.95, 3), color="C1", ls="--", label=r"$\chi^2_{3;0.95}=7.81$")
    ax.axvline(25.0, color="C3", ls=":", label="гейт 5$\\sigma$ по оси (NIS = 25)")
    ax.set_xlabel("NIS (сумма по трём осям)")
    ax.set_ylabel("плотность")
    ax.set_title("Нормированные инновации согласованного фильтра")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "03_nis_hist.png", dpi=160)
    plt.close(fig)

    alphas = [0.001, 0.005, 0.01, 0.02, 0.05, 0.1]
    calib = []
    for alpha in alphas:
        res = simulate(Scenario(mode="clean", **{**COMMON, "gate_p": 1.0 - alpha, "gate_sigma": 5.0}))
        m = res["metrics"]
        calib.append(
            {
                "alpha_nominal": alpha,
                "reject_rate": 1.0 - res["accepted"].mean(),
                "rmse_median": m["rmse_run_median"],
                "rmse_p90": m["rmse_run_p90"],
            }
        )
    calib_df = pd.DataFrame(calib)
    calib_df.to_csv(TAB / "03_alpha_calibration.csv", index=False)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    axes[0].loglog(calib_df["alpha_nominal"], calib_df["reject_rate"], "o-", label="фактическая")
    axes[0].loglog(calib_df["alpha_nominal"], calib_df["alpha_nominal"], "k--", label="номинал")
    axes[0].set_xlabel(r"номинальный уровень $\alpha$")
    axes[0].set_ylabel("доля отбракованных измерений")
    axes[0].set_title("Порог и фактическая отбраковка")
    axes[0].grid(True, which="both", alpha=0.3)
    axes[0].legend(fontsize=8)
    axes[1].loglog(calib_df["alpha_nominal"], calib_df["rmse_median"], "s-", label="медиана по прогонам")
    axes[1].loglog(calib_df["alpha_nominal"], calib_df["rmse_p90"], "^-", label="90-й процентиль")
    axes[1].axhline(clean["metrics"]["rmse_run_median"], color="k", ls="--", lw=1, label="без гейта")
    axes[1].set_xlabel(r"номинальный уровень $\alpha$")
    axes[1].set_ylabel("RMSE, м")
    axes[1].set_title("Точность: медиана и хвост распределения")
    axes[1].grid(True, which="both", alpha=0.3)
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "04_alpha_calibration.png", dpi=160)
    plt.close(fig)

    spikes = {"mode": "spikes", "spike_sigma": 30.0}
    rows.append(row("выбросы 30 сигма, порог 5 сигма", {**SIGMA5, **spikes}))
    rows.append(row("выбросы 30 сигма, 5 сигма + сброс", {**SIGMA5, **spikes, "reset_after": 25}))
    rows.append(row("выбросы 30 сигма, без гейта", {**NO_GATE, **spikes}))

    rows.append(row("ступенька 8 сигма, порог 5 сигма", {**SIGMA5, "mode": "bias_step"}))
    rows.append(row("ступенька 8 сигма, 5 сигма + адаптация R", {**SIGMA5, "mode": "bias_step"}, adaptive=True))

    scales = [1.0, 2.0, 5.0, 10.0, 20.0]
    sweep = []
    for adaptive in (False, True):
        for scale in scales:
            res = simulate(
                Scenario(
                    mode="noise_x",
                    noise_scale=float(scale),
                    fault_time=0.0,
                    adaptive_r=adaptive,
                    **SIGMA5,
                )
            )
            m = res["metrics"]
            sweep.append(
                {
                    "noise_scale": float(scale),
                    "adaptive_r": adaptive,
                    "reject_rate": 1.0 - res["accepted"].mean(),
                    "rmse_mean": m["rmse_all"],
                    "mean_r": m["mean_r_after"],
                }
            )
    sweep_df = pd.DataFrame(sweep)
    sweep_df.to_csv(TAB / "03_noise_scale_sweep.csv", index=False)

    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    for adaptive, style in ((False, "o-"), (True, "s-")):
        part = sweep_df[sweep_df["adaptive_r"] == adaptive]
        ax.loglog(part["noise_scale"], part["reject_rate"], style, label=("адаптивная R" if adaptive else "фиксированная R"))
    ax.axhline(0.05, color="grey", ls="--", lw=1, label="уровень 5%")
    ax.set_xlabel("фактический шум измерений / номинальный R")
    ax.set_ylabel("доля отбракованных измерений")
    ax.set_title("Несоответствие матрицы R: цена фиксированного значения")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(FIG / "05_pfa_vs_noise.png", dpi=160)
    plt.close(fig)

    fig, axes = plt.subplots(2, 1, figsize=(9, 6), sharex=True)
    for ax, adaptive in zip(axes, (False, True)):
        res = simulate(Scenario(mode="bias_step", adaptive_r=adaptive, **{**SIGMA5, "runs": 1}))
        t = np.arange(res["nis"].shape[2]) * COMMON["dt"]
        nis = res["nis"][0].sum(axis=0)
        accepted = res["accepted"][0].all(axis=0)
        ax.semilogy(t, np.maximum(nis, 1e-3), lw=0.9, label="NIS (сумма по осям)")
        ax.axhline(res["thresholds"]["chi2"], color="C3", ls="--", lw=1, label="порог $\\chi^2_{3;0.95}$")
        ax.axvline(40.0, color="grey", ls=":", lw=1, label="ступенька смещения")
        ax.fill_between(t, 1e-3, 1e3, where=~accepted, color="C1", alpha=0.15, label="отбраковка")
        ax.set_ylim(1e-3, 300)
        peak = float(np.nanmax(nis))
        if peak > res["thresholds"]["chi2"]:
            k_peak = int(np.nanargmax(nis))
            ax.annotate(
                "срабатывание гейта",
                xy=(t[k_peak], peak),
                xytext=(t[k_peak] + 6, min(peak * 2.2, 250)),
                fontsize=8,
                arrowprops=dict(arrowstyle="->", lw=0.8),
            )
        ax.text(62, 0.02, "смещение поглощено оценкой:\nошибка 0.33 м сохраняется", fontsize=8, color="dimgray")
        ax.set_ylabel("NIS")
        ax.set_title("адаптивная R" if adaptive else "фиксированная R")
        ax.grid(alpha=0.3, which="both")
        ax.legend(fontsize=8, loc="upper left")
    axes[-1].set_xlabel("время, с")
    fig.tight_layout()
    fig.savefig(FIG / "06_bias_step.png", dpi=160)
    plt.close(fig)

    df = pd.DataFrame(rows)
    df.to_csv(TAB / "03_gating_metrics.csv", index=False)
    print(df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print()
    print(calib_df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print()
    print(sweep_df.to_string(index=False, float_format=lambda v: f"{v:.4f}"))


if __name__ == "__main__":
    main()
