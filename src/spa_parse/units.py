"""
Spectral x-axis units and conversions, with optional Jacobian.

Every conversion goes through wavenumbers (cm-1).  Supported units:

    "cm-1"  wavenumber
    "eV"    photon energy
    "meV"   photon energy
    "THz"   frequency
    "nm"    vacuum wavelength
    "um"    vacuum wavelength ("µm" is accepted too)

Jacobian: a spectral density S(x) (power per unit x, e.g. an emission or
photoluminescence single-beam spectrum) keeps its integral when the axis
changes only if it is rescaled:

    S_new(x_new) = S_old(x_old) * |dx_old / dx_new|

Between wavenumber, energy and frequency the factor is a constant; between
wavelength and the others it is proportional to wavenumber squared.  For
wavelength to energy this is f(E) = f(lambda) * hc / E**2 (Mooney and
Kambhampati, J. Phys. Chem. Lett. 2013, 4, 3316, doi:10.1021/jz401508t).
Ratio quantities (absorbance, transmittance, reflectance) must not be
rescaled.

A Raman shift is laser - wavenumber of the scattered light (Stokes
positive), as OMNIC's conversion to Raman shift computes it;
raman_to_absolute gives the absolute wavenumber.
"""

from array import array


# h, c and e are exact in the SI.  Taken from scipy.constants when scipy is
# installed (a dependency of the package), with the same values as fallback.
try:
    from scipy.constants import c as SPEED_OF_LIGHT          # m / s
    from scipy.constants import e as ELEMENTARY_CHARGE       # C
    from scipy.constants import h as PLANCK                  # J s
except ImportError:  # pragma: no cover
    PLANCK = 6.62607015e-34
    SPEED_OF_LIGHT = 299792458.0
    ELEMENTARY_CHARGE = 1.602176634e-19

# h c in eV cm: E[eV] = HC_EV_CM * wavenumber[cm-1]
HC_EV_CM = PLANCK * SPEED_OF_LIGHT / ELEMENTARY_CHARGE * 100

# c in cm / s: f[Hz] = C_CM_S * wavenumber[cm-1]
C_CM_S = SPEED_OF_LIGHT * 100

UNITS = ("cm-1", "eV", "meV", "THz", "nm", "um")

WAVELENGTH_UNITS = ("nm", "um")

_ALIASES = {"µm": "um", "μm": "um", "cm^-1": "cm-1", "1/cm": "cm-1"}


def normalize_unit(unit):
    unit = _ALIASES.get(unit, unit)

    if unit not in UNITS:
        raise ValueError(f"unknown unit {unit!r}; use one of {', '.join(UNITS)}")

    return unit


def _wavelength_scale(unit):
    # wavelength * wavenumber = scale  (1e7 nm cm-1, 1e4 um cm-1)
    return 1e7 if unit == "nm" else 1e4


def _invert(value, scale):
    return scale / value if value else float("inf")


def to_wavenumber(value, unit):
    """One value in unit -> cm-1."""
    unit = normalize_unit(unit)

    if unit == "cm-1":
        return value
    if unit == "eV":
        return value / HC_EV_CM
    if unit == "meV":
        return value * 1e-3 / HC_EV_CM
    if unit == "THz":
        return value * 1e12 / C_CM_S

    return _invert(value, _wavelength_scale(unit))


def from_wavenumber(wavenumber, unit):
    """One value in cm-1 -> unit."""
    unit = normalize_unit(unit)

    if unit == "cm-1":
        return wavenumber
    if unit == "eV":
        return wavenumber * HC_EV_CM
    if unit == "meV":
        return wavenumber * HC_EV_CM * 1e3
    if unit == "THz":
        return wavenumber * C_CM_S * 1e-12

    return _invert(wavenumber, _wavelength_scale(unit))


def _dwavenumber_dx(wavenumber, unit):
    """|d(wavenumber) / dx| for x in unit, at the given wavenumber."""
    if unit == "cm-1":
        return 1.0
    if unit == "eV":
        return 1 / HC_EV_CM
    if unit == "meV":
        return 1e-3 / HC_EV_CM
    if unit == "THz":
        return 1e12 / C_CM_S

    return wavenumber * wavenumber / _wavelength_scale(unit)


def jacobian_factor(wavenumber, from_unit, to_unit):
    """|dx_from / dx_to| at a wavenumber: the factor for a spectral density."""
    from_unit, to_unit = normalize_unit(from_unit), normalize_unit(to_unit)
    denominator = _dwavenumber_dx(wavenumber, from_unit)

    if not denominator:
        return float("inf")

    return _dwavenumber_dx(wavenumber, to_unit) / denominator


def raman_to_absolute(shift, laser):
    """
    Raman shift (cm-1) -> absolute wavenumber (cm-1) for a laser line in
    cm-1.  The same formula converts back, so it is its own inverse.
    """
    return laser - shift


def convert_axis(x, from_unit, to_unit):
    """A sequence of x values in from_unit -> array('d') in to_unit."""
    return array("d", (from_wavenumber(to_wavenumber(v, from_unit), to_unit) for v in x))


def convert_spectrum(x, y, from_unit, to_unit, jacobian=False):
    """
    (x, y) on a from_unit axis -> (array('d'), array('d')) on to_unit.

    With jacobian=True, y is treated as a spectral density and multiplied by
    |dx_from / dx_to| so that its integral is preserved.  The sample order
    is kept; wavelength axes therefore run the other way.
    """
    from_unit, to_unit = normalize_unit(from_unit), normalize_unit(to_unit)
    wavenumbers = [to_wavenumber(v, from_unit) for v in x]

    new_x = array("d", (from_wavenumber(w, to_unit) for w in wavenumbers))

    if jacobian:
        new_y = array("d", (
            v * jacobian_factor(w, from_unit, to_unit) for v, w in zip(y, wavenumbers)
        ))
    else:
        new_y = array("d", y)

    return new_x, new_y
