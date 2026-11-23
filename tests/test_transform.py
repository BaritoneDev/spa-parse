"""Tests for spa_parse.experimental.transform (OMNIC's interferogram FFT)."""
import numpy as np
import pytest

from conftest import SPA_PATHS

from spa_parse import APODIZATION_TYPES, PHASE_CORRECTION_TYPES, SECTION_TYPES, SPAFile
from spa_parse.experimental import transform as transform_module
from spa_parse.experimental import apodization, dc_correct, fft_size, recompute_spectrum, resample, single_beam, transform_interferogram


def test_apodization_windows():
    x = np.array([0.0, 0.5, 1.0, 1.5])

    assert list(apodization(APODIZATION_TYPES.BOXCAR, x)) == [1, 1, 1, 0]
    assert list(apodization(APODIZATION_TYPES.TRIANGULAR, x)) == [1, 0.5, 0, 0]
    assert apodization(APODIZATION_TYPES.HAPP_GENZEL, x)[[0, 2]] == pytest.approx([1.0, 0.08])
    # Norton-Beer: 1 at ZPD; at the edge the constant term remains.
    for kind, edge in ((APODIZATION_TYPES.NB_WEAK, 0.384093), (APODIZATION_TYPES.NB_MEDIUM, 0.152442), (APODIZATION_TYPES.NB_STRONG, 0.045335)):
        assert apodization(kind, 0.0) == pytest.approx(1.0, abs=1e-5)
        assert apodization(kind, 1.0) == pytest.approx(edge)


def test_single_beam_of_a_cosine_peaks_at_its_wavenumber():
    laser, ss, n_fft, zpd = 15798.0, 1.0, 8192, 1024
    dx = ss / (2 * laser)
    nu0 = 2000.0
    ifg = 1.0 + np.cos(2 * np.pi * nu0 * (np.arange(2048) - zpd) * dx)

    x = np.linspace(1500, 2500, 2001)
    s = single_beam(ifg, zpd, laser, n_fft, ss, APODIZATION_TYPES.HAPP_GENZEL, x)

    assert abs(x[np.argmax(s)] - nu0) < 2 * laser / (ss * n_fft)
    assert s.max() > 0  # phase-corrected to a positive band


def test_single_sided_mertz_matches_double_sided():
    """A single-sided cut of a symmetric interferogram gives the double-sided single beam: the Mertz ramp
    (0 at -ZPD, 1 at +ZPD) and the long side beyond +ZPD count each path difference once, at the double-sided scale."""
    laser, ss, n_fft, half = 15798.0, 1.0, 32768, 8192
    dx = ss / (2 * laser)
    opd = (np.arange(2 * half) - half) * dx
    nu = np.arange(500.0, 4000.0, 0.5)
    source = np.exp(-((nu - 2000.0) / 600.0) ** 2) * (1 - 0.6 * np.exp(-((nu - 1600.0) / 3.0) ** 2))  # a narrow band
    ifg = (source[:, None] * np.cos(2 * np.pi * nu[:, None] * opd)).sum(axis=0) / source.sum()

    x = np.linspace(800, 3500, 2701)
    double = single_beam(ifg, half, laser, n_fft, ss, APODIZATION_TYPES.HAPP_GENZEL, x)
    short = 256
    single = single_beam(ifg[half - short:], short, laser, n_fft, ss, APODIZATION_TYPES.HAPP_GENZEL, x)

    band = double > 0.05 * double.max()
    assert single[band] == pytest.approx(double[band], rel=1e-4)  # apodization lengths 8191 and 8192


def test_apodization_windows_6_to_8():
    """Cosine (6), 4-term (7) and 3-term Blackman-Harris (8, Harris's coefficients); unknown codes raise."""
    x = np.array([0.0, 0.5, 1.0])

    assert apodization(APODIZATION_TYPES.COSINE, x) == pytest.approx([1.0, np.cos(np.pi / 4), 0.0])
    assert apodization(7, x) == pytest.approx([1.0, 0.35875 - 0.14128, 0.35875 - 0.48829 + 0.14128 - 0.01168])
    assert apodization(8, x) == pytest.approx([1.0, 0.42323 - 0.07922, 0.42323 - 0.49755 + 0.07922])
    with pytest.raises(ValueError):
        apodization(99, x)


def test_fft_size():
    assert fft_size(2048, 1024, 2) == 8192
    assert fft_size(67584, 2048, 0) == 131072
    assert fft_size(1000, 100, 1) == 4096


def _cosine_interferogram(sign=1.0, points=2048, zpd=1024, nu0=2000.0, laser=15798.0):
    dx = 1.0 / (2 * laser)
    return sign * np.cos(2 * np.pi * nu0 * (np.arange(points) - zpd) * dx)


def test_zpd_must_be_in_the_first_half():
    with pytest.raises(ValueError):
        transform_interferogram(_cosine_interferogram(points=2048, zpd=1100), 1100, 15798.0, 1.0, 0)


