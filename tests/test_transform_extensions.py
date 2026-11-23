"""Tests for spa_parse.experimental.transform_extensions (the options beyond OMNIC)."""
from functools import lru_cache

import numpy as np
import pytest

from conftest import SPA_PATHS

from spa_parse import SPAFile
from spa_parse.experimental import recompute_spectrum as omnic_spectrum
from spa_parse.experimental import transform as omnic
from spa_parse.experimental import transform_extensions as extensions
from spa_parse.experimental.transform_extensions import recompute_spectrum, subsample_zpd, transform_interferogram


def _cosine_interferogram(points=2048, zpd=1024, nu0=2000.0, laser=15798.0):
    return np.cos(2 * np.pi * nu0 * (np.arange(points) - zpd) / (2 * laser))


def test_defaults_are_omnic():
    ifg = _cosine_interferogram()
    assert list(transform_interferogram(ifg, 1024, 15798.0, 1.0, 0)[1]) == list(omnic.transform_interferogram(ifg, 1024, 15798.0, 1.0, 0)[1])
    path = next((p for p in SPA_PATHS if "PEM/FORMAT/SingleSided.SPA" in str(p)), None)
    if path is not None:
        with SPAFile(path, mode="rb") as spa:
            assert list(recompute_spectrum(spa)[1]) == list(omnic_spectrum(spa)[1])
            assert list(recompute_spectrum(spa, phase_correction="fill")[1]) != list(omnic_spectrum(spa)[1])
    with pytest.raises(ValueError):
        transform_interferogram(ifg, 1024, 15798.0, 1.0, 0, phase_correction="mirror")


def test_remove_mean():
    ifg = _cosine_interferogram()
    centred = ifg - ifg.mean()
    _, plain = transform_interferogram(centred, 1024, 15798.0, 1.0, 0)
    _, removed = transform_interferogram(centred + 1.0, 1024, 15798.0, 1.0, 0, remove_mean=True)
    assert removed == pytest.approx(plain, abs=1e-6)


@lru_cache(maxsize=4)
def _synthetic_interferogram(shift=0.0, half=8192, laser=15798.0):
    """A broad band with a narrow absorption, ZPD at half + shift samples."""
    opd = (np.arange(2 * half) - half - shift) / (2 * laser)
    nu = np.arange(500.0, 4000.0, 0.5)
    source = np.exp(-((nu - 2000.0) / 600.0) ** 2) * (1 - 0.6 * np.exp(-((nu - 1600.0) / 3.0) ** 2))
    values = sum((source[i:i + 500, None] * np.cos(2 * np.pi * nu[i:i + 500, None] * opd)).sum(axis=0)
                 for i in range(0, len(nu), 500))
    values = values / source.sum()
    values.flags.writeable = False
    return values


def _single_sided_error(shift, short=64, **options):
    laser, size, half = 15798.0, 32768, 8192
    _, truth = omnic.transform_interferogram(_synthetic_interferogram(), half, laser, 1.0, 0, size)
    values = _synthetic_interferogram(shift)[half - short:]
    _, beam = transform_interferogram(values, short, laser, 1.0, 0, size, **options)
    band = truth > 0.05 * truth.max()
    return np.sqrt(np.mean((beam[band] - truth[band]) ** 2)) / truth.max()


def test_ramps():
    u = np.linspace(-1, 1, 41)
    for name in extensions.RAMPS:
        r = extensions._ramp(name, u)
        assert r[0] == pytest.approx(0, abs=1e-12) and r[-1] == pytest.approx(1)
        assert r + r[::-1] == pytest.approx(1)
    t = (u + 1) / 2
    assert extensions._ramp("smoothstep1", u) == pytest.approx(3 * t ** 2 - 2 * t ** 3)
    # The general weighting with the linear ramp is OMNIC's.
    n, z = 1000, 100
    weights = extensions._weights(0, n, z, "linear", np.arange(n) - float(z))
    assert weights == pytest.approx(omnic._weight(0, n, z), abs=1e-12)
    assert _single_sided_error(0.0, ramp="quintic") < _single_sided_error(0.0)
    with pytest.raises(ValueError):
        transform_interferogram(_cosine_interferogram(), 1024, 15798.0, 1.0, 0, ramp="cubic")


def test_detrend():
    values = _synthetic_interferogram()[8192 - 64:]
    drift = values + 0.01 + 1e-5 * np.arange(len(values))
    _, clean = transform_interferogram(values, 64, 15798.0, 1.0, 0, 32768)
    _, plain = transform_interferogram(drift, 64, 15798.0, 1.0, 0, 32768)
    _, detrended = transform_interferogram(drift, 64, 15798.0, 1.0, 0, 32768, detrend=True)
    assert np.abs(detrended - clean).max() < 0.2 * np.abs(plain - clean).max()


def test_subsample_zpd():
    for shift in (0.0, 0.37, -0.25):
        assert subsample_zpd(_synthetic_interferogram(shift)[8192 - 64:], 64, 32768) == pytest.approx(shift, abs=0.02)


def test_zpd_correction():
    plain = _single_sided_error(0.37)
    assert _single_sided_error(0.37, zpd_correction="centre") < 0.05 * plain
    assert _single_sided_error(0.37, zpd_correction="rahmelow") < 0.05 * plain
    with pytest.raises(ValueError):
        transform_interferogram(_cosine_interferogram(), 1024, 15798.0, 1.0, 0, phase_correction="forman", zpd_correction="centre")


def test_forman():
    """Better than Mertz with a displaced centreburst, close to it otherwise."""
    assert _single_sided_error(5.0, phase_correction="forman") < 0.2 * _single_sided_error(5.0)
    assert _single_sided_error(0.0, phase_correction="forman") < 2e-3


def test_phased_fill():
    """Far better than Mertz and Forman with a displaced centreburst, as good as Mertz otherwise."""
    assert extensions.FILL == "fill"
    assert _single_sided_error(5.0, phase_correction="fill") < 0.05 * _single_sided_error(5.0)
    assert _single_sided_error(5.0, phase_correction="fill") < 0.5 * _single_sided_error(5.0, phase_correction="forman")
    assert _single_sided_error(0.0, phase_correction="fill") < 1e-5
    # ZPD at n / 2 (one point more before than after) is trimmed to +-L.
    values = _synthetic_interferogram()[8192 - 64: 8192 + 64]
    assert np.all(np.isfinite(transform_interferogram(values, 64, 15798.0, 1.0, 0, phase_correction="fill")[1]))
    with pytest.raises(ValueError):
        transform_interferogram(values, 64, 15798.0, 1.0, 0, phase_correction="fill", zpd_correction="centre")
    with pytest.raises(ValueError):
        transform_interferogram(values, 64, 15798.0, 1.0, 0, phase_correction="fill", stored_phase=np.zeros(512))
