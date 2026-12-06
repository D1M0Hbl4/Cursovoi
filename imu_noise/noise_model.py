"""Генерация синтетических шумов IMU с известными коэффициентами.

Модель соответствует терминологии IEEE Std 952 / El-Sheimy et al.:
белый шум (ARW/VRW), случайное блуждание (RRW), фликкер-шум (bias instability).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


def white_noise(n: int, fs: float, density: float, rng: np.random.Generator) -> np.ndarray:
    """Белый шум со спектральной плотностью density [ед./sqrt(Гц)]."""
    return rng.normal(0.0, density * np.sqrt(fs), n)


def random_walk(n: int, fs: float, density: float, rng: np.random.Generator) -> np.ndarray:
    """Случайное блуждание с коэффициентом density [ед./sqrt(с)]."""
    dt = 1.0 / fs
    steps = rng.normal(0.0, density * np.sqrt(dt), n)
    return np.cumsum(steps)


def flicker_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    """Фликкер-шум (1/f) единичной дисперсии через синтез в частотной области."""
    freqs = np.fft.rfftfreq(n, d=1.0)
    freqs = freqs.copy()
    freqs[0] = freqs[1] if freqs.size > 1 else 1.0
    amplitude = 1.0 / np.sqrt(freqs)
    phases = rng.uniform(0.0, 2.0 * np.pi, freqs.size)
    spectrum = amplitude * np.exp(1j * phases)
    spectrum[0] = 0.0
    series = np.fft.irfft(spectrum, n)
    return series / series.std()


@dataclass
class NoiseParams:
    """Параметры модели шума в единицах измерения сигнала."""

    arw: float = 0.0
    rrw: float = 0.0
    bias_instability: float = 0.0
    bias0: float = 0.0
    fs: float = 200.0
    duration: float = 3600.0
    seed: int = 0
    extras: dict = field(default_factory=dict)


def synthesize(params: NoiseParams) -> tuple[np.ndarray, np.ndarray]:
    """Возвращает (t, x) для синтетической записи с заданными параметрами."""
    rng = np.random.default_rng(params.seed)
    n = int(round(params.fs * params.duration))
    x = np.zeros(n)
    x += params.bias0
    if params.arw:
        x += white_noise(n, params.fs, params.arw, rng)
    if params.rrw:
        x += random_walk(n, params.fs, params.rrw, rng)
    if params.bias_instability:
        shape = flicker_noise(n, rng)
        _, plateaus = _adev_curve(shape, params.fs)
        plateau = np.nanmedian(plateaus[-max(1, plateaus.size // 8):])
        x += shape * (0.664 * params.bias_instability / plateau)
    t = np.arange(n) / params.fs
    return t, x


def _adev_curve(x: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    """Вспомогательная ADEV без импорта модуля оценки (избегаем цикла)."""
    from .allan import adev

    return adev(x, fs)


def write_csv(path: str, t: np.ndarray, x: np.ndarray, header: str = "t,x") -> None:
    np.savetxt(path, np.column_stack([t, x]), delimiter=",", header=header, comments="")
