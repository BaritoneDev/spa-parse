"""
Experimental: OMNIC's interferogram-to-spectrum method
(docs/processing/transform.md).
This module follows OMNIC's method with standard numerics (an exact FFT,
double precision; see below); the options beyond it
(other ramps, Forman, the phased fill, ZPD corrections, ...) are in
transform_extensions.

The method, per interferogram (rapid scan):

1. no mean removal: OMNIC's DC correction (dc_correct()) runs on the raw
   scans, so the stored interferogram is transformed as it is;
2. apodize over L = points - ZPD (x = (i - ZPD) / L); unless ZPD is exactly
   points / 2, multiply by the Mertz ramp i / ZPD below 2 x ZPD and 2 beyond;
3. subtract the straight line from the first to the last point (both ends
   then 0), pad with zeros to the FFT size and rotate ZPD to sample 0; the FFT size is
   pow2ceil(points - ZPD) << (zero fill + 1), stored as SpectrumMeta.FFT_points;
4. phase: phase_points (default 200) points around ZPD, at most 2 x ZPD,
   under the main apodization with L = phase_points / 2, padded and rotated
   the same way into phase_fft_points (default 1024, at most the FFT
   size), and interpolated linearly onto the spectrum bins;
5. correction: Mertz re cos(phi) + im sin(phi); de Haseth the same with
   phi = atan(im / re) (mod pi); power spectrum |F|.  The FFT is one-sided:
   every bin but DC doubled;
6. the FFT bins lie at k / (FFT_points * dx) with dx = sample_spacing /
   (2 * InterferogramMeta.laser_frequency).  OMNIC resamples them onto
   the stored axis, whose step uses the header laser frequency (15798 cm-1
   HeNe equivalent): on HeNe benches the bins coincide, on the iS5 (about
   11720 cm-1 reference laser) they are resampled (4-point Catmull-Rom);
7. single beam = S / BenchOptics.gain (the stored interferogram is in
   volts after the amplifier; gain 8 gives exactly 1/8);
8. %T = 100 * S_sample / S_background, absorbance = -log10 of the ratio.

Not covered: Raman, demodulated step-scan channels (DCPEM to about 3e-4),
spectra processed after collection (atmospheric suppression, ATR
correction, ...; see ProcessingFlags and the history), and OMNIC's detector
linearization: the stored interferogram is the one that was transformed.
Where OMNIC differs, by design: OMNIC pads with a straight line from the
last point back to the first (within 6e-5 of the detrending here), its FFT
drifts in gain by about 1e-8 per bin, its de Haseth correction negates the
spectrum when most real parts are negative, unknown apodization codes give
Happ-Genzel (here: ValueError), its 3-term Blackman-Harris uses its own
coefficients, and it computes in float32.  Not implemented: the trimming of
single-scan interferograms and an automatic sign flip in one collect mode.
"""

import numpy as np

from ..enums import (
    APODIZATION_TYPES,
    PHASE_CORRECTION_TYPES,
    SECTION_TYPES,
    UNIT_TYPES,
)


# Norton-Beer coefficients of (1 - x^2)^i.
_NORTON_BEER = {
    APODIZATION_TYPES.NB_WEAK: (0.384093, -0.087577, 0.703484),
    APODIZATION_TYPES.NB_MEDIUM: (0.152442, -0.136176, 0.983734),
    APODIZATION_TYPES.NB_STRONG: (0.045335, 0.0, 0.554883, 0.0, 0.399782),
}

# OMNIC's default phase points and phase FFT size, unless the bench or the settings override them.
PHASE_POINTS = 200
PHASE_FFT_POINTS = 1024


def _blackman_harris_4(a):
    return (0.35875 + 0.48829 * np.cos(np.pi * a) + 0.14128 * np.cos(2 * np.pi * a)
            + 0.01168 * np.cos(3 * np.pi * a))


