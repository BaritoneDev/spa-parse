"""
Experimental: H2O and CO2 correction with a user reference spectrum, as
OMNIC's (docs/processing/post-processing.md).

h2o_correction(), co2_correction()
    fit the reference's derivative to the sample's over 3400-4000 cm-1
    (H2O) or 2250-2400 cm-1 (CO2), with the reference flattened outside the
    gas bands and its baseline removed, and subtract the scaled reference
h2o_co2_correction()
    OMNIC's "both": one reference, masked for each gas; H2O first, then CO2
    on that result
sequential_correction()
    separate H2O and CO2 references; the result stays in absorbance

Where OMNIC differs, by design: its masked reference keeps the reference's
baseline, so an offset in the reference is subtracted with the gas (twice
by the combined correction); absorbance below -12 converts to 100 %T; its
laser resampling takes the previous point's value where a point falls
exactly on the grid; and its 9-point means divide by 9 even when points
are NaN.

Spectra are Spectrum objects: ascending float32 values as OMNIC holds them,
built with Spectrum.from_arrays() or Spectrum.from_spa().  The result is
cut to the overlap of sample and reference and returned in the sample's
unit, with the processing bits OMNIC sets (44 CO2, 45 H2O) in .bits.
OMNIC ships no references; it defaults to H2O.ref and CO2.ref.  Checked on
synthetic data only.

Not ported, replaced by plain linear interpolation: OMNIC's resampling of a
reference with another spacing.  A reference that still has its
interferogram is re-transformed by OMNIC with the sample's settings; pass
retransform= for that (none is applied by default).
"""

import numpy as np

from ..enums import SECTION_TYPES, UNIT_TYPES

F32 = np.float32
FLT_MIN = 1.1754943508222875e-38
H2O_BIT, CO2_BIT = 45, 44
H2O_FIT = (4000.0, 3400.0)
CO2_FIT = (2400.0, 2250.0)

_PCT_R, _LOG_1_R, _PCT_T, _ABS = (UNIT_TYPES.REFLECTANCE_PERCENT, UNIT_TYPES.LOG_1_R,
                                  UNIT_TYPES.TRANSMITTANCE_PERCENT, UNIT_TYPES.ABSORBANCE)
_R, _T, _ARBITRARY = UNIT_TYPES.REFLECTANCE, UNIT_TYPES.TRANSMITTANCE, UNIT_TYPES.ARBITRARY_UNITS
_KM, _PAS = UNIT_TYPES.KUBELKA_MUNK, UNIT_TYPES.PHOTOACOUSTIC


class Spectrum:
    """
    A spectrum as OMNIC holds it: float32 values on an ascending axis
    x_i = first + i h, h = (last - first) / (n - 1) in float32.

    unit         UNIT_TYPES
    laser        the laser wavenumber (the reference's axis is snapped to
                 laser / 2^k, and resampled when the lasers differ)
    gain         a non-integer gain selects OMNIC's expanded absorbance
                 limits (8 instead of 6)
    interferogram
                 anything; when set, prepare_reference() calls retransform
    bits         processing bits set so far
    """

    def __init__(self, values, first, last, unit, laser=15798.0, gain=1.0, interferogram=None, bits=()):
        self.y = np.asarray(values, dtype=F32).copy()
        self.first = F32(first)
        self.last = F32(last)
        self.unit = unit
        self.laser = F32(laser)
        self.gain = gain
        self.interferogram = interferogram
        self.bits = set(bits)

    @classmethod
    def from_arrays(cls, values, wavenumbers, unit, **options):
        """Either axis order; stored ascending."""
        x = np.asarray(wavenumbers, dtype=np.float64)
        y = np.asarray(values)

        if x[0] > x[-1]:
            x, y = x[::-1], y[::-1]

        return cls(y, x[0], x[-1], unit, **options)

    @classmethod
    def from_spa(cls, spa):
        """The stored spectrum of an SPAFile, with its unit, laser and gain."""
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]
        meta = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)[0]
        bench = spa.bench_optics
        gain = bench.gain if bench is not None and bench.gain > 0 else 1.0
        laser = meta.laser_frequency if meta.laser_frequency > 0 else 15798.0
        return cls.from_arrays(spectrum.values, spectrum.x, meta.dataunit, laser=laser, gain=gain)

    def copy(self):
        return Spectrum(self.y, self.first, self.last, self.unit, self.laser, self.gain, self.interferogram,
                        self.bits)

    @property
    def n(self):
        return self.y.size

    @property
    def h(self):
        return F32((self.last - self.first) / F32(self.n - 1)) if self.n > 1 else F32(1.0)

    def x(self, i=None):
        if i is None:
            i = np.arange(self.n)
        return (np.asarray(i, dtype=F32) * self.h + self.first).astype(F32)

    @property
    def wavenumbers(self):
        return self.x()


