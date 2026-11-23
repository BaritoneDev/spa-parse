"""
Experimental: OMNIC's atmospheric suppression
(docs/processing/post-processing.md).

A principal component regression (TQ Analyst, not PLS) on the method's
stored loadings, per method region:

1. absorbance (from %T or T);
2. first difference D[i] = A[i] - A[i - 1] over the method's range;
3. the region vector, each region from high to low wavenumber;
4. weights (T + 1)^2;
5. weighted PCR on the loadings (blockwise Gram-Schmidt), residual x - Q t;
6. per region, the correction is kept only if sum sqrt(w) |residual| <=
   sum sqrt(w) |x|;
7. back to absorbance: a cumulative sum from each region's first value,
   tilted to end on its last value.

The method is a Thermo .qnt file from the user's OMNIC installation; none
ships with spa_parse.  Its name encodes the settings it fits (e.g.
GL_4P0Z2NSMZ: 4 cm-1, zero fill 2, Norton-Beer strong, Mertz).  OMNIC
builds a missing one from its atmospheric interferogram library; that is
not reimplemented.  Single-beam input is not handled.
"""

import struct

import numpy as np

from ..enums import UNIT_TYPES


def _sections(d):
    n = struct.unpack_from("<H", d, 294)[0]
    out = []
    for i in range(n):
        o = 304 + 16 * i
        offset, length = struct.unpack_from("<II", d, o + 2)
        out.append((d[o], offset, length))
    return out


def _matrix(d, offset):
    """A TQ matrix: u16 rows, u16 columns, u32 count, float32 row-major."""
    rows, columns, _ = struct.unpack_from("<HHI", d, offset)
    return np.frombuffer(d, "<f4", rows * columns, offset + 8).reshape(rows, columns)


def load_method(path):
    """
    The parts of an atmospheric suppression method (.qnt) that the
    correction uses: regions, spacing, loadings, cumulative variance and
    two options.  Raises ValueError for a method that is not PCR.
    """
    with open(path, "rb") as f:
        d = f.read()

    sections = {}
    for kind, offset, length in _sections(d):
        sections.setdefault(kind, (offset, length))

    offset = sections[0x98][0]
    method_type = struct.unpack_from("<H", d, offset)[0]
    spacing = struct.unpack_from("<f", d, offset + 8)[0]
    points = struct.unpack_from("<H", d, offset + 12)[0]
    if method_type != 0x1F:
        raise ValueError(f"{path}: method type {method_type}, not PCR (31)")

    offset = sections[0x0F][0]
    regions = []
    for k in range(struct.unpack_from("<H", d, offset)[0]):
        f = struct.unpack_from("<13f", d, offset + 8 + 52 * k)
        regions.append(dict(start=f[4], end=f[6]))

    offset = sections[0x9F][0]
    loadings = _matrix(d, sections[0x16][0]).astype(np.float32)
    if loadings.shape[0] != points:
        raise ValueError(f"{path}: {loadings.shape[0]} loading rows for {points} points")

    return dict(
        regions=regions,
        spacing=np.float32(spacing),
        loadings=loadings,
        cumulative_variance=_matrix(d, sections[0x87][0]).ravel().astype(np.float32),
        region_check=struct.unpack_from("<h", d, offset + 0xE4)[0] == 12,
        weighted=bool(struct.unpack_from("<h", d, offset + 0x986)[0]),
    )


def _region_k(method, region):
    dx = float(method["spacing"])
    return int(round(region["start"] / dx)), int(round(region["end"] / dx))


def _gram_schmidt(q, cumulative):
    """
    Modified Gram-Schmidt of q's columns in float32, in blocks: column j is
    made orthogonal to columns lo ... j - 1 only, and lo restarts at j + 1
    when the next increment of the cumulative variance is more than twice
    the current one.
    """
    lo = 0
    for j in range(q.shape[1]):
        for i in range(lo, j):
            dot = np.float32(np.dot(q[:, j].astype(np.float64), q[:, i]))
            if dot != 0:
                q[:, j] -= dot * q[:, i]
        norm = np.float32(np.dot(q[:, j].astype(np.float64), q[:, j]))
        q[:, j] /= np.float32(np.sqrt(norm)) if norm != 0 else np.float32(1.0)
        if j + 2 < len(cumulative) and (cumulative[j + 1] - cumulative[j]) * 2.0 < cumulative[j + 2] - cumulative[j + 1]:
            lo = j + 1
    return q


