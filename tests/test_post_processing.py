"""Tests for OMNIC's post-processing in spa_parse.experimental: Kramers-Kronig, H2O/CO2 correction, atmospheric
suppression.  Synthetic data; OMNIC's own method files only from the user's OMNIC_ATMOS_METHODS directory."""
import os

import numpy as np
import pytest

from conftest import SPA_PATHS

from spa_parse import SPAFile, UNIT_TYPES
from spa_parse.experimental import recompute_spectrum
from spa_parse.experimental.atmospheric_suppression import atmospheric_suppression
from spa_parse.experimental.gas_correction import (
    Spectrum,
    co2_correction,
    h2o_co2_correction,
    h2o_correction,
    mask_reference,
    sequential_correction,
)
from spa_parse.experimental.kramers_kronig import KramersKronigError, kramers_kronig

LASER = 15798.26
H = LASER / 16384.0


def _lorentz(nu, nu0=1000.0, strength=3e5, width=20.0, eps_inf=2.25):
    """n, k and %R of a Lorentz oscillator at normal incidence."""
    index = np.sqrt(eps_inf + strength / (nu0 ** 2 - nu ** 2 - 1j * width * nu))
    r = (index - 1) / (index + 1)
    return index.real, index.imag, (np.abs(r) ** 2 * 100.0).astype(np.float32)


def test_kramers_kronig_lorentz():
    nu = np.linspace(400.0, 4000.0, 1868)
    n_true, k_true, reflectance = _lorentz(nu)
    out = kramers_kronig(reflectance, nu)
    band = np.abs(nu - 1000.0) < 300.0
    assert np.max(np.abs(out["n"][band] - n_true[band])) < 0.06
    assert np.max(np.abs(out["k"][band] - k_true[band])) < 0.05
    assert out["a"] == pytest.approx(4 * np.pi * nu * out["k"] / 23030.0, rel=1e-5, abs=1e-9)


def test_kramers_kronig_axis_order():
    nu = np.linspace(400.0, 4000.0, 900)
    reflectance = _lorentz(nu)[2]
    up, down = kramers_kronig(reflectance, nu), kramers_kronig(reflectance[::-1], nu[::-1])
    for key in "nka":
        assert list(up[key][::-1]) == list(down[key])


def test_kramers_kronig_errors():
    nu = np.linspace(400.0, 4000.0, 50)
    for bad, code in ((np.nan, 2), (0.0, 3), (-1.0, 4)):
        reflectance = np.full(50, 10.0, dtype=np.float32)
        reflectance[20] = bad
        with pytest.raises(KramersKronigError) as error:
            kramers_kronig(reflectance, nu)
        assert error.value.code == code


def _grid(lo=390.0, hi=4010.0):
    return np.arange(int(round(lo / H)), int(round(hi / H)) + 1) * H


def _lines(x, centres, heights, width=0.8):
    return sum(h / (1 + ((x - c) / width) ** 2) for c, h in zip(centres, heights))


def _gas(x, seed=1):
    rng = np.random.default_rng(seed)
    h2o = np.concatenate([rng.uniform(1300, 2000, 60), rng.uniform(3450, 3950, 60)])
    co2 = np.concatenate([rng.uniform(2300, 2380, 25), rng.uniform(650, 700, 10)])
    return 0.002 + _lines(x, h2o, rng.uniform(0.01, 0.08, h2o.size)) + _lines(x, co2, rng.uniform(0.01, 0.08, co2.size))


def _clean(x):
    def g(c, w, a):
        return a * np.exp(-0.5 * ((x - c) / w) ** 2)
    return 0.05 + g(1100, 60, 0.8) + g(1650, 30, 0.5) + g(2920, 40, 0.6) + g(3300, 150, 0.3)


def test_gas_correction():
    x = _grid()
    gas, clean = _gas(x), _clean(x)
    sample = Spectrum.from_arrays((clean + 0.7 * gas)[::-1], x[::-1], UNIT_TYPES.ABSORBANCE, laser=LASER)
    reference = Spectrum.from_arrays(gas[::-1], x[::-1], UNIT_TYPES.ABSORBANCE, laser=LASER)

    out, k = h2o_correction(sample, reference)
    assert k == pytest.approx(0.7, abs=0.01)
    assert 45 in out.bits
    h2o_bands = ((x > 1300) & (x < 2000)) | ((x > 3450) & (x < 3950))
    assert np.max(np.abs(out.y - clean)[h2o_bands]) < 0.01
    assert co2_correction(sample, reference)[1] == pytest.approx(0.7, abs=0.01)

    # "both": the reference's flat offset is subtracted once per gas.
    both, (k1, k2) = h2o_co2_correction(sample, reference)
    assert k1 == pytest.approx(0.7, abs=0.01) and k2 == pytest.approx(0.7, abs=0.02)
    assert {44, 45} <= both.bits
    inner = (x > 600) & (x < 3990)
    assert np.max(np.abs(both.y - clean)[inner]) == pytest.approx(0.7 * 0.002, abs=5e-4)

    # %T in, %T out.
    percent = Spectrum(100 * 10 ** (-(clean + 0.7 * gas)), x[0], x[-1], UNIT_TYPES.TRANSMITTANCE_PERCENT, laser=LASER)
    out, _ = h2o_co2_correction(percent, reference)
    assert out.unit == UNIT_TYPES.TRANSMITTANCE_PERCENT
    expected = 100 * 10 ** (-clean)
    assert np.max(np.abs(out.y - expected)[inner] / expected[inner]) < 0.01
    assert sequential_correction(percent, reference, reference).unit == UNIT_TYPES.ABSORBANCE

    # Single beam does not convert: no result.
    single = Spectrum(clean, x[0], x[-1], UNIT_TYPES.SINGLE_BEAM_VOLTS, laser=LASER)
    assert h2o_correction(single, reference) == (None, None)


