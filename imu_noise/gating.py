"""Гейтирование инноваций по критерию хи-квадрат и адаптация матрицы R.

Модель: три независимые оси, состояние [положение, скорость], измерение
положения. Инновация нормируется на S = H P- H^T + R, сумма квадратов по осям
распределена как chi2(3) при согласованной модели.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

try:
    from scipy.stats import chi2 as _chi2
except Exception:  # pragma: no cover
    _chi2 = None


def chi2_quantile(p: float, dof: int) -> float:
    if _chi2 is not None:
        return float(_chi2.ppf(p, dof))
    raise RuntimeError("scipy is required for chi-square quantiles")


@dataclass
class Scenario:
    """Параметры сценария гейтирования."""

    dt: float = 0.1
    duration: float = 120.0
    sigma_a: float = 0.5
    sigma_z: float = 0.05
    axes: int = 3
    runs: int = 200
    seed: int = 1
    mode: str = "clean"
    spike_prob: float = 0.02
    spike_sigma: float = 8.0
    bias_step: float = 0.4
    noise_scale: float = 10.0
    fault_time: float = 40.0
    gate_p: float = 0.95
    gate_sigma: float = 5.0
    adaptive_r: bool = False
    beta: float = 0.02
    r_min_factor: float = 0.05
    r_max_factor: float = 500.0
    reset_after: int = 0
    extra: dict = field(default_factory=dict)


def _init_filter(sc: Scenario, z0: np.ndarray, z1: np.ndarray):
    shape = z0.shape
    x_p = z0.copy()
    x_v = (z1 - z0) / sc.dt
    p11 = np.full(shape, sc.sigma_z**2)
    p12 = np.zeros(shape)
    p22 = np.full(shape, 4.0 * sc.sigma_z**2 / sc.dt**2)
    r_hat = np.full(shape, sc.sigma_z**2)
    return x_p, x_v, p11, p12, p22, r_hat


def _truth(sc: Scenario, rng: np.random.Generator):
    steps = int(round(sc.duration / sc.dt))
    shape = (sc.runs, sc.axes, steps)
    vel0 = rng.normal(0.0, 0.2, (sc.runs, sc.axes, 1))
    acc = rng.normal(0.0, sc.sigma_a, shape)
    vel_t = vel0 + np.cumsum(acc, axis=2) * sc.dt
    vel_prev = np.concatenate([vel0, vel_t[:, :, :-1]], axis=2)
    pos_t = np.cumsum(vel_prev * sc.dt + 0.5 * acc * sc.dt**2, axis=2)
    return pos_t, vel_t


def _measurements(sc: Scenario, truth: np.ndarray, rng: np.random.Generator):
    z = truth + rng.normal(0.0, sc.sigma_z, truth.shape)
    fault_start = int(round(sc.fault_time / sc.dt))

    if sc.mode == "spikes":
        mask = rng.random(truth.shape) < sc.spike_prob
        z = z + mask * sc.spike_sigma * sc.sigma_z
    elif sc.mode == "burst":
        stop = min(truth.shape[2], fault_start + int(round(4.0 / sc.dt)))
        mask = rng.random(truth.shape) < 0.5
        z[:, :, fault_start:stop] = (
            z[:, :, fault_start:stop] + mask[:, :, fault_start:stop] * sc.spike_sigma * sc.sigma_z
        )
    elif sc.mode == "bias_step":
        z[:, :, fault_start:] += sc.bias_step
    elif sc.mode == "stuck":
        z[:, :, fault_start:] = z[:, :, fault_start - 1][:, :, None]
    elif sc.mode == "noise_x":
        z[:, :, fault_start:] = truth[:, :, fault_start:] + rng.normal(
            0.0, sc.sigma_z * sc.noise_scale, truth[:, :, fault_start:].shape
        )
    elif sc.mode != "clean":
        raise ValueError(f"unknown mode: {sc.mode}")
    return z, fault_start


def simulate(sc: Scenario) -> dict:
    """Прогон Монте-Карло; возвращает временные ряды и агрегированные метрики."""
    rng = np.random.default_rng(sc.seed)
    steps = int(round(sc.duration / sc.dt))
    pos_t, vel_t = _truth(sc, rng)
    z, fault_start = _measurements(sc, pos_t, rng)
    x_p, x_v, p11, p12, p22, r_hat = _init_filter(sc, z[:, :, 0], z[:, :, 1])

    q11 = sc.sigma_a**2 * sc.dt**4 / 4.0
    q12 = sc.sigma_a**2 * sc.dt**3 / 2.0
    q22 = sc.sigma_a**2 * sc.dt**2
    r0 = sc.sigma_z**2

    thr_chi2 = chi2_quantile(sc.gate_p, sc.axes)
    thr_sigma = sc.gate_sigma**2 * sc.axes

    accepted = np.zeros((sc.runs, sc.axes, steps), dtype=bool)
    streak = np.zeros((sc.runs, sc.axes), dtype=int)
    resets = 0
    nis = np.zeros((sc.runs, sc.axes, steps))
    r_hist = np.zeros((sc.runs, sc.axes, steps))
    err = np.zeros((sc.runs, sc.axes, steps))

    for k in range(steps):
        x_p = x_p + x_v * sc.dt
        p11 = p11 + sc.dt * (p12 + p12) + sc.dt**2 * p22 + q11
        p12 = p12 + sc.dt * p22 + q12
        p22 = p22 + q22

        r_used = r_hat if sc.adaptive_r else np.full_like(r_hat, r0)
        nu = z[:, :, k] - x_p
        s = p11 + r_used
        nis_k = nu * nu / s

        ok_chi2 = nis_k.sum(axis=1) <= thr_chi2
        ok_sigma = np.all(nis_k <= sc.gate_sigma**2, axis=1)
        ok = ok_chi2 & ok_sigma
        accepted[:, :, k] = ok[:, None]

        gain = p11 / s
        upd = ok[:, None]
        x_p = np.where(upd, x_p + gain * nu, x_p)
        x_v = np.where(upd, x_v + p12 / s * nu, x_v)
        p11_new = np.where(upd, (1.0 - gain) * p11, p11)
        p12_new = np.where(upd, (1.0 - gain) * p12, p12)
        p22 = np.where(upd, p22 - p12 * p12 / s, p22)
        p11, p12 = p11_new, p12_new

        streak = np.where(upd, 0, streak + 1)
        if sc.reset_after:
            hard = streak >= sc.reset_after
            if hard.any():
                resets += int(hard.any(axis=1).sum())
                x_p = np.where(hard, z[:, :, k], x_p)
                p11 = np.where(hard, r0, p11)
                streak = np.where(hard, 0, streak)

        if sc.adaptive_r:
            innov_r = np.clip(nu * nu - p11, sc.r_min_factor * r0, sc.r_max_factor * r0)
            r_hat = (1.0 - sc.beta) * r_hat + sc.beta * innov_r

        nis[:, :, k] = nis_k
        r_hist[:, :, k] = r_used
        err[:, :, k] = x_p - pos_t[:, :, k]

    after = slice(fault_start, None)
    before = slice(0, fault_start)
    has_before = fault_start > 0
    metrics = {
        "fa_rate_before": float(1.0 - accepted[:, :, before].mean()) if has_before else float("nan"),
        "fa_rate_after": float(1.0 - accepted[:, :, after].mean()) if fault_start < steps else float("nan"),
        "rmse_before": float(np.sqrt(np.mean(err[:, :, before] ** 2))) if has_before else float("nan"),
        "rmse_after": float(np.sqrt(np.mean(err[:, :, after] ** 2))) if fault_start < steps else float("nan"),
        "rmse_all": float(np.sqrt(np.mean(err ** 2))),
        "rmse_run_median": float(np.median(np.sqrt(np.mean(err ** 2, axis=(1, 2))))),
        "rmse_run_p90": float(np.percentile(np.sqrt(np.mean(err ** 2, axis=(1, 2))), 90)),
        "resets": resets,
        "mean_r_before": float(r_hist[:, :, before].mean()) if has_before else float("nan"),
        "mean_r_after": float(r_hist[:, :, after].mean()) if fault_start < steps else float("nan"),
    }
    metrics.update(_detection_metrics(sc, accepted, fault_start, steps))

    return {
        "scenario": sc,
        "thresholds": {"chi2": thr_chi2, "sigma": thr_sigma},
        "z": z,
        "truth": pos_t,
        "estimate": pos_t + err,
        "nis": nis,
        "accepted": accepted,
        "r": r_hist,
        "metrics": metrics,
    }


def _detection_metrics(sc: Scenario, accepted: np.ndarray, fault_start: int, steps: int) -> dict:
    if sc.mode == "clean" or fault_start >= steps:
        return {"detect_rate": float("nan"), "latency_s": float("nan")}

    rejected = ~accepted[:, :, fault_start:]
    any_reject = rejected.any(axis=1)
    detected = any_reject.any(axis=1)
    latency = np.full(any_reject.shape[0], np.nan)
    for i in range(any_reject.shape[0]):
        idx = np.argmax(any_reject[i])
        if any_reject[i, idx]:
            latency[i] = idx * sc.dt
    latency_valid = latency[~np.isnan(latency)]
    return {
        "detect_rate": float(detected.mean()),
        "latency_s": float(np.median(latency_valid)) if latency_valid.size else float("nan"),
    }
