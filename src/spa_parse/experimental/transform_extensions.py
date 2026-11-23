"""
Experimental: options beyond OMNIC for the interferogram transform
(docs/processing/transform-extensions.md).

transform.py follows OMNIC's method; this module adds what OMNIC does not do.
transform_interferogram(), single_beam() and recompute_spectrum() here take
the same arguments as there, plus the options below.  With every option off
they call transform.py's, so the result is identical to it.

remove_mean      subtract the mean first
ramp             RAMPS: the Mertz ramp's shape; "linear" is OMNIC's
detrend          subtract a line fitted to the points more than 32 from ZPD
phase_correction FORMAN or FILL besides OMNIC's PHASE_CORRECTION_TYPES
zpd_correction   ZPD_CORRECTIONS: correct for a centreburst between samples
"""

from math import comb

import numpy as np

from ..enums import APODIZATION_TYPES, PHASE_CORRECTION_TYPES
from . import transform as omnic
from .transform import PHASE_FFT_POINTS, PHASE_POINTS, apodization, fft_size

RAMPS = ("linear", "quintic", "smoothstep1", "smoothstep2", "smoothstep3", "smoothstep4")
ZPD_CORRECTIONS = (None, "centre", "rahmelow")
FORMAN = "forman"
FILL = "fill"


def _ramp(name, u):
    """
    The Mertz ramp r(u) at u = (position - ZPD) / ZPD, clipped to -1 ... 1:
    0 at -1, 1 at +1, r(u) + r(-u) = 1.  'linear' is OMNIC's; 'quintic'
    0.5 + 1.25 u^3 - 0.75 u^5 is Bruker OPUS's (Rahmelow & Huebner 1997,
    eq. 17); 'smoothstep<k>' is S_k((u + 1) / 2) (Grindeanu et al. 2019, eq. 1).
    """
    u = np.clip(u, -1, 1)

    if name == "linear":
        return (u + 1) / 2
    if name == "quintic":
        return 0.5 + 1.25 * u ** 3 - 0.75 * u ** 5
    if name in RAMPS:
        k = int(name[len("smoothstep"):])
        t = (u + 1) / 2
        return t ** (k + 1) * sum(comb(j + k, j) * comb(2 * k + 1, k - j) * (-t) ** j for j in range(k + 1))

    raise ValueError(f"unknown ramp {name!r}")


def _weights(kind, n, z, ramp, x, centre=0.0):
    """
    Window x 2 ramp at x = position - z (continuous), centred on z + centre;
    0 outside the record (-z ... n - 1 - z).
    """
    w = apodization(kind, (x - centre) / (n - z))

    if z != n // 2:
        w = w * 2 * _ramp(ramp, (x - centre) / z)

    return np.where((x >= -z) & (x <= n - 1 - z), w, 0.0)