# ---------------------------------------------------------------- indexing

def _nearest_index(s, x):
    """OMNIC's nearest index; may lie outside the array."""
    h = float(s.h)
    if h == 0.0:
        return None
    d = float(F32(x)) - float(s.first)
    i1 = int(np.trunc((d - h / 2.0) / h))
    i2 = int(np.trunc((d + h / 2.0) / h))
    x1, x2 = float(s.x(i1)), float(s.x(i2))
    return i2 if abs(float(F32(x)) - x2) <= abs(float(F32(x)) - x1) else i1


def _range_indices(s, a=None, b=None):
    """(i_lo, i_hi, x_lo, x_hi, count) clamped to the array; None if wholly outside."""
    if a is None or b is None:
        return 0, s.n - 1, s.first, s.last, s.n

    lo, hi = min(a, b), max(a, b)
    i, j = _nearest_index(s, lo), _nearest_index(s, hi)
    if i < 0 and j < 0:
        return None
    i, j = max(i, 0), max(j, 0)
    if i >= s.n and j >= s.n:
        return None
    i, j = min(i, s.n - 1), min(j, s.n - 1)
    return i, j, s.x(i), s.x(j), j - i + 1


def _subrange(s, a, b):
    """
    The points over [a, b], rounded outward (tolerance max(|x| 5e-6, 2e-6 h));
    points beyond the array are NaN.
    """
    lo, hi = F32(min(a, b)), F32(max(a, b))
    tmin = F32(float(s.h) * 2e-6)

    i = _nearest_index(s, lo)
    if not (float(s.x(i)) - float(lo) <= max(F32(abs(lo * F32(5e-6))), tmin)):
        i -= 1
    j = _nearest_index(s, hi)
    if not (float(s.x(j)) - float(hi) >= -max(F32(abs(hi * F32(5e-6))), tmin)):
        j += 1

    idx = np.arange(i, j + 1)
    y = np.full(idx.size, np.nan, dtype=F32)
    ok = (idx >= 0) & (idx < s.n)
    y[ok] = s.y[idx[ok]]
    out = s.copy()
    out.y = y
    out.first, out.last = s.x(i), s.x(j)
    return out


# ---------------------------------------------------------------- units

def _to_absorbance_values(p, expand):
    p = np.asarray(p, dtype=F32)
    floor, cap = (1e-6, 8.0) if expand else (1e-4, 6.0)
    out = np.full(p.shape, np.nan, dtype=F32)
    ok = ~np.isnan(p) & (p >= floor)
    out[ok] = (np.log(p[ok].astype(np.float64) / 100.0) / -np.log(10.0)).astype(F32)
    out[~np.isnan(p) & ~ok] = cap
    return out


def _from_absorbance_values(a, expand):
    """A above 6 (8) gives 1e-4 (1e-6) %."""
    a = np.asarray(a, dtype=F32)
    cap, floor = (8.0, 1e-6) if expand else (6.0, 1e-4)
    out = np.full(a.shape, np.nan, dtype=F32)
    nn = ~np.isnan(a)
    mid = nn & (a <= cap)
    with np.errstate(over="ignore"):
        out[mid] = np.exp(-np.log(10.0) * a[mid].astype(np.float64)).astype(F32) * F32(100.0)
    out[nn & (a > cap)] = floor
    return out