def test_phase_corrections():
    ifg = _cosine_interferogram()
    bins, mertz = transform_interferogram(ifg, 1024, 15798.0, 1.0, 0)
    assert len(bins) == fft_size(2048, 1024, 2) // 2
    peak = np.argmax(mertz)

    _, power = transform_interferogram(ifg, 1024, 15798.0, 1.0, 0, phase_correction=PHASE_CORRECTION_TYPES.POWERSPECTRUM)
    assert power[peak] == pytest.approx(mertz[peak], rel=1e-6)

    # de Haseth takes the phase mod pi, so an inverted interferogram gives the inverted spectrum.
    _, inverted = transform_interferogram(-ifg, 1024, 15798.0, 1.0, 0, phase_correction=PHASE_CORRECTION_TYPES.DE_HASETH)
    assert inverted[peak] == pytest.approx(-mertz[peak], rel=1e-6)

    # A symmetric interferogram has phase 0, so a stored zero phase changes nothing at the band.
    _, stored = transform_interferogram(ifg, 1024, 15798.0, 1.0, 0, stored_phase=np.zeros(len(bins)))
    assert stored[peak] == pytest.approx(mertz[peak], rel=1e-6)
    # OMNIC stores the phase on the phase FFT's bins.
    _, short = transform_interferogram(ifg, 1024, 15798.0, 1.0, 0, stored_phase=np.zeros(512))
    assert list(short) == list(stored)


def test_real_fft_is_one_sided():
    """An exact FFT, every bin but DC doubled."""
    values = np.random.default_rng(1).normal(size=8192)
    exact = 2 * np.fft.fft(values)[:4096]
    exact[0] /= 2
    assert np.allclose(transform_module._real_fft(values), exact, rtol=0, atol=1e-9)


def test_dc_correct():
    values = np.full(200, 3.0)
    values[90:110] = 10.0                                  # centreburst, inside +-32 of the peak
    corrected = dc_correct(values, 100)
    assert corrected[0] == pytest.approx(0.0)              # the mean of the 135 far points

    two = np.empty(400)
    two[0::2], two[1::2] = values, values + 5.0
    both = dc_correct(two, 100, channels=2)
    assert list(both[0::2]) == list(corrected)
    assert both[1] == pytest.approx(0.0)


def test_transform_keeps_the_mean():
    """OMNIC transforms the interferogram as given."""
    ifg = _cosine_interferogram()
    centred = ifg - ifg.mean()
    _, plain = transform_interferogram(centred, 1024, 15798.0, 1.0, 0)
    _, offset = transform_interferogram(centred + 1.0, 1024, 15798.0, 1.0, 0)
    assert offset[0] != pytest.approx(plain[0], abs=1.0)


def test_only_omnic_options():
    """The options beyond OMNIC are in transform_extensions."""
    with pytest.raises(TypeError):
        transform_interferogram(_cosine_interferogram(), 1024, 15798.0, 1.0, 0, ramp="quintic")
    with pytest.raises(ValueError):
        transform_interferogram(_cosine_interferogram(), 1024, 15798.0, 1.0, 0, phase_correction="fill")


def test_resample():
    bins = np.arange(10.0)
    assert list(resample(bins, bins, bins ** 3)) == list(bins ** 3)  # coinciding grids are exact
    x = np.array([2.25, 4.5, 6.75])
    assert resample(x, bins, 3 * bins + 1) == pytest.approx(3 * x + 1)


# (file, unit of the check, tolerance) per class, about 3x the difference from the spectrum OMNIC stored
# (exact FFT and detrended zero fill here): local samples, skipped when absent.  A later fix that helps or hurts a class shows up here.
REPRODUCED = [
    # double-sided, Happ-Genzel
    ("PEM/ATR.SPA", "relative", 1e-5),                    # iS50, InGaAs single beam
    ("Beampath/DTGS.SPA", "relative", 2e-5),              # DTGS single beam
    ("PEM/KramersKronig.SPA", "relative", 1e-5),
    ("PEM/FORMAT/SingleBeam.SPA", "relative", 1e-5),
    # gain 8
    ("spectrochempy/spectre.SPA", "relative", 5e-5),      # MCT single beam
    ("background_EPS_SPC_Fe_10h.SPA", "relative", 1e-5),  # 6700, DTGS single beam, header 521
    # Norton-Beer strong, iS5 (resampled onto the stored axis)
    ("BlackWB1_01.SPA", "absolute", 2e-6),                # absorbance
    ("SF_2%_post-sonication_01.SPA", "absolute", 2e-7),   # absorbance
    # Norton-Beer strong, %T
    ("sample_a_0e0", "relative", 3e-6),                   # iS50, MCT
    # single-sided
    ("PEM/FORMAT/SingleSided.SPA", "relative", 1e-5),     # 128 points before ZPD
    ("0min-1-97C.SPA", "relative", 3e-6),                 # 2048 before ZPD
    ("pricebenjamin/113-degC/11301_2-16.SPA", "relative", 3e-6),  # iS10 %T, 2048 before ZPD
    # DCPEM (apodization 7, the 4-term Blackman-Harris); step-scan is a separate path in OMNIC
    ("15-08-55 2025 (GMT+01-00) - Input B.SPA", "relative", 1e-3),
    ("15-08-55 2025 (GMT+01-00) - Input A.SPA", "relative", 1.5e-3),
]


@pytest.mark.parametrize("name, kind, tolerance", REPRODUCED)
def test_recomputed_spectrum_matches_omnic(name, kind, tolerance):
    path = next((p for p in SPA_PATHS if name in str(p)), None)

    if path is None:
        pytest.skip(f"{name} not present")

    with SPAFile(path, mode="rb") as spa:
        x, y = recompute_spectrum(spa)
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]
        stored = np.array(spectrum.values, dtype=float)
        stored_x = np.asarray(spectrum.x)

    assert np.allclose(x, stored_x)

    error = np.sqrt(np.mean((y - stored) ** 2))
    if kind == "relative":
        error /= np.sqrt(np.mean(stored ** 2))

    assert error < tolerance