def subsample_zpd(values, zpd, size, points=256, passes=3):
    """
    The true ZPD minus zpd, in samples, from the slope of a low-resolution
    phase: points around zpd under a triangular window centred on the
    estimate, a size-point FFT, a straight line fitted to the unwrapped phase
    weighted by |P| over the bins above 5 % of its maximum; passes times.
    """
    y = np.asarray(values, dtype=float)
    m = int(min(points // 2, zpd, len(y) - 1 - zpd))
    k = np.arange(-m, m)
    bins = np.arange(size // 2)
    d = 0.0

    for _ in range(passes):
        buffer = np.zeros(size)
        buffer[k % size] = y[zpd - m: zpd + m] * apodization(APODIZATION_TYPES.TRIANGULAR, (k - d) / max(m, 1))
        p = np.fft.fft(buffer)[: size // 2]
        amplitude = np.abs(p)
        ok = amplitude > 0.05 * amplitude.max()
        slope, _ = np.polyfit(bins[ok], np.unwrap(np.angle(p))[ok], 1, w=amplitude[ok])
        d = -slope * size / (2 * np.pi)

    return d


def _reapodize(beam, kind, n, z, ramp, d, size):
    """
    Rahmelow & Huebner's apodization correction, done exactly: the beam is the
    transform of the interferogram centred on its true ZPD (z + d) times the
    even part of the weighting as applied; replace that by the window centred
    on the true ZPD.
    """
    full = np.zeros(size)
    full[: size // 2] = beam / 2
    full[0] = beam[0]                   # OMNIC does not double DC
    full[size // 2 + 1:] = full[1: size // 2][::-1]
    interferogram = np.fft.ifft(full).real

    t = np.arange(size)
    t = np.where(t < size // 2, t, t - size).astype(float)
    even = 0.5 * (_weights(kind, n, z, ramp, d + t) + _weights(kind, n, z, ramp, d - t))
    wanted = apodization(kind, t / (n - z)) * (np.abs(t) <= n - 1 - z - abs(d))
    ok = even > 0.05 * even.max()
    corrected = np.where(ok, interferogram * wanted / np.where(ok, even, 1.0), 0.0)

    out = 2 * np.fft.fft(corrected).real[: size // 2]
    out[0] /= 2
    return out


def _zero_pad(values, zpd, size):
    """Pad to size with zeros, then put zpd first (the phased fill's rotation)."""
    buffer = np.zeros(size)
    buffer[(np.arange(len(values)) - zpd) % size] = values
    return buffer


def _phased_fill(y, z, size, kind, ramp, phase_points):
    """
    The phased fill: the offsets before ZPD that were not measured (-L ...
    -z - 1, L points after ZPD) are rebuilt from a low-resolution Mertz
    spectrum and its phase rather than reflected (as in SSA 2012 and
    Ben-David 2002), since the nonlinear phase of real records is not
    symmetric.  The double-sided record then takes the window symmetrically,
    no ramp, and the phase of every measured point around ZPD (+-z).

    1. phi1: the usual phase segment (phase_points).
    2. S0 = 2 Re(FFT(y * 2r) e^-i phi1); 2r is the Mertz ramp, only when the
       record is single-sided (L > 1.5 z).
    3. The missing offsets: the inverse FFT of the Hermitian (S0 / 2) e^i phi1.
    4. phi2: the phase of the 2z points around ZPD.
    5. 2 Re(FFT(window(j / (n - z)) * record) e^-i phi2), j = -L ... L.

    Both phases take the full FFT size (no interpolation) and every FFT zero
    padding: as studied.  OMNIC's straight-line padding of the phase segment
    moves the result by up to 4 % of the peak.
    """
    n = len(y)
    if z > n - 1 - z:                   # ZPD at n / 2: one point more before than after
        cut = 2 * z - (n - 1)
        y, z, n = y[cut:], z - cut, n - cut
    L = n - 1 - z
    j = np.arange(-L, L + 1)

    phi1 = omnic._phase(y, z, kind, size, phase_points, size, rotate=_zero_pad)
    ramp_weight = 2 * _ramp(ramp, (np.arange(n) - z) / z) if L > 1.5 * z else 1.0
    s0 = 2 * (np.fft.fft(_zero_pad(y * ramp_weight, z, size))[: size // 2] * np.exp(-1j * phi1)).real

    full = np.zeros(size, dtype=complex)
    full[: size // 2] = s0 / 2 * np.exp(1j * phi1)
    full[size // 2 + 1:] = np.conj(full[1: size // 2][::-1])
    record = np.fft.ifft(full).real[j % size]
    record[j >= -z] = y

    phi2 = omnic._phase(y, z, kind, size, 2 * z, size, rotate=_zero_pad)
    spectrum = omnic._real_fft(_zero_pad(record * apodization(kind, j / (n - z)), L, size))
    return spectrum.real * np.cos(phi2) + spectrum.imag * np.sin(phi2)


def transform_interferogram(values, zpd, laser_frequency, sample_spacing, apodization, fft_points=None, zero_fill=2,
                            phase_correction=PHASE_CORRECTION_TYPES.MERTZ, phase_points=PHASE_POINTS,
                            phase_fft_points=PHASE_FFT_POINTS, stored_phase=None,
                            remove_mean=False, ramp="linear", detrend=False, forman_kernel=1024,
                            zpd_correction=None):
    """
    transform.transform_interferogram() with the options beyond OMNIC (all
    off by default; then the result is transform.py's):

    remove_mean      subtract the mean first
    ramp             RAMPS: the Mertz ramp's shape; "linear" is OMNIC's
    detrend          subtract a line fitted to the points more than 32 from
                     ZPD
    phase_correction also FORMAN: convolve with the phase kernel
                     (forman_kernel points each side, triangular taper), then
                     the real part; or FILL: the phased fill (_phased_fill();
                     phase_points sets its first phase, phase_fft_points does
                     not apply)
    zpd_correction   "centre": window, ramp and phase window centred on the
                     sub-sample ZPD (subsample_zpd()); "rahmelow": only the
                     phase window, then Rahmelow & Huebner's re-apodization;
                     not with FORMAN or FILL

    Returns (wavenumbers ascending, single beam), fft_points / 2 bins.
    """
    forman = isinstance(phase_correction, str) and phase_correction == FORMAN
    fill = isinstance(phase_correction, str) and phase_correction == FILL

    if isinstance(phase_correction, str) and not (forman or fill):
        raise ValueError(f"unknown phase correction {phase_correction!r}")
    if ramp not in RAMPS:
        raise ValueError(f"unknown ramp {ramp!r}")
    if zpd_correction not in ZPD_CORRECTIONS:
        raise ValueError(f"unknown ZPD correction {zpd_correction!r}")
    if forman and zpd_correction:
        raise ValueError("the Forman correction does not combine with a ZPD correction")
    if fill and (zpd_correction or stored_phase is not None):
        raise ValueError("the phased fill does not combine with a ZPD correction or a stored phase")

    y = np.asarray(values, dtype=float)
    if remove_mean:
        y = y - y.mean()
    n, z = len(y), int(zpd)
    omnic._check_zpd(n, z)

    if detrend:
        idx = np.arange(n)
        far = np.abs(idx - z) > 32
        slope, intercept = np.polyfit(idx[far], y[far], 1)
        y = y - (slope * idx + intercept)

    omnic_options = dict(fft_points=fft_points, zero_fill=zero_fill, phase_correction=phase_correction,
                         phase_points=phase_points, phase_fft_points=phase_fft_points, stored_phase=stored_phase)

    if not (forman or fill or zpd_correction or ramp != "linear"):
        return omnic.transform_interferogram(y, z, laser_frequency, sample_spacing, apodization, **omnic_options)

    kind = omnic._kind(apodization)
    size = int(fft_points) if fft_points else fft_size(n, z, zero_fill)
    bins = omnic._bins(size, laser_frequency, sample_spacing)

    if fill:
        return bins, _phased_fill(y, z, size, kind, ramp, phase_points)

    d = subsample_zpd(y, z, size) if zpd_correction else 0.0

    if ramp == "linear" and zpd_correction != "centre":
        weight = omnic._weight(kind, n, z)
    else:
        weight = _weights(kind, n, z, ramp, np.arange(n) - float(z), d if zpd_correction == "centre" else 0.0)

    phase_options = (phase_correction, phase_points, phase_fft_points, stored_phase)

    if forman:
        full = np.zeros(size, dtype=complex)
        full[: size // 2] = np.exp(-1j * omnic._phase_or_stored(y, z, kind, size, *phase_options))
        full[size // 2 + 1:] = np.conj(full[1: size // 2][::-1])
        kernel = np.fft.ifft(full).real
        half = min(int(forman_kernel), (n - 1) // 2)
        j = np.arange(-half, half + 1)
        y = np.convolve(y, kernel[j % size] * (1 - np.abs(j) / (half + 1)), mode="same")
        return bins, omnic._real_fft(omnic._rotate(y * weight, z, size)).real

    spectrum = omnic._real_fft(omnic._rotate(y * weight, z, size))
    beam = omnic._correct(spectrum, y, z, kind, size, *phase_options, centre=d)

    if zpd_correction == "rahmelow":
        beam = _reapodize(beam, kind, n, z, ramp, d, size)

    return bins, beam


def single_beam(values, zpd, laser_frequency, fft_points, sample_spacing, apodization, wavenumbers, **options):
    """transform.single_beam() with the options of transform_interferogram() here."""
    return omnic.single_beam(values, zpd, laser_frequency, fft_points, sample_spacing, apodization, wavenumbers,
                             transform_interferogram, **options)


def recompute_spectrum(spa, **options):
    """transform.recompute_spectrum() with the options of transform_interferogram() here."""
    return omnic.recompute_spectrum(spa, transform_interferogram, **options)
