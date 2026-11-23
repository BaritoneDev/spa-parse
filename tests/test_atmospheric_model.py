"""Tests for spa_parse.experimental.atmospheric_model, the HITRAN-based atmospheric correction (not OMNIC).

Synthetic cross-sections need no HITRAN data.  The HITRAN test needs the optional extra (hitran-api) and a cache
directory that already holds the lines (HITRAN_CACHE, with hitran/H2O.data and CO2.data): no download in tests."""
import os
import sys

import numpy as np
import pytest

from conftest import SPA_PATHS

from spa_parse import SPAFile, UNIT_TYPES
from spa_parse.experimental import atmospheric_model as model
from spa_parse.experimental.transform import recompute_spectrum

SETTINGS = dict(points=4096, zpd=512, ssp=1.0, spacing=float(np.float32(1.9285)), apod=3, phase=0, zero_fill=0)
LINES = {"H2O": [(640.0, 2.0), (1500.0, 3.0), (1600.0, 2.0), (1700.0, 4.0), (1850.0, 1.5), (3700.0, 3.0),
                 (3800.0, 2.0), (3900.0, 2.5)],
         "CO2": [(667.0, 5.0), (2330.0, 6.0), (2350.0, 8.0), (2365.0, 4.0)]}


def _synthetic():
    """A small simulator with Lorentz lines of 0.3 cm-1 half width whose strengths fall with T."""
    sim = model.Simulator(SETTINGS, fine=0.05)
    for gas, lines in LINES.items():
        for t in model.TEMPERATURES:
            sigma = np.zeros(len(sim.nu))
            for centre, strength in lines:
                sigma += strength * 1e-19 * (296.0 / t) ** 1.5 * 0.3 / np.pi / ((sim.nu - centre) ** 2 + 0.09)
            sim.cross_sections[(gas, t, 1.0)] = sigma
    return sim


def test_jacobian():
    fitter = model._Fitter(_synthetic())
    x = np.arange(int(500 / SETTINGS["spacing"]), int(4000 / SETTINGS["spacing"])) * SETTINGS["spacing"]
    q = np.array([2.0, 3.0, 0.7, -0.5, 299.0, 0.4])
    _, J = fitter.gas_jac(q, x)
    steps = (1e-3, 1e-3, 1e-3, 1e-3, 1e-2, 1e-4)
    for j, h in enumerate(steps):
        up, down = q.copy(), q.copy()
        up[j] += h
        down[j] -= h
        numeric = (fitter.gas(up, x) - fitter.gas(down, x)) / (2 * h)
        assert np.max(np.abs(J[:, j] - numeric)) < 1e-5 * np.max(np.abs(numeric)), j


def test_fit_recovers_synthetic_gas():
    """Gas on a broad band, removed per region; the fitted changes are close to the truth."""
    sim = _synthetic()
    fitter = model._Fitter(sim)
    x = np.arange(int(450 / SETTINGS["spacing"]), int(4400 / SETTINGS["spacing"])) * SETTINGS["spacing"]
    truth = np.array([1.0, 2.0, 1.5, 1.0, 296.0, 0.0])
    gas = fitter.gas(truth, x)
    clean = 0.3 * np.exp(-0.5 * ((x - 1650) / 80) ** 2) + 0.2 * np.exp(-0.5 * ((x - 3300) / 120) ** 2) + 0.05
    percent = 100 * 10 ** -(clean + gas)

    out, info = model.physical_correction(percent[::-1], x[::-1], UNIT_TYPES.TRANSMITTANCE_PERCENT, SETTINGS, None,
                                          return_info=True, sim=sim)
    absorbance = -np.log10(out[::-1] / 100)
    assert [d["region"] for d in info] == model.FIT_REGIONS
    for a, b in ((1450, 1750), (2300, 2380), (3650, 3950)):
        band = (x > a) & (x < b)
        assert np.max(np.abs(absorbance - clean)[band]) < 0.05 * np.max(gas[band]), (a, b)
    co2 = info[2]
    assert co2["change_co2"] == pytest.approx(1e17, rel=0.05)
    outside = x < 580
    assert absorbance[outside] == pytest.approx((clean + gas)[outside], abs=1e-9)

    with pytest.raises(ValueError):
        model.physical_correction(percent, x, UNIT_TYPES.SINGLE_BEAM_VOLTS, SETTINGS, None, sim=sim)


def test_region_vector_layout():
    h = SETTINGS["spacing"]
    x = np.arange(100, 1200) * h
    a = np.sin(x / 50.0)
    regions = [(1000.0, 1100.0), (2000.0, 2200.0)]
    v = model.region_vector(x, a, h, regions)
    k0, k1 = int(round(1000.0 / h)), int(round(1100.0 / h))
    first = [a[kk - 100] - a[kk - 101] for kk in range(k1, k0, -1)] + [0.0]    # the span starts at k0
    assert list(v[:len(first)]) == first
    assert len(v) == len(first) + int(round(2200.0 / h)) - int(round(2000.0 / h)) + 1


def test_needs_the_extra(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "hapi", None)
    with pytest.raises(ImportError, match=r"spa-parse\[hitran\]"):
        model.lines(str(tmp_path))


def test_build_method_hitran():
    """Longan.SPA's settings, HITRAN from HITRAN_CACHE: all eight regions corrected, CO2 left at about 0.07 mA."""
    pytest.importorskip("hapi")
    cache = os.environ.get("HITRAN_CACHE")
    path = next((p for p in SPA_PATHS if "17528768/Longan.SPA" in str(p)), None)
    if not cache or not os.path.exists(os.path.join(cache, "hitran", "CO2.data")) or path is None:
        pytest.skip("needs Longan.SPA and HITRAN_CACHE with hitran/H2O.data and CO2.data")
    from spa_parse.experimental.atmospheric_suppression import atmospheric_suppression

    with SPAFile(path, mode="rb") as spa:
        settings = model.settings_from(spa)
        x, raw = recompute_spectrum(spa)
    method = model.build_method(settings, cache)
    assert method["loadings"].shape[1] == 48 and "HITRAN" in method["source"]
    out, info = atmospheric_suppression(raw, x, UNIT_TYPES.TRANSMITTANCE_PERCENT, method, return_info=True)
    assert info["regions_used"] == [True] * 8
    o = np.argsort(x)
    x, a = x[o], -np.log10(np.clip(out[o] / 100, 1e-12, None))
    co2 = (x > 2230) & (x < 2400)
    sharp = a - np.convolve(a, np.ones(25) / 25, "same")
    assert 1e3 * np.sqrt(np.mean(sharp[co2] ** 2)) < 0.1