def _expand(s):
    g = 0.0 if s.gain is None or np.isnan(s.gain) else float(F32(s.gain))
    t = float(np.trunc(g))
    big = max(abs(g), abs(t))
    return big > FLT_MIN and abs(g - t) / big >= 9.536743e-07


def _to_percent(s, truncate=True):
    """
    To percent (unit %T); False when the unit does not convert (single
    beam, volts, ...).  truncate=False: absorbance without OMNIC's limits.
    """
    u = s.unit
    if u == _PCT_T:
        return True
    if u in (_T, _R):
        s.y = (s.y * F32(100.0)).astype(F32)
    elif u in (_ABS, _LOG_1_R) and truncate:
        s.y = _from_absorbance_values(s.y, _expand(s))
    elif u in (_ABS, _LOG_1_R):
        s.y = (np.power(10.0, -s.y.astype(np.float64)) * 100.0).astype(F32)
    elif u in (_PAS, _KM):
        raise NotImplementedError("photoacoustic and Kubelka-Munk input are not ported")
    elif u != _PCT_R:
        return False
    s.unit = _PCT_T
    return True


def _to_absorbance(s):
    if s.unit == _ABS:
        return True
    if not _to_percent(s):
        return False
    s.y = _to_absorbance_values(s.y, _expand(s))
    s.unit = _ABS
    s.bits.add(3)
    return True


def _restore_unit(s, unit):
    # %R and log(1/R) are taken to convert like %T (not confirmed).
    if s.unit == unit or unit == _ARBITRARY:
        return True
    if unit == _ABS:
        return _to_absorbance(s)
    if unit in (_PCT_T, _T, _PCT_R, _R):
        ok = _to_percent(s)
        if unit in (_T, _R):
            s.y = (s.y / F32(100.0)).astype(F32)
        s.unit = unit
        return ok
    if unit == _LOG_1_R:
        ok = _to_percent(s)
        s.y = _to_absorbance_values(s.y, _expand(s))
        s.unit = _LOG_1_R
        return ok
    raise NotImplementedError(f"unit {unit!r} is not ported")


# ---------------------------------------------------------------- mask

def _straight_line(s, a, b):
    """Replace [a, b] by the straight line between its end values (NaN ends skipped inward)."""
    r = _range_indices(s, a, b)
    if r is None:
        return False

    i, j, xa, xb, count = r
    while np.isnan(s.y[i]) and count != 1:
        i += 1
        xa = F32(xa + s.h)
        count -= 1
    while np.isnan(s.y[j]) and count != 1:
        j -= 1
        xb = F32(xb - s.h)
        count -= 1
    if count <= 1:
        return False

    y0, y1 = s.y[i], s.y[j]
    step = F32((xb - xa) / F32(count - 1))
    xs = (np.arange(count, dtype=F32) * step + xa).astype(F32)
    frac = ((xs - xa) / F32(xb - xa)).astype(F32)
    s.y[i:i + count] = (y0 + frac * (y1 - y0)).astype(F32)
    s.bits.add(13)
    return True


def _mean9(segment, width):
    # The mean of the points that are not NaN.
    valid = segment[~np.isnan(segment)]
    return F32(valid.astype(np.float64).mean()) if valid.size else F32(np.nan)


def _flatten(s, a, b, half=4):
    """
    Flatten [a, b] (kept 4 points inside the ends): the end points become
    9-point means, joined by a straight line.
    """
    a, b = (F32(a), F32(b)) if a <= b else (F32(b), F32(a))
    h = s.h
    width = 2 * half + 1

    b = min(b, F32(s.last - F32(half) * h))
    a = max(a, F32(F32(half) * h + s.first))
    if not (b > a):
        return True

    r = _range_indices(s, F32(a - F32(half) * h), F32(F32(half) * h + b))
    if r is None:
        return False

    i, j, xlo, xhi, _ = r
    s.y[i + half] = _mean9(s.y[i:i + width], width)
    s.y[j - half] = _mean9(s.y[j - width + 1:j + 1], width)
    return _straight_line(s, F32(F32(half) * h + xlo), F32(xhi - F32(half) * h))


