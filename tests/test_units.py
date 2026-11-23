import math

import pytest

from spa_parse import units


@pytest.mark.parametrize("unit, wavenumber, value", [
    ("cm-1", 1000.0, 1000.0),
    ("eV", 8065.543937, 1.0),
    ("meV", 1000.0, 123.98419843),
    ("THz", 1000.0, 29.9792458),
    ("nm", 1000.0, 10000.0),
    ("um", 1000.0, 10.0),
    ("µm", 4000.0, 2.5),
])
def test_known_values(unit, wavenumber, value):
    assert units.from_wavenumber(wavenumber, unit) == pytest.approx(value)
    assert units.to_wavenumber(value, unit) == pytest.approx(wavenumber)


def test_unknown_unit():
    with pytest.raises(ValueError):
        units.from_wavenumber(1000, "Hz")


def test_zero_wavenumber_has_infinite_wavelength():
    assert units.from_wavenumber(0, "nm") == math.inf


def gaussian(center, width, xs):
    return [math.exp(-((x - center) / width) ** 2) for x in xs]


def integral(xs, ys):
    # Trapezoid rule; abs() so descending axes integrate positively.
    return abs(sum((x1 - x0) * (y0 + y1) / 2 for x0, x1, y0, y1 in zip(xs, xs[1:], ys, ys[1:])))


@pytest.mark.parametrize("unit", ["eV", "meV", "THz", "nm", "um"])
def test_jacobian_preserves_the_integral(unit):
    # A band at 6000 cm-1 on a fine, descending wavenumber grid.
    wavenumbers = [7000 - 0.5 * i for i in range(4001)]
    density = gaussian(6000, 150, wavenumbers)

    x, y = units.convert_spectrum(wavenumbers, density, "cm-1", unit, jacobian=True)

    assert integral(x, y) == pytest.approx(integral(wavenumbers, density), rel=1e-4)


def test_without_jacobian_y_is_unchanged():
    x, y = units.convert_spectrum([1000.0, 2000.0], [0.5, 0.25], "cm-1", "nm")

    assert list(x) == [10000.0, 5000.0]
    assert list(y) == [0.5, 0.25]


def test_jacobian_wavelength_factor():
    # S_lambda = S_nu * nu^2 / 1e7 for lambda in nm.
    assert units.jacobian_factor(2000.0, "cm-1", "nm") == pytest.approx(2000.0 ** 2 / 1e7)
    assert units.jacobian_factor(2000.0, "nm", "cm-1") == pytest.approx(1e7 / 2000.0 ** 2)
    assert units.jacobian_factor(2000.0, "cm-1", "eV") == pytest.approx(1 / units.HC_EV_CM)


def test_round_trip_through_every_unit():
    xs = [400.0, 1234.5, 3999.9]

    for unit in units.UNITS:
        back = units.convert_axis(units.convert_axis(xs, "cm-1", unit), unit, "cm-1")
        assert list(back) == pytest.approx(xs)


def test_constants_match_scipy():
    constants = pytest.importorskip("scipy.constants")

    assert units.PLANCK == constants.h
    assert units.SPEED_OF_LIGHT == constants.c
    assert units.ELEMENTARY_CHARGE == constants.e
    # h c / e in eV nm, the familiar 1239.84
    assert units.HC_EV_CM * 1e7 == pytest.approx(1239.84198, rel=1e-8)


# Mooney & Kambhampati, J. Phys. Chem. Lett. 2013, 4, 3316 (doi:10.1021/jz401508t)

def test_jacobian_is_hc_over_e_squared():
    # Eq. 3: f(E) = f(lambda) * hc / E**2, with hc in eV nm and E in eV.
    hc_ev_nm = units.HC_EV_CM * 1e7

    for wavelength in (400.0, 550.0, 800.0, 2500.0):
        energy = hc_ev_nm / wavelength
        wavenumber = units.to_wavenumber(wavelength, "nm")

        assert units.jacobian_factor(wavenumber, "nm", "eV") == pytest.approx(hc_ev_nm / energy ** 2)


def test_figure_1_constant_signal_keeps_its_area():
    # Fig. 1: unity per nm from 400 to 800 nm has area 400.  Converted to eV
    # with the Jacobian the area stays 400; without it, it would be ~1.55
    # (unity over 1.55-3.1 eV).
    wavelengths = [400 + 0.01 * i for i in range(40001)]
    signal = [1.0] * len(wavelengths)

    assert integral(wavelengths, signal) == pytest.approx(400)

    energy, corrected = units.convert_spectrum(wavelengths, signal, "nm", "eV", jacobian=True)
    _, uncorrected = units.convert_spectrum(wavelengths, signal, "nm", "eV")

    assert integral(energy, corrected) == pytest.approx(400, rel=1e-6)
    assert integral(energy, uncorrected) == pytest.approx(1.55, abs=0.01)
    # The corrected signal per eV is higher at low energy (long wavelength).
    assert corrected[-1] > corrected[0]