def apodization(kind, x):
    """
    The apodization window at x = distance from ZPD / L (zero for |x| > 1).

    kind is an APODIZATION_TYPES value; unknown values raise ValueError.
    """
    a = np.abs(np.asarray(x, dtype=float))
    value = int(kind)

    if value == APODIZATION_TYPES.BOXCAR:
        w = np.ones_like(a)
    elif value == APODIZATION_TYPES.TRIANGULAR:
        w = 1 - a
    elif value in _NORTON_BEER:
        u = np.clip(1 - a * a, 0, None)
        w = sum(c * u ** i for i, c in enumerate(_NORTON_BEER[value]))
    elif value == APODIZATION_TYPES.COSINE:
        w = np.cos(np.pi / 2 * a)
    elif value == APODIZATION_TYPES.BLACKMAN_HARRIS_4:
        w = _blackman_harris_4(a)
    elif value == APODIZATION_TYPES.BLACKMAN_HARRIS_3:
        # Harris's 3-term -67 dB set.
        w = 0.42323 + 0.49755 * np.cos(np.pi * a) + 0.07922 * np.cos(2 * np.pi * a)
    elif value == APODIZATION_TYPES.HAPP_GENZEL:
        w = 0.54 + 0.46 * np.cos(np.pi * a)
    else:
        raise ValueError(f"unknown apodization {value}")

    return np.where(a <= 1, w, 0.0)


def fft_size(points, zpd, zero_fill):
    """OMNIC's FFT size: the points after ZPD up to a power of two, << (zero fill + 1)."""
    return (1 << int(np.ceil(np.log2(points - zpd)))) << (int(zero_fill) + 1)


def dc_correct(values, peak, channels=1):
    """
    Remove the DC level of a raw scan: subtract the mean of the points more
    than 32 from the nominal peak location.  Interleaved multi-channel data
    gets one level per channel over every channels-th point, peak and points
    counted per channel.  OMNIC does this to each scan before co-adding (but
    divides the sum by points - 63, not by the count); with a constant DC the
    co-add gives the same.
    """
    y = np.array(values, dtype=float)

    for channel in range(channels):
        part = y[channel::channels]
        far = np.abs(np.arange(len(part)) - int(peak)) > 32
        part -= part[far].mean()

    return y


def _rotate(values, zpd, size):
    """
    Subtract the straight line from the first to the last point, pad with
    zeros to size, then put zpd first.  Removing the line makes both ends 0,
    so the zero fill adds no step.
    """
    n = len(values)
    values = np.asarray(values, dtype=float)
    if n > 1:
        values = values - np.linspace(values[0], values[-1], n)
    buffer = np.zeros(max(size, n))
    buffer[:n] = values
    return np.roll(buffer[:size], -zpd)