def _remove_baseline(s, bands):
    """
    Subtract the baseline: the flattened reference outside the bands, joined
    linearly across each band.  Outside the bands the result is 0, so the
    subtraction removes only the gas.
    """
    x = s.x().astype(np.float64)
    inside = np.zeros(x.size, dtype=bool)
    for a, b in bands:
        inside |= (x >= a) & (x <= b)
    known = ~inside & ~np.isnan(s.y)
    if not known.any():
        return
    baseline = np.interp(x, x[known], s.y[known].astype(np.float64))
    s.y = (s.y - baseline).astype(F32)


def mask_reference(reference, h2o=True, co2=False):
    """
    The reference flattened outside the gas bands, its baseline removed (0
    outside the bands, the line across each band subtracted): H2O keeps 1250-2090 and
    3300-4000 cm-1 (needs 1260 ... 3990 covered), CO2 600-800 and
    2200-2450 cm-1 (needs 610 ... 2440).  Returns (h2o, co2), None where not
    asked; (None, None) when either asked mask fails.
    """
    lo, hi = sorted((float(reference.first), float(reference.last)))

    def run(high_need, high_cut, mid_lo, mid_hi, low_need, low_cut):
        s = reference.copy()
        if hi < high_need:
            return None
        if hi > high_cut and not _flatten(s, high_cut, hi):
            return None
        if hi <= mid_lo or mid_hi <= lo or not _flatten(s, max(mid_lo, lo), min(mid_hi, hi)):
            return None
        if lo > low_need:
            return None
        if lo < low_cut and not _flatten(s, lo, low_cut):
            return None
        _remove_baseline(s, ((low_cut, mid_lo), (mid_hi, high_cut)))
        return s

    h2o_mask = co2_mask = None
    if h2o:
        h2o_mask = run(3990.0, 4000.0, 2090.0, 3300.0, 1260.0, 1250.0)
        if h2o_mask is None:
            return None, None
    if co2:
        co2_mask = run(2440.0, 2450.0, 800.0, 2200.0, 610.0, 600.0)
        if co2_mask is None:
            return None, None
    return h2o_mask, co2_mask


# ---------------------------------------------------------------- reference

def _snap_axis(s):
    """
    Snap the axis ends to multiples of c = laser / 128 / 2^k, the k for
    which c is within 1 % of the spacing (OMNIC loops forever if none is:
    this raises).  False when the point count does not fit.
    """
    h = float(s.h)
    if abs(h) <= FLT_MIN:
        return True

    c = F32(s.laser / F32(128.0))
    for _ in range(200):
        if not (h / 100.0 < abs(h - float(c))):
            break
        c = F32(c / F32(2.0))
    else:
        raise RuntimeError("no laser / 2^k near the reference's spacing (OMNIC would hang)")

    q0, q1 = F32(s.first / c), F32(s.last / c)
    i0 = int(np.trunc(float(q0) + 0.10000000149011612))
    i1 = int(np.trunc(float(q1) + 0.10000000149011612))
    if i1 - i0 + 1 != s.n:
        return False
    if abs(float(F32(q0 - F32(i0)))) > 0.05:
        s.first = F32(F32(i0) * c)
    if abs(float(F32(q1 - F32(i1)))) > 0.05:
        s.last = F32(F32(i1) * c)
    return True


