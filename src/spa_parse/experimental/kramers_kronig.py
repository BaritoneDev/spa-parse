"""
Experimental: Kramers-Kronig transform of a specular reflectance spectrum,
by direct integration as in OMNIC's default path
(docs/processing/post-processing.md).

Takes either axis order and returns the caller's order.  The axis is rebuilt
from its end values, so the spacing must be even.  Computed in double
precision.  Checked on synthetic data only: no OMNIC Kramers-Kronig output is
available.
"""

import numpy as np


class KramersKronigError(ValueError):
    """Bad input: code 2 NaN, 3 zero %R, 4 negative %R (OMNIC's codes)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _ascending(values, wavenumbers):
    """(values ascending, first x, last x, reversed?)."""
    y = np.asarray(values, dtype=np.float64)
    x = np.asarray(wavenumbers, dtype=np.float64)

    if x.ndim == 0 or x.size != y.size:
        raise ValueError("wavenumbers must be an array with one value per point")

    reverse = bool(x[0] > x[-1])
    if reverse:
        y, x = y[::-1].copy(), x[::-1]

    return y, x[0], x[-1], reverse


def _validate(percent_r):
    if np.any(np.isnan(percent_r)):
        raise KramersKronigError(2, "NaN in input")
    if np.any(percent_r == 0):
        raise KramersKronigError(3, "zero %R in input")
    if np.any(percent_r < 0):
        raise KramersKronigError(4, "negative %R in input")


def kramers_kronig(percent_r, wavenumbers, outputs=("n", "k", "a")):
    """
    Kramers-Kronig transform by direct integration.

    percent_r    specular reflectance in %R
    wavenumbers  cm-1, one per point, evenly spaced, either order (only the
                 ends are used)
    outputs      any of "n" (refractive index), "k" (absorption index), "a"
                 (4 pi nu k / 23030: the absorbance of a 1 um layer) and
                 "theta" (the phase, radians)

    Returns a dict of arrays in the input's order.  Raises
    KramersKronigError on NaN, zero or negative %R.
    """
    y, x0, x1, reverse = _ascending(percent_r, wavenumbers)
    n = y.size

    if n < 3:
        raise ValueError("need at least 3 points")

    _validate(y)

    nu = np.linspace(x0, x1, n)
    h = (x1 - x0) / (n - 1)
    phi = 0.5 * np.log(y / 100.0)
    nu0, nul = nu[0], nu[-1]
    p0, pl = phi[0], phi[-1]

    theta = np.zeros(n)

    for j in range(1, n - 1):
        v, pj = nu[j], phi[j]
        # Each side has its own trapezoid half weights: i = 0 and j - 1, i = j + 1 and n - 1.
        idx = np.arange(0, j)
        t = (phi[idx] - pj) * v / (nu[idx] * nu[idx] - v * v)
        t[0] /= 2.0
        if j - 1 != 0:
            t[-1] /= 2.0
        s = t.sum()

        idx = np.arange(j + 1, n)
        t = (phi[idx] - pj) * v / (nu[idx] * nu[idx] - v * v)
        t[0] /= 2.0
        if j + 1 != n - 1:
            t[-1] /= 2.0
        s += t.sum()

        # The singular neighbours by the local slope; the end terms extrapolate phi as a constant beyond each end.
        local = 0.5 * (phi[j - 1] - pj) / (nu[j - 1] + v) + 0.5 * (phi[j + 1] - pj) / (nu[j + 1] + v)
        high = (pl - pj) * np.log(-(v - nul) / (v + nul))
        low = (p0 - pj) * np.log(-(nu0 - v) / (nu0 + v))
        theta[j] = (-2.0 * h * s + h * local + (phi[j - 1] - phi[j + 1]) + high - low) / np.pi

    theta[0], theta[-1] = theta[1], theta[-2]

    r = np.sqrt(y / 100.0)
    d = r * r + 1.0 - 2.0 * r * np.cos(theta)
    k = 2.0 * r * np.sin(theta) / d
    results = {
        "n": (1.0 - r * r) / d,
        "k": k,
        "a": 4.0 * np.pi * nu * k / 23030.0,
        "theta": theta,
    }

    out = {key: results[key] for key in outputs}
    return {key: value[::-1].copy() for key, value in out.items()} if reverse else out
