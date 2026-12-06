"""Дисперсия Аллана по реальной записи EuRoC: границы применимости метода."""

from __future__ import annotations

import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.signal import welch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from imu_noise.allan import adev, estimate_noise, local_slope
from imu_noise.io_euroc import finite_difference_noise, read_imu_csv, read_sensor_yaml
from imu_noise.noise_model import NoiseParams, synthesize

FIG = pathlib.Path("results/figures")
TAB = pathlib.Path("results/tables")
SEQ = pathlib.Path("data/V1_01_easy/mav0/imu0")
AXES = ("x", "y", "z")


def hf_noise_floor(x: np.ndarray, fs: float, band: tuple[float, float] = (40.0, 60.0)) -> float:
    f, pxx = welch(x - x.mean(), fs=fs, nperseg=2048, noverlap=1024, detrend="linear")
    mask = (f >= band[0]) & (f < band[1])
    return float(np.sqrt(np.median(pxx[mask])))


def main() -> None:
    imu = read_imu_csv(SEQ / "data.csv")
    fs = imu.fs
    meta = read_sensor_yaml(SEQ / "sensor.yaml")
    published = meta["gyro_noise_density"]

    print(f"частота {fs:.2f} Гц, длительность {imu.duration:.1f} с, отсчётов {imu.t.size}")
    print(f"паспорт сенсора: N = {published:.3e} рад/с/sqrt(Гц)")

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    rows = []

    for idx, axis in enumerate(AXES):
        x = imu.gyro[:, idx]
        taus, sigmas = adev(x, fs)
        est = estimate_noise(taus, sigmas, arw_window=(0.05, 1.0))
        arw_diff, sigma_sample = finite_difference_noise(x, fs)
        floor = hf_noise_floor(x, fs)

        rows.append(
            {
                "axis": axis,
                "arw_from_adev": est.arw,
                "arw_from_diff": arw_diff,
                "noise_floor_40_60Hz": floor,
                "arw_published": published,
                "adev_over_published": est.arw / published,
                "diff_over_published": arw_diff / published,
                "floor_over_published": floor / published,
                "slope_0.02_1s": local_slope(taus, sigmas, 0.1, decade=1.0),
                "sigma_sample": sigma_sample,
            }
        )

        ax.loglog(taus, sigmas, "-", lw=1.1, color=f"C{idx}", label=f"гироскоп {axis}")

    cfg = NoiseParams(fs=fs, duration=60.0, seed=0, arw=published)
    _, ref = synthesize(cfg)
    tau_ref, sigma_ref = adev(ref, fs)
    ax.loglog(tau_ref, sigma_ref, "k--", lw=1.6, label="синтетика с паспортным ARW")

    tau_grid = np.geomspace(taus[0], taus[-1], 200)
    ax.loglog(tau_grid, published / np.sqrt(tau_grid), ":", color="grey", lw=1.6, label=r"паспорт $N/\sqrt{\tau}$")

    ax.set_xlabel(r"$\tau$, с")
    ax.set_ylabel(r"$\sigma(\tau)$, рад/с")
    ax.set_title("EuRoC V1_01_easy: ADEV полётной записи против паспорта сенсора")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8, loc="upper left")
    ax.text(
        0.35,
        0.012,
        "наклон ≈ 0: запись целиком\nзанята движением аппарата",
        fontsize=8,
        color="dimgray",
    )
    fig.tight_layout()
    fig.savefig(FIG / "02_adev_euroc_gyro.png", dpi=160)
    plt.close(fig)

    df = pd.DataFrame(rows)
    df.to_csv(TAB / "02_euroc_noise_estimates.csv", index=False)
    print(df.to_string(index=False, float_format=lambda v: f"{v:.3e}"))

    print()
    print("Вывод: на полётной записи кривая Аллана не имеет участка -1/2,")
    print("а все три оценки шума систематически выше паспортной. Для")
    print("идентификации коэффициентов нужна статическая запись (минуты-часы покоя).")


if __name__ == "__main__":
    main()