def _real_fft(values):
    """
    FFT of a real array, one-sided: bins 0 ... size/2 - 1, doubled except DC
    (the negative frequencies folded in), kernel exp(-i).
    """
    out = 2 * np.fft.fft(values)[: len(values) // 2]
    out[0] /= 2
    return out


def _kind(kind):
    return APODIZATION_TYPES(kind) if int(kind) in APODIZATION_TYPES._value2member_map_ else int(kind)


def _check_zpd(n, z):
    if not 0 < z <= n // 2:
        raise ValueError(f"ZPD {z} of {n} points: OMNIC transforms only with ZPD in the first half")


def _bins(size, laser_frequency, sample_spacing):
    return np.arange(size // 2) * 2 * laser_frequency / (sample_spacing * size)


def _weight(kind, n, z):
    """OMNIC's window times its Mertz ramp, in OMNIC's own arithmetic."""
    idx = np.arange(n)
    weight = apodization(kind, (idx - z) / (n - z))

    if z != n // 2:
        weight = weight * np.where(idx < 2 * z, idx / z, 2.0)

    return weight


def _on_bins(angle, npt, size):
    # Phase bin j sits at spectrum bin j * size / npt; the last one is held.
    return np.interp(np.arange(size // 2) * npt / size, np.arange(len(angle)), angle)


def _phase(y, z, kind, size, points, npt, de_haseth=False, centre=0.0, rotate=_rotate):
    """
    OMNIC's phase on the spectrum bins: points around ZPD (at most 2 z) under
    the window with L = points / 2, rotated into an npt-point FFT (at most
    size).  centre and rotate serve transform_extensions.
    """
    m = max(2, min(int(points), 2 * z))
    k = np.arange(m)
    segment = y[z - m // 2: z - m // 2 + m] * apodization(kind, (k - m // 2 - centre) / (m - m // 2))
    npt = min(int(npt), size)
    p = _real_fft(rotate(segment, m // 2, npt))

    if de_haseth:
        with np.errstate(divide="ignore", invalid="ignore"):
            angle = np.where(p.real == 0, np.pi / 2, np.arctan(p.imag / p.real))
        angle = np.unwrap(angle, period=np.pi)
    else:
        angle = np.unwrap(np.angle(p))

    return _on_bins(angle, npt, size)


def _check_phase_correction(phase_correction):
    if isinstance(phase_correction, str):
        raise ValueError(f"phase correction {phase_correction!r} is not OMNIC's: see transform_extensions")


def _phase_or_stored(y, z, kind, size, phase_correction, phase_points, phase_fft_points, stored_phase,
                     centre=0.0):
    if stored_phase is not None:
        angle = np.asarray(stored_phase, dtype=float)
        return _on_bins(angle, 2 * len(angle), size)

    de_haseth = phase_correction == PHASE_CORRECTION_TYPES.DE_HASETH
    return _phase(y, z, kind, size, phase_points, phase_fft_points, de_haseth, centre)


def _correct(spectrum, y, z, kind, size, phase_correction, phase_points, phase_fft_points, stored_phase,
             centre=0.0):
    """OMNIC's phase correction of the spectrum (bins 0 ... size/2 - 1)."""
    if phase_correction == PHASE_CORRECTION_TYPES.POWERSPECTRUM:
        return np.abs(spectrum)

    phase = _phase_or_stored(y, z, kind, size, phase_correction, phase_points, phase_fft_points, stored_phase,
                             centre)

    return spectrum.real * np.cos(phase) + spectrum.imag * np.sin(phase)


def transform_interferogram(values, zpd, laser_frequency, sample_spacing, apodization, fft_points=None, zero_fill=2,
                            phase_correction=PHASE_CORRECTION_TYPES.MERTZ, phase_points=PHASE_POINTS,
                            phase_fft_points=PHASE_FFT_POINTS, stored_phase=None):
    """
    OMNIC's single beam of one interferogram on its own FFT bins.  The
    options beyond OMNIC are in transform_extensions.

    values           interferogram samples, transformed as given (OMNIC's DC
                     correction runs on the raw scans, see dc_correct())
    zpd              index of the centreburst (InterferogramMeta.points_ZPD_int),
                     at most points / 2 as in OMNIC
    laser_frequency  reference laser wavenumber of the interferogram
                     (InterferogramMeta.laser_frequency)
    sample_spacing, apodization
                     SpectrumMeta.sample_spacing, SpectrumMeta.apodization
                     (APODIZATION_TYPES)
    fft_points       SpectrumMeta.FFT_points; None: from zero_fill (0, 1, 2)
    phase_correction PHASE_CORRECTION_TYPES (SpectrumMeta.phase)
    phase_points, phase_fft_points
                     points of the phase segment and size of its FFT
    stored_phase     a phase (radians) to use instead of the computed one, on
                     the phase FFT's bins (OMNIC stores phase_fft_points / 2
                     values); one value per returned bin also works

    Returns (wavenumbers ascending, single beam), fft_points / 2 bins.
    """
    _check_phase_correction(phase_correction)
    y = np.asarray(values, dtype=float)
    n, z = len(y), int(zpd)
    _check_zpd(n, z)
    kind = _kind(apodization)
    size = int(fft_points) if fft_points else fft_size(n, z, zero_fill)

    spectrum = _real_fft(_rotate(y * _weight(kind, n, z), z, size))
    beam = _correct(spectrum, y, z, kind, size, phase_correction, phase_points, phase_fft_points, stored_phase)
    return _bins(size, laser_frequency, sample_spacing), beam


def resample(wavenumbers, bins, values):
    """
    values on the evenly spaced bins, at wavenumbers: OMNIC's 4-point
    Catmull-Rom interpolation (exact where the two coincide).
    """
    values = np.asarray(values, dtype=float)
    f = np.clip((np.asarray(wavenumbers, dtype=float) - bins[0]) / (bins[1] - bins[0]), 0, len(values) - 1)
    i = np.clip(np.floor(f).astype(int), 0, len(values) - 2)
    t = f - i
    padded = np.pad(values, (1, 2), mode="edge")  # the end points repeat
    before, y0, y1, y2 = padded[i], padded[i + 1], padded[i + 2], padded[i + 3]
    return ((3 * t ** 3 - 5 * t ** 2 + 2) * y0 + (t ** 3 - t ** 2) * y2
            - (3 * t ** 3 - 4 * t ** 2 - t) * y1 - (t ** 3 - 2 * t ** 2 + t) * before) / 2


def single_beam(values, zpd, laser_frequency, fft_points, sample_spacing, apodization, wavenumbers,
                transform=transform_interferogram, **options):
    """
    transform() (transform_interferogram()) at wavenumbers (the stored
    axis); options go to transform().  A stored axis on the FFT bins (a HeNe
    bench) takes the nearest bin: it is stored in single precision, up to
    1e-3 cm-1 off, and interpolating across that offset adds error.  Any
    other axis is resampled.
    """
    bins, beam = transform(values, zpd, laser_frequency, sample_spacing, apodization, fft_points=fft_points, **options)
    position = (np.asarray(wavenumbers, dtype=float) - bins[0]) / (bins[1] - bins[0])
    nearest = np.rint(position)

    if np.all(np.abs(position - nearest) < 0.01) and nearest.min() >= 0 and nearest.max() < len(beam):
        return beam[nearest.astype(int)]

    return resample(wavenumbers, bins, beam)


def recompute_spectrum(spa, transform=transform_interferogram, **options):
    """
    Recompute an SPAFile's spectrum from its stored interferograms.

    Returns (x, y) on the stored axis, in the stored order and units:
    single beam (sample interferogram), %T or absorbance (sample and
    background interferograms).  options go to transform(); the
    apodization and phase correction default to the stored ones, with
    OMNIC's meaning of the apodization value.  Raises ValueError when
    the file lacks the interferograms or uses another unit.
    """
    meta = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)[0]
    spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]
    x = np.asarray(spectrum.x)

    apodization = options.pop("apodization", int(meta.apodization))
    options.setdefault("phase_correction", meta.phase)

    # OMNIC divides each single beam by the amplifier gain (BenchOptics.gain;
    # SpectrumMeta.background_gain for the background, equal in all files).
    bench = spa.bench_optics
    gain = bench.gain if bench is not None and bench.gain > 0 else 1.0
    background_gain = meta.background_gain if meta.background_gain > 0 else gain

    beams = []

    for data_type, meta_type, beam_gain in (
        (SECTION_TYPES.SAMPLE_INTERFEROGRAM, SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM, gain),
        (SECTION_TYPES.BACKGROUND_INTERFEROGRAM, SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM, background_gain),
    ):
        data = spa.payloads_of(data_type)
        info = spa.payloads_of(meta_type)

        if data and info:
            beams.append(single_beam(
                data[0].values, info[0].points_ZPD_int, info[0].laser_frequency,
                meta.FFT_points, meta.sample_spacing, apodization, x, transform, **options,
            ) / beam_gain)

    unit = meta.dataunit

    if not beams:
        raise ValueError("no sample interferogram")

    if unit == UNIT_TYPES.SINGLE_BEAM_VOLTS:
        return x, beams[0]

    if len(beams) < 2:
        raise ValueError(f"{unit!r} needs a background interferogram")

    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = beams[0] / beams[1]

        if unit == UNIT_TYPES.TRANSMITTANCE_PERCENT:
            return x, 100 * ratio
        if unit == UNIT_TYPES.ABSORBANCE:
            return x, -np.log10(ratio)

    raise ValueError(f"recomputing {unit!r} is not supported")