def atmospheric_suppression(values, wavenumbers, unit, method, return_info=False):
    """
    OMNIC's atmospheric suppression of a spectrum.

    values, wavenumbers
                 the spectrum, either axis order, on the method's grid
    unit         UNIT_TYPES.TRANSMITTANCE_PERCENT, TRANSMITTANCE or
                 ABSORBANCE
    method       a path to the .qnt or load_method()'s result

    Returns the corrected spectrum in the input's unit and order; with
    return_info also a dict: corrected (any region kept), regions_used (per
    method region), scores.
    """
    m = load_method(method) if isinstance(method, (str, bytes)) or hasattr(method, "__fspath__") else method
    y = np.asarray(values, np.float64)
    x = np.asarray(wavenumbers, np.float64)
    order = np.argsort(x)
    xs, ys = x[order], y[order]

    if unit == UNIT_TYPES.TRANSMITTANCE_PERCENT:
        a = -np.log10(np.clip(ys / 100.0, 1e-300, None))
    elif unit == UNIT_TYPES.TRANSMITTANCE:
        a = -np.log10(np.clip(ys, 1e-300, None))
    elif unit == UNIT_TYPES.ABSORBANCE:
        a = ys.copy()
    else:
        raise ValueError(f"atmospheric suppression of {unit!r} is not supported")

    a = a.astype(np.float32)
    k = np.round(xs / float(m["spacing"])).astype(int)
    position = {kk: i for i, kk in enumerate(k)}
    regions = m["regions"]
    kmin = min(_region_k(m, r)[0] for r in regions)
    kmax = max(_region_k(m, r)[1] for r in regions)

    # The spectrum cut to the method's range, then its first difference.
    inside = np.where((k >= kmin) & (k <= kmax))[0]
    cut = a[inside]
    d = np.empty_like(cut)
    d[1:] = cut[1:] - cut[:-1]
    d[0] = 0.0
    difference = np.full(len(a), np.nan, np.float32)
    difference[inside] = d

    # The region vector, each region from high to low k; missing points are 0 with weight 0.
    t = (10.0 ** (-a.astype(np.float64))).astype(np.float32)
    xv, wv, have = [], [], []
    for r in regions:
        k0, k1 = _region_k(m, r)
        for kk in range(k1, k0 - 1, -1):
            if kk in position:
                xv.append(difference[position[kk]])
                wv.append((t[position[kk]] + 1.0) ** 2)
                have.append(True)
            else:
                xv.append(0.0)
                wv.append(0.0)
                have.append(False)
    xv = np.array(xv, np.float32)
    wv = np.array(wv, np.float32)
    have = np.array(have)

    v = m["loadings"].astype(np.float32).copy()
    if m["weighted"]:
        g = np.where(have, np.sqrt(np.abs(wv)), 0.0).astype(np.float32)
        q = _gram_schmidt(v * g[:, None], m["cumulative_variance"])
        scores = ((xv * g).astype(np.float64) @ q).astype(np.float32)
        unweighted = q / np.where(g != 0, g, 1.0).astype(np.float32)[:, None]
        reconstruction = (unweighted.astype(np.float64) @ scores).astype(np.float32)
    else:
        scores = (xv.astype(np.float64) @ v).astype(np.float32)
        reconstruction = (v.astype(np.float64) @ scores).astype(np.float32)
    residual = (xv - reconstruction).astype(np.float32)

    used = []
    p = 0
    for r in regions:
        k0, k1 = _region_k(m, r)
        part = slice(p, p + k1 - k0 + 1)
        p += k1 - k0 + 1
        if m["region_check"]:
            g = np.where(have[part], np.where(wv[part] >= -99, np.sqrt(np.abs(wv[part])), 1.0), 0.0)
            keep = float(np.sum(g * np.abs(residual[part]))) <= float(np.sum(g * np.abs(xv[part])))
            if not keep:
                residual[part] = xv[part]
            used.append(keep)
        else:
            used.append(True)

    # Back to absorbance per region: integrate from the first value, tilt to end on the last.
    out = a.copy()
    p = 0
    for r in regions:
        k0, k1 = _region_k(m, r)
        n = k1 - k0 + 1
        segment = residual[p:p + n][::-1]
        p += n
        ks = np.arange(k0, k1 + 1)
        available = np.array([kk in position for kk in ks])
        if not available.any():
            continue
        segment = segment[available]
        idx = np.array([position[kk] for kk in ks[available]])
        integrated = np.empty(len(segment), np.float32)
        acc = np.float32(a[idx[0]])
        integrated[0] = acc
        for i in range(1, len(segment)):
            acc = np.float32(acc + segment[i])
            integrated[i] = acc
        if len(segment) > 1:
            slope = np.float32((a[idx[-1]] - integrated[-1]) / np.float32(len(segment) - 1))
            integrated = integrated + np.arange(len(segment), dtype=np.float32) * slope
        out[idx] = integrated

    out = out.astype(np.float64)
    if unit == UNIT_TYPES.TRANSMITTANCE_PERCENT:
        out = 100.0 * 10.0 ** (-out)
    elif unit == UNIT_TYPES.TRANSMITTANCE:
        out = 10.0 ** (-out)

    result = np.empty_like(out)
    result[order] = out
    if return_info:
        return result, dict(corrected=any(used), regions_used=used, scores=scores)
    return result