def _laser_correct(s, sample_laser):
    """
    Resample the reference to the sample's laser (skipped when they agree
    to about 1e-6): in percent (without the absorbance limits, as with
    OMNIC's default TruncateAbs 0), by OMNIC's Catmull-Rom on the laser ratio,
    NaN ends repaired from the first valid point (up to 10), then back to
    the original unit.  Details beyond the structure are not confirmed.
    """
    if abs(float(s.laser) - float(sample_laser)) <= 9.536743e-07 * max(abs(float(s.laser)), abs(float(sample_laser))):
        return

    unit = s.unit
    _to_percent(s, truncate=False)
    ratio = F32(F32(sample_laser) / s.laser)
    p = s.y.astype(np.float64)
    n = s.n
    f0 = int(np.trunc(float(s.first) / float(s.h)))
    out = np.empty(n, dtype=F32)

    for i in range(n):
        value = np.nan
        e = float(i + f0) * float(ratio)
        si = int(np.trunc(e))
        src = 0 if si < f0 else si - f0
        if src != 0 and src <= n - 3:
            t = e - si
            if abs(float(F32(t))) >= FLT_MIN:
                p0, p1, p2, p3 = p[src - 1], p[src], p[src + 1], p[src + 2]
                if np.all(np.isfinite([p0, p1, p2])):
                    t2, t3 = t * t, t * t * t
                    value = (((3 * t3 - 5 * t2) + 2) * p1 + ((t3 - t2) * p3 - ((3 * t3 - 4 * t2) - t) * p2)
                             - ((t3 - 2 * t2) + t) * p0) / 2.0
            else:
                value = p[src]          # on the grid
        out[i] = value

    if np.isnan(out[0]):
        out[0] = s.y[0]
    k = 1
    while np.isnan(out[k]):
        k += 1
        if k > 10:
            break
    for m in range(1, k):
        out[m] = out[k]
    k = 1
    while np.isnan(out[n - k]):
        k += 1
        if k > 10:
            break
    for m in range(1, k):
        out[n - m] = out[n - k]

    s.y = out
    s.laser = F32(sample_laser)
    _restore_unit(s, unit)


def _interpolate(s, h):
    """Linear interpolation onto first + i h (in place of OMNIC's resampling, not ported)."""
    n = int(np.floor((float(s.last) - float(s.first)) / float(h) + 1e-6)) + 1
    xs = (np.arange(n, dtype=F32) * F32(h) + s.first).astype(F32)
    out = s.copy()
    out.y = np.interp(xs.astype(np.float64), s.x().astype(np.float64), s.y.astype(np.float64)).astype(F32)
    out.first, out.last = xs[0], xs[-1]
    return out


def prepare_reference(sample, reference, retransform=None):
    """
    The reference as OMNIC prepares it: with an interferogram and
    retransform given, retransform(reference, sample) -> Spectrum (OMNIC
    re-transforms with the sample's resolution, zero fill, apodization and
    phase, to absorbance over 380-4020 cm-1).  Otherwise a copy in
    absorbance, interpolated onto the sample's spacing if it differs.
    """
    if reference.interferogram is not None and retransform is not None:
        out = retransform(reference, sample)
        if out is not None:
            out.unit = _ABS
        return out

    out = reference.copy()
    if out.unit != _ABS and not _to_absorbance(out):
        return None

    hs, hr = float(sample.h), float(out.h)
    if abs(hs - hr) > 9.536743e-07 * max(abs(hs), abs(hr)):
        out = _interpolate(out, sample.h)
    return out


# ---------------------------------------------------------------- fit

def _overlap_subtract(sample, reference):
    """sample - reference paired by index over the overlap; spacings must agree to 1 %."""
    hs, hr = float(sample.h), float(reference.h)
    big = max(abs(hs), abs(hr))
    if big > FLT_MIN and abs(hs - hr) / big > 0.01:
        return None

    rs = _range_indices(sample, sample.first, sample.last)
    rr = _range_indices(reference, rs[2], rs[3])
    if rr is None:
        return None
    start, end = max(float(rs[2]), float(rr[2])), min(float(rs[3]), float(rr[3]))
    a = _range_indices(sample, start, end)
    b = _range_indices(reference, start, end)
    m, x0, x1 = a[4], a[2], a[3]
    if b[4] < m:
        m, x0, x1 = b[4], b[2], b[3]

    ys = sample.y[a[0]:a[0] + m]
    yr = reference.y[b[0]:b[0] + m]
    out = sample.copy()
    out.y = np.where(np.isnan(ys) | np.isnan(yr), np.nan, ys - F32(1.0) * yr).astype(F32)
    out.first, out.last = F32(x0), F32(x1)
    out.bits.add(7)
    return out


