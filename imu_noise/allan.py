"""Оценка дисперсии Аллана для сигналов угловой скорости и ускорения.

Реализована overlapping-оценка (IEEE Std 952), доверительные интервалы по
независимым сегментам записи и извлечение коэффициентов шума ARW / RRW.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


def overlapping_avar(x: np.ndarray, m: int) -> float:
    """Overlapping-оценка дисперсии Аллана для кластера длины m отсчётов.

    Используется тождественная форма через вторую разность кумулятивных сумм:
    усреднение всех перекрывающихся кластеров длины m даёт ту же величину,
    что и прямой перебор, но за O(N).
    """
    x = np.asarray(x, dtype=float)
    n = x.size
    if m < 1:
        raise ValueError("m must be >= 1")
    if n - 2 * m + 1 < 1:
        raise ValueError(f"record too short: n={n}, m={m}")

    csum = np.concatenate(([0.0], np.cumsum(x)))
    second_diff = csum[2 * m:] - 2.0 * csum[m:-m] + csum[:-2 * m]
    return float(np.mean(second_diff * second_diff) / (2.0 * m * m))


def cluster_sizes(n: int, points: int = 60, min_clusters: int = 9) -> np.ndarray:
    """Логарифмическая сетка размеров кластера с ограничением по статистике."""
    m_max = max(1, n // (2 * min_clusters))
    if m_max < 2:
        return np.array([1])
    grid = np.unique(
        np.round(np.geomspace(1, m_max, points)).astype(int)
    )
    return grid[grid >= 1]


def adev(
    x: np.ndarray,
    fs: float,
    m_values: np.ndarray | None = None,
    remove_mean: bool = True,
) -> tuple[np.ndarray, np.ndarray]:
    """Возвращает (tau, adev) для сигнала x с частотой дискретизации fs."""
    x = np.asarray(x, dtype=float)
    if remove_mean:
        x = x - x.mean()
    if m_values is None:
        m_values = cluster_sizes(x.size)
    taus = m_values / fs
    sigmas = np.array([np.sqrt(overlapping_avar(x, int(m))) for m in m_values])
    return taus, sigmas


def segment_ci(
    x: np.ndarray,
    fs: float,
    taus: np.ndarray,
    segments: int = 8,
    confidence: float = 0.95,
) -> tuple[np.ndarray, np.ndarray]:
    """Доверительный интервал для ADEV по независимым сегментам записи.

    Запись делится на `segments` равных частей, ADEV считается в каждой,
    затем строится интервал Стьюдента для среднего. Сегменты независимы,
    поэтому интервал не занижается перекрытием кластеров внутри сегмента.
    """
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    n = x.size
    edges = np.linspace(0, n, segments + 1, dtype=int)
    m_values = np.round(taus * fs).astype(int)

    per_segment = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        part = x[lo:hi]
        row = []
        for m in m_values:
            row.append(np.sqrt(overlapping_avar(part, int(m))) if part.size - 2 * int(m) + 1 >= 1 else np.nan)
        per_segment.append(row)

    arr = np.asarray(per_segment, dtype=float)
    mean = np.nanmean(arr, axis=0)
    sd = np.nanstd(arr, axis=0, ddof=1)
    dof = np.sum(~np.isnan(arr), axis=0)
    t_crit = _t_quantile(confidence, np.maximum(dof - 1, 1))
    half = t_crit * sd / np.sqrt(np.maximum(dof, 1))
    return mean - half, mean + half


def _t_quantile(confidence: float, dof: np.ndarray) -> np.ndarray:
    """Квантиль Стьюдента; при отсутствии scipy используется нормальное приближение."""
    try:
        from scipy.stats import t as student_t

        return student_t.ppf(0.5 + confidence / 2.0, dof)
    except Exception:  # pragma: no cover
        return np.full_like(np.asarray(dof, dtype=float), 1.96)


@dataclass
class NoiseEstimate:
    arw: float
    rrw: float
    arw_tau: tuple[float, float]
    rrw_tau: tuple[float, float]
    slope_low: float
    slope_high: float


def local_slope(taus: np.ndarray, adev_values: np.ndarray, tau0: float, decade: float = 1.0) -> float:
    """Показатель наклона log-log в окне [tau0/decade, tau0*decade]."""
    mask = (
        (taus >= tau0 / 10**decade)
        & (taus <= tau0 * 10**decade)
        & np.isfinite(adev_values)
        & (adev_values > 0)
    )
    if np.count_nonzero(mask) < 3:
        return float("nan")
    p = np.polyfit(np.log10(taus[mask]), np.log10(adev_values[mask]), 1)
    return float(p[0])


def estimate_noise(
    taus: np.ndarray,
    adev_values: np.ndarray,
    arw_window: tuple[float, float] = (0.02, 1.0),
    rrw_window: tuple[float, float] | None = None,
) -> NoiseEstimate:
    """Извлекает ARW (белый шум) и RRW (случайное блуждание) из кривой ADEV.

    ARW: sigma(tau) = N / sqrt(tau)  ->  N = sigma(tau) * sqrt(tau)
    RRW: sigma(tau) = K * sqrt(tau/3) -> K = sigma(tau) * sqrt(3/tau)

    Оценка берётся медианой по окну tau, чтобы не зависеть от одной точки.
    """
    taus = np.asarray(taus)
    adev_values = np.asarray(adev_values)

    positive = np.isfinite(adev_values) & (adev_values > 0)
    lo, hi = arw_window
    mask = (taus >= lo) & (taus <= hi) & positive
    if np.count_nonzero(mask) < 2:
        mask = np.zeros_like(taus, dtype=bool)
        mask[: max(2, taus.size // 4)] = True
    arw_samples = adev_values[mask] * np.sqrt(taus[mask])

    if rrw_window is None:
        rrw_window = (taus[-1] / 10.0, taus[-1])
    lo, hi = rrw_window
    mask_hi = (taus >= lo) & (taus <= hi) & positive
    if np.count_nonzero(mask_hi) < 2:
        mask_hi = np.zeros_like(taus, dtype=bool)
        mask_hi[-max(2, taus.size // 4):] = True
    rrw_samples = adev_values[mask_hi] * np.sqrt(3.0 / taus[mask_hi])

    return NoiseEstimate(
        arw=float(np.median(arw_samples)),
        rrw=float(np.median(rrw_samples)),
        arw_tau=(float(taus[mask].min()), float(taus[mask].max())),
        rrw_tau=(float(taus[mask_hi].min()), float(taus[mask_hi].max())),
        slope_low=local_slope(taus, adev_values, 0.1),
        slope_high=local_slope(taus, adev_values, taus[-1] / 3),
    )
