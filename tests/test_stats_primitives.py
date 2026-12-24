"""Direct tests for small statistical primitives that previously had only
indirect coverage: ``acf_values`` / ``pacf_values`` / ``ar1_prewhiten``
edge cases, ``partial_correlation`` with no controls, and the two new
helpers ``durbin_watson`` and ``band_power``.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from sunspot.stats import (
    acf_values,
    ar1_prewhiten,
    band_power,
    durbin_watson,
    lomb_scargle_periodogram,
    pacf_values,
    partial_correlation,
)


def _ts(seed: int, n: int = 200, phi: float = 0.0) -> pd.Series:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    e = rng.normal(size=n)
    x = np.zeros(n)
    for i in range(1, n):
        x[i] = phi * x[i - 1] + e[i]
    return pd.Series(x, index=idx)


def test_acf_values_lag0_is_one() -> None:
    acf, band = acf_values(_ts(0, 200), n_lags=10)
    assert acf[0] == 1.0
    assert acf.size == 11
    assert band > 0.0 and band < 1.0


def test_acf_values_recovers_strong_ar1_decay() -> None:
    acf, _ = acf_values(_ts(0, 800, phi=0.8), n_lags=10)
    # AR(1) with phi=0.8 → acf[1] ≈ 0.8, acf[2] ≈ 0.64
    assert acf[1] > 0.6
    assert acf[2] > 0.4
    # Monotone non-increasing magnitude for the first few lags
    assert abs(acf[2]) <= abs(acf[1]) + 0.05


def test_acf_values_handles_short_series() -> None:
    s = pd.Series([1.0, 2.0], index=pd.date_range("2020-01-01", periods=2, freq="D"))
    acf, band = acf_values(s, n_lags=3)
    assert acf.size == 0
    assert np.isnan(band)


def test_pacf_values_ar1_has_single_spike() -> None:
    pacf, _ = pacf_values(_ts(0, 800, phi=0.7), n_lags=10)
    assert pacf[0] == 1.0
    # PACF at lag 1 ≈ phi; all higher lags should be small for a pure AR(1)
    assert pacf[1] > 0.5
    assert all(abs(pacf[k]) < 0.25 for k in range(3, 11))


def _yule_walker_pacf(acf: np.ndarray) -> np.ndarray:
    """Textbook Durbin–Levinson recursion on a sample ACF."""
    n_lags = acf.size - 1
    pacf = np.zeros(n_lags + 1)
    pacf[0] = 1.0
    if n_lags == 0:
        return pacf
    phi = np.array([acf[1]])
    pacf[1] = phi[0]
    for k in range(2, n_lags + 1):
        num = acf[k] - float(np.dot(phi, acf[1:k][::-1]))
        den = 1.0 - float(np.dot(phi, acf[1:k]))
        pkk = num / den
        phi = np.concatenate([phi - pkk * phi[::-1], [pkk]])
        pacf[k] = pkk
    return pacf


def test_pacf_matches_durbin_levinson_for_ar3() -> None:
    """Regression: the denominator must use acf[1:k], not its reverse."""
    rng = np.random.default_rng(42)
    n = 20000
    e = rng.normal(size=n)
    x = np.zeros(n)
    for i in range(3, n):
        x[i] = -0.7 * x[i - 1] + 0.7 * x[i - 2] + 0.7 * x[i - 3] + e[i]
    s = pd.Series(x[500:], index=pd.date_range("2000-01-01", periods=n - 500, freq="D"))

    pacf, _ = pacf_values(s, n_lags=5)
    acf, _ = acf_values(s, n_lags=5)
    assert np.allclose(pacf, _yule_walker_pacf(acf), atol=1e-9)
    # True AR(3): PACF spikes at lags 1–3, then cuts off. The old reversed
    # denominator gave ~0.19 at lag 3 instead of ~0.70.
    assert abs(pacf[1] - (-0.7)) < 0.08
    assert abs(pacf[3] - 0.7) < 0.12
    assert all(abs(pacf[k]) < 0.08 for k in (4, 5))


def test_ar1_prewhiten_short_series_degenerates_gracefully() -> None:
    idx = pd.date_range("2020-01-01", periods=5, freq="D")
    a = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0], index=idx, name="a")
    b = pd.Series([2.0, 3.0, 4.0, 5.0, 6.0], index=idx, name="b")
    ax, bx, phi_a, phi_b = ar1_prewhiten(a, b)
    # Fewer than 10 valid points → returns the input (minus first) with NaN phi.
    assert len(ax) == 4
    assert np.isnan(phi_a) and np.isnan(phi_b)


def test_ar1_prewhiten_constant_series_returns_nan_phi() -> None:
    idx = pd.date_range("2020-01-01", periods=50, freq="D")
    a = pd.Series(np.ones(50), index=idx, name="a")
    b = pd.Series(np.arange(50, dtype=float), index=idx, name="b")
    _ax, _bx, phi_a, phi_b = ar1_prewhiten(a, b)
    assert np.isnan(phi_a) and np.isnan(phi_b)


def test_partial_correlation_with_no_controls_returns_nan() -> None:
    a = _ts(0, 100)
    b = _ts(1, 100)
    r, p, n = partial_correlation(a, b, controls=[])
    assert np.isnan(r)
    assert p is None
    assert n >= 0


def test_durbin_watson_white_noise_near_two() -> None:
    rng = np.random.default_rng(0)
    dw = durbin_watson(rng.normal(size=5000))
    # Independent residuals → DW near 2.
    assert abs(dw - 2.0) < 0.1


def test_durbin_watson_positive_ar1_below_two() -> None:
    rng = np.random.default_rng(1)
    n = 5000
    r = np.zeros(n)
    for i in range(1, n):
        r[i] = 0.8 * r[i - 1] + rng.normal()
    dw = durbin_watson(r)
    assert 0.0 <= dw < 1.0


def test_durbin_watson_negative_ar1_above_two() -> None:
    rng = np.random.default_rng(2)
    n = 5000
    r = np.zeros(n)
    for i in range(1, n):
        r[i] = -0.8 * r[i - 1] + rng.normal()
    dw = durbin_watson(r)
    assert 3.0 < dw <= 4.0


def test_durbin_watson_constant_residuals_nan() -> None:
    assert np.isnan(durbin_watson(np.zeros(50)))
    assert np.isnan(durbin_watson(np.array([3.0])))


def test_durbin_watson_accepts_pandas_series() -> None:
    rng = np.random.default_rng(3)
    s = pd.Series(rng.normal(size=500))
    dw = durbin_watson(s)
    assert 1.6 < dw < 2.4


def test_band_power_concentrates_at_known_frequency() -> None:
    n = 800
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    rng = np.random.default_rng(0)
    t = np.arange(n)
    y = np.sin(2 * np.pi * t / 27.0) + 0.2 * rng.normal(size=n)
    p = lomb_scargle_periodogram(pd.Series(y, index=idx), min_period_days=4, n_freqs=800)
    in_band = band_power(p, min_period_days=20, max_period_days=35)
    out_band = band_power(p, min_period_days=100, max_period_days=200)
    # Overwhelming majority of power near the 27 d peak.
    assert in_band > 0.2
    assert in_band > out_band


def test_band_power_argument_order_insensitive() -> None:
    n = 300
    idx = pd.date_range("2020-01-01", periods=n, freq="D")
    rng = np.random.default_rng(1)
    y = rng.normal(size=n)
    p = lomb_scargle_periodogram(pd.Series(y, index=idx), n_freqs=300)
    assert abs(
        band_power(p, min_period_days=10, max_period_days=30)
        - band_power(p, min_period_days=30, max_period_days=10)
    ) < 1e-12


def test_band_power_empty_periodogram_is_zero() -> None:
    idx = pd.date_range("2020-01-01", periods=10, freq="D")
    p = lomb_scargle_periodogram(pd.Series(np.ones(10), index=idx))
    # Constant series → empty periodogram
    assert p.power.size == 0
    assert band_power(p, min_period_days=5, max_period_days=15) == 0.0


def test_band_power_weights_by_frequency_bandwidth() -> None:
    """A flat spectrum should split power by frequency bandwidth, not grid points."""
    from sunspot.stats.spectral import Periodogram

    periods = np.geomspace(4.0, 2000.0, 1500)
    p = Periodogram(
        periods_days=periods,
        power=np.ones_like(periods),
        method="lomb-scargle",
        n=2000,
        dominant_period_days=4.0,
    )
    total_bw = 1.0 / 4.0 - 1.0 / 2000.0
    weekly = band_power(p, min_period_days=6, max_period_days=8)
    annual = band_power(p, min_period_days=330, max_period_days=400)
    assert abs(weekly - (1.0 / 6.0 - 1.0 / 8.0) / total_bw) < 0.01
    assert abs(annual - (1.0 / 330.0 - 1.0 / 400.0) / total_bw) < 0.001
    # Log-grid point counting gave weekly/annual ≈ 1.5; frequency weighting gives ≈ 79.
    assert weekly > 20.0 * annual


def test_band_power_white_noise_scales_with_bandwidth() -> None:
    n = 2000
    idx = pd.date_range("2010-01-01", periods=n, freq="D")
    rng = np.random.default_rng(7)
    p = lomb_scargle_periodogram(
        pd.Series(rng.normal(size=n), index=idx),
        min_period_days=4,
        n_freqs=1500,
    )
    weekly = band_power(p, min_period_days=6, max_period_days=8)
    annual = band_power(p, min_period_days=330, max_period_days=400)
    assert weekly > 10.0 * annual


def test_solar_cycle_band_is_reachable_for_long_series() -> None:
    n = 16 * 365
    idx = pd.date_range("2000-01-01", periods=n, freq="D")
    t = np.arange(n, dtype=float)
    rng = np.random.default_rng(0)
    y = np.sin(2.0 * np.pi * t / 4015.0) + 0.1 * rng.normal(size=n)
    p = lomb_scargle_periodogram(pd.Series(y, index=idx), min_period_days=4, n_freqs=1500)
    assert p.periods_days.max() >= 4380.0
    frac = band_power(p, min_period_days=3650, max_period_days=4380)
    assert np.isfinite(frac)
    assert frac > 0.05