def fit_and_subtract(sample, reference, a, b):
    """
    Fit and subtract a prepared, masked reference over [a, b] cm-1:
    k = sum(dS dR) / sum(dR^2) with centred differences in absorbance
    (float32, NaN skipped), then sample - k reference over the overlap,
    back in the sample's unit.  Returns (result, k); (None, None) when the
    sample does not convert to absorbance or the fit fails.  A range that
    misses the sample returns its absorbance copy unchanged, k None (as
    OMNIC).
    """
    unit = sample.unit
    s = sample.copy()
    if not _to_absorbance(s):
        return None, None

    lo, hi = (a, b) if a <= b else (b, a)
    if hi < s.first or s.last < lo:
        return s, None

    # OMNIC clamps one end only: the low end to first if below it, else the high end to last.
    if s.first <= lo:
        if s.last < hi:
            if a <= b:
                b = float(s.last)
            else:
                a = float(s.last)
    elif a <= b:
        a = float(s.first)
    else:
        b = float(s.first)

    r = reference.copy()
    _snap_axis(r)
    _laser_correct(r, s.laser)
    ss, rs = _subrange(s, a, b), _subrange(r, a, b)
    if ss.n != rs.n:
        return None, None

    S, R = ss.y, rs.y
    num = den = F32(0.0)
    for i in range(1, ss.n - 1):
        if np.isnan(R[i - 1]) or np.isnan(S[i - 1]) or np.isnan(R[i + 1]) or np.isnan(S[i + 1]):
            continue
        dr = F32(R[i + 1] - R[i - 1])
        num = F32(F32(S[i + 1] - S[i - 1]) * dr + num)
        den = F32(dr * dr + den)
    if den == 0.0:
        return None, None

    k = F32(num / den)
    r.y = (r.y * k).astype(F32)
    r.bits.add(12)
    out = _overlap_subtract(s, r)
    if out is None or not _restore_unit(out, unit):
        return None, k
    return out, k


def _single(sample, reference, prepare, retransform, h2o):
    prepared = prepare_reference(sample, reference, retransform) if prepare else reference.copy()
    if prepared is None:
        return None, None
    masks = mask_reference(prepared, h2o, not h2o)
    mask = masks[0] if h2o else masks[1]
    if mask is None:
        return None, None
    out, k = fit_and_subtract(sample, mask, *(H2O_FIT if h2o else CO2_FIT))
    if out is not None:
        out.bits.add(H2O_BIT if h2o else CO2_BIT)
    return out, k


def h2o_correction(sample, reference, prepare=True, retransform=None):
    """
    OMNIC's H2O correction.  prepare=False takes the reference as given (it
    must then be absorbance on the sample's grid).  Returns (Spectrum, k)
    or (None, None) when OMNIC makes no result.
    """
    return _single(sample, reference, prepare, retransform, True)


def co2_correction(sample, reference, prepare=True, retransform=None):
    """OMNIC's CO2 correction; as h2o_correction()."""
    return _single(sample, reference, prepare, retransform, False)


def h2o_co2_correction(sample, reference, prepare=True, retransform=None):
    """
    OMNIC's H2O and CO2 correction with one reference: H2O, then CO2 on
    that result.  If the CO2 step fails the H2O result is kept, still with
    both bits.  Returns (Spectrum, (k_h2o, k_co2)) or (None, None).
    """
    prepared = prepare_reference(sample, reference, retransform) if prepare else reference.copy()
    if prepared is None:
        return None, None
    h2o_mask, co2_mask = mask_reference(prepared, True, True)
    if h2o_mask is None or co2_mask is None:
        return None, None

    out, k1 = fit_and_subtract(sample, h2o_mask, *H2O_FIT)
    k2 = None
    if out is not None:
        second, k = fit_and_subtract(out, co2_mask, *CO2_FIT)
        if second is not None:
            out, k2 = second, k
        out.bits.update((H2O_BIT, CO2_BIT))
    return out, (k1, k2)


def sequential_correction(sample, h2o_reference=None, co2_reference=None, retransform=None):
    """
    OMNIC's correction with separate references: the sample in absorbance,
    then H2O and CO2, each skipped when its reference is None or fails.
    The result stays in absorbance; None if the sample does not convert.
    """
    s = sample.copy()
    if not _to_absorbance(s):
        return None
    for reference, h2o in ((h2o_reference, True), (co2_reference, False)):
        if reference is not None:
            out, _ = _single(s, reference, True, retransform, h2o)
            if out is not None:
                s = out
    return s