def test_gas_correction_edges():
    x = _grid()
    gas = _gas(x, seed=2)
    reference = Spectrum(gas, x[0], x[-1], UNIT_TYPES.ABSORBANCE, laser=LASER)
    h2o_mask, co2_mask = mask_reference(reference, True, True)
    # The H2O mask keeps the H2O bands less a straight baseline and is 0 at the CO2 band, and the reverse.
    co2_band, h2o_band = (x > 2300) & (x < 2380), (x > 3450) & (x < 3950)
    for mask, band, other in ((h2o_mask, h2o_band, co2_band), (co2_mask, co2_band, h2o_band)):
        baseline = (reference.y - mask.y)[band].astype(np.float64)
        assert np.max(np.abs(np.diff(baseline, 2))) < 1e-6
        assert np.max(np.abs(mask.y[other])) < 1e-6 < np.ptp(reference.y[other])

    # A reference that does not reach 3990 cm-1: no H2O result.
    short = Spectrum(gas[:3000], x[0], x[2999], UNIT_TYPES.ABSORBANCE, laser=LASER)
    assert h2o_correction(reference, short) == (None, None)

    # A fit range outside the sample: its absorbance copy, uncorrected.
    end = int(3000 / H) - int(round(390 / H))
    sample = Spectrum(gas[:end] + 1.0, x[0], x[end - 1], UNIT_TYPES.TRANSMITTANCE_PERCENT, laser=LASER)
    out, k = h2o_correction(sample, reference)
    assert out.unit == UNIT_TYPES.ABSORBANCE and k is None

    # A reference laser 1e-4 off is resampled before the fit.
    sample = Spectrum(_clean(x) + 0.5 * gas, x[0], x[-1], UNIT_TYPES.ABSORBANCE, laser=LASER)
    shifted = Spectrum(gas, x[0], x[-1], UNIT_TYPES.ABSORBANCE, laser=LASER * (1 + 1e-4))
    assert h2o_correction(sample, shifted)[1] != pytest.approx(0.5, abs=1e-3)


def _synthetic_method(gas, x, spacing, regions):
    """One loading: the first difference of the gas absorbance in the region vector's layout (high to low k)."""
    k = np.round(x / spacing).astype(int)
    value = dict(zip(k, gas))
    vector = []
    for start, end in regions:
        k0, k1 = int(round(start / spacing)), int(round(end / spacing))
        vector += [value[kk] - value[kk - 1] for kk in range(k1, k0 - 1, -1)]
    loading = np.array(vector, np.float32)[:, None]
    return dict(regions=[dict(start=a, end=b) for a, b in regions], spacing=np.float32(spacing),
                loadings=loading / np.linalg.norm(loading), cumulative_variance=np.array([0.0, 100.0], np.float32),
                region_check=True, weighted=True)


def test_atmospheric_suppression_synthetic():
    x = _grid()
    gas, clean = _gas(x) - 0.002, _clean(x)
    method = _synthetic_method(gas, x, H, [(1300.0, 2000.0), (3450.0, 3950.0)])
    percent = 100 * 10 ** (-(clean + 0.3 * gas))
    out, info = atmospheric_suppression(percent[::-1], x[::-1], UNIT_TYPES.TRANSMITTANCE_PERCENT, method, return_info=True)
    assert info["regions_used"] == [True, True]
    absorbance = -np.log10(out[::-1] / 100)
    band = (x > 1300) & (x < 2000)
    assert np.max(np.abs(absorbance - clean)[band]) < 0.1 * np.max(0.3 * gas[band])
    outside = x < 1290
    assert absorbance[outside] == pytest.approx((clean + 0.3 * gas)[outside], abs=1e-6)
    with pytest.raises(ValueError):
        atmospheric_suppression(percent, x, UNIT_TYPES.SINGLE_BEAM_VOLTS, method)


def test_atmospheric_suppression_matches_omnic():
    """Longan.SPA (collected with suppression) from its interferograms, with OMNIC's GL_4P0Z2NSMZ method."""
    directory = os.environ.get("OMNIC_ATMOS_METHODS")
    path = next((p for p in SPA_PATHS if "17528768/Longan.SPA" in str(p)), None)
    if not directory or not os.path.exists(os.path.join(directory, "GL_4P0Z2NSMZ.qnt")) or path is None:
        pytest.skip("needs Longan.SPA and OMNIC_ATMOS_METHODS with GL_4P0Z2NSMZ.qnt")

    with SPAFile(path, mode="rb") as spa:
        x, raw = recompute_spectrum(spa)
        stored = np.asarray(spa.spectrum.values, float)

    out, info = atmospheric_suppression(raw, x, UNIT_TYPES.TRANSMITTANCE_PERCENT,
                                        os.path.join(directory, "GL_4P0Z2NSMZ.qnt"), return_info=True)
    assert info["regions_used"] == [False] + [True] * 7    # OMNIC leaves 408-587 cm-1 alone here
    absorbance = -np.log10(np.clip(stored / 100, 1e-12, None))
    error = np.abs(-np.log10(np.clip(out / 100, 1e-12, None)) - absorbance)
    assert np.nanmax(error) < 1e-4 * np.ptp(absorbance)
