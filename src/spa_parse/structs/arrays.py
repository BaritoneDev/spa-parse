import sys
from array import array

from .._optional import import_optional_dependency
from ..binary import BinaryStruct, SizeMismatchError
from ..enums import SECTION_TYPES, UNIT_TYPES
from ..units import (
    WAVELENGTH_UNITS,
    convert_axis,
    convert_spectrum,
    normalize_unit,
    raman_to_absolute,
)


class DataArray(BinaryStruct):
    """
    A section of little-endian float32 values, with an x axis taken from
    its metadata section.

    values    array('f') copy; byte-swapped on big-endian machines
    view      zero-copy memoryview of float32 (little-endian machines only),
              valid until the file is closed; closing releases it
    x         array('d') x axis, one value per sample
    x_unit    unit of x
    to_numpy  (x, y) as numpy arrays (numpy is optional)

    The x axis needs the file's other sections, so it is only available on
    payloads obtained through Section.payload / SPAFile.payloads_of.
    """

    def _size(self):
        return self.count * 4

    SIZE = _size

    _spa = None
    _section_type = None

    def _bind(self, spa, section_type):
        self._spa = spa
        self._section_type = section_type

    @property
    def count(self):
        return self.available_size // 4

    def _expected_count(self):
        """The number of values the metadata section states, or None."""
        return None

    def check_count(self):
        """
        The section must hold exactly the number of values its metadata
        states (SpectrumMeta.spectrum_points, InterferogramMeta.ifg_points).
        Raises SizeMismatchError; does nothing for an unbound array or one
        without metadata.
        """
        if self._spa is None:
            return

        expected = self._expected_count()

        if expected is not None and expected != self.count:
            raise SizeMismatchError(
                f"{type(self).__name__}: metadata states {expected} points, "
                f"the section holds {self.count}"
            )

    def _bytes(self):
        self.check_count()
        return self._file.read(self._offset, self.count * 4)

    @property
    def values(self):
        values = array("f")
        values.frombytes(self._bytes())

        if sys.byteorder == "big":
            values.byteswap()

        return values

    @property
    def view(self):
        if sys.byteorder != "little":
            raise RuntimeError("zero-copy view needs a little-endian machine; use .values")

        self.check_count()

        return self._file.view(self._offset, self.count * 4, "f")

    def _meta(self, section_type):
        if self._spa is None:
            raise RuntimeError(
                "x axis unavailable: get the payload through Section.payload"
            )

        payloads = self._spa.payloads_of(section_type)

        if not payloads:
            raise ValueError(f"no {section_type.name} section for the x axis")

        return payloads[0]

    @property
    def x(self):
        raise NotImplementedError

    @property
    def x_unit(self):
        raise NotImplementedError

    def to_numpy(self):
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        y = np.frombuffer(self._bytes(), dtype="<f4").astype("=f4")
        return np.asarray(self.x, dtype=float), y

    def __repr__(self):
        return f"{type(self).__name__}(count={self.count})"


class _RetardationAxis:
    """
    Sample index <-> retardation (optical path difference, cm) of an
    interferogram:

        retardation = (index - peak) * opd_step = points * opd_step

    points        sample index relative to the peak (0 at the peak)
    retardation   the same samples in cm
    to_retardation(points) / to_points(retardation)
                  convert one value or a sequence; to_points gives floats
    """

    def _peak_and_step(self):
        raise NotImplementedError

    @property
    def opd_step(self):
        return self._peak_and_step()[1]

    @property
    def points(self):
        self.check_count()
        peak, _ = self._peak_and_step()
        return array("l", range(-peak, self.count - peak))

    @property
    def retardation(self):
        self.check_count()
        peak, step = self._peak_and_step()
        return array("d", ((i - peak) * step for i in range(self.count)))

    def to_retardation(self, points):
        step = self.opd_step

        if isinstance(points, (int, float)):
            return points * step

        return array("d", (p * step for p in points))

    def to_points(self, retardation):
        step = self.opd_step

        if isinstance(retardation, (int, float)):
            return retardation / step

        return array("d", (r / step for r in retardation))


# Spectrum x units that convert to the spectral units of spa_parse.units.
_SPECTRAL_UNITS = {
    UNIT_TYPES.WAVENUMBERS_CM1: "cm-1",
    UNIT_TYPES.RAMAN_SHIFT_CM1: "cm-1",
    UNIT_TYPES.WAVELENGTH_NM: "nm",
    UNIT_TYPES.WAVELENGTH_UM: "um",
}


class Spectrum(_RetardationAxis, DataArray):
    """
    SECTION_TYPES.SPECTRUM: the primary data, described by
    METADATA_SPECTRUM.

    The x axis is linear from SpectrumMeta.wavenumber_max (+16, OMNIC
    "Last X", sample 0) to wavenumber_min (+20, "First X", last sample), in
    SpectrumMeta.xunit: descending wavenumbers for IR spectra, data-point
    indices for a standalone interferogram (data_type INTERFEROGRAM).  Series
    files store the spectrum of their background the other way round.

    Other x axes (see spa_parse.units for the units and the Jacobian):

        axis(unit)                       x in cm-1, eV, meV, THz, nm or um
        convert(unit, jacobian=False)    (x, y); jacobian=True rescales y
                                         as a spectral density (emission,
                                         PL), not for absorbance or %T

    A Raman shift converts to energies and frequencies as a shift.  With
    absolute=True, or for a wavelength, it is first made absolute with the
    laser line (SpectrumMeta.raman_frequency): laser - shift; a file
    without a laser line raises ValueError there.  For a standalone
    interferogram, points / retardation give the axis relative to the peak
    at SpectrumMeta.points_before_zpd (+32).
    """

    def _expected_count(self):
        metas = self._spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)
        return metas[0].spectrum_points if metas else None

    @property
    def x(self):
        self.check_count()
        meta = self._meta(SECTION_TYPES.METADATA_SPECTRUM)
        n = self.count
        first, last = meta.wavenumber_max, meta.wavenumber_min

        # The backgrounds of series files, under the same metadata.
        if self._spa.ascending_x and meta.xunit != UNIT_TYPES.DATAPOINTS_INTERFEROGRAM:
            first, last = last, first

        if n < 2:
            return array("d", [first] * n)

        step = (last - first) / (n - 1)
        return array("d", (first + i * step for i in range(n)))

    @property
    def x_unit(self):
        return self._meta(SECTION_TYPES.METADATA_SPECTRUM).xunit

    def _spectral_axis(self, target, absolute):
        # (x values, their spa_parse.units unit) for a conversion to target.
        x_unit = self.x_unit
        unit = _SPECTRAL_UNITS.get(x_unit)

        if unit is None:
            raise ValueError(f"an x axis in {x_unit!r} has no spectral units")

        if x_unit != UNIT_TYPES.RAMAN_SHIFT_CM1:
            return self.x, unit

        if not absolute and normalize_unit(target) not in WAVELENGTH_UNITS:
            return self.x, unit

        laser = self._meta(SECTION_TYPES.METADATA_SPECTRUM).raman_frequency

        if not laser > 0:
            raise ValueError("a Raman shift has no absolute axis without the laser line")

        return array("d", (raman_to_absolute(v, laser) for v in self.x)), unit

    def axis(self, unit, absolute=False):
        return convert_axis(*self._spectral_axis(unit, absolute), unit)

    def convert(self, unit, jacobian=False, absolute=False):
        x, from_unit = self._spectral_axis(unit, absolute)
        return convert_spectrum(x, self.values, from_unit, unit, jacobian)

    def _peak_and_step(self):
        meta = self._meta(SECTION_TYPES.METADATA_SPECTRUM)

        if meta.xunit != UNIT_TYPES.DATAPOINTS_INTERFEROGRAM:
            raise ValueError("points/retardation apply to an interferogram (x in data points)")

        return meta.points_before_zpd, meta.opd_step


class Interferogram(_RetardationAxis, DataArray):
    """
    SECTION_TYPES.SAMPLE_INTERFEROGRAM / BACKGROUND_INTERFEROGRAM, described
    by METADATA_SAMPLE_/BACKGROUND_INTERFEROGRAM.

    The x axis is the optical path difference in cm:

        x[i] = (i - points_ZPD_int) * SpectrumMeta.opd_step

    points_ZPD_int is the peak (centerburst) index; it equals the index of
    the largest |value| in about 96 % of the samples.  opd_step uses the
    data header's reference frequency (+80), as for the spectrum's
    wavenumber scale.  InterferogramMeta.laser_frequency differs from it on
    Nicolet iS5 benches (about 11720-11765 against 15798; possibly the
    bench's own ~850 nm reference laser) and is not used.

    x is the retardation; points / to_points / to_retardation convert
    between it and the sample index relative to the peak.
    """

    _METAS = {
        SECTION_TYPES.SAMPLE_INTERFEROGRAM: SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM,
        SECTION_TYPES.BACKGROUND_INTERFEROGRAM: SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM,
    }

    def _expected_count(self):
        metas = self._spa.payloads_of(self._METAS[self._section_type])
        return metas[0].ifg_points if metas else None

    @property
    def peak_index(self):
        return self._meta(self._METAS[self._section_type]).points_ZPD_int

    def _peak_and_step(self):
        if self.peak_index is None:
            raise ValueError("this file does not store the peak of the interferogram")

        return self.peak_index, self._meta(SECTION_TYPES.METADATA_SPECTRUM).opd_step

    @property
    def x(self):
        return self.retardation

    @property
    def x_unit(self):
        return "cm"


class ChildSpectrum(DataArray):
    """
    A spectrum or interferogram that OMNIC keeps with the main one
    (CHILD_2 ... CHILD_11, SPLIT_SECOND_HALF in SECTION_TYPES), described by
    its METADATA_ section.

    As in OMNIC, x is the index of the sample for CHILD_2 to CHILD_5 and the
    range of the main spectrum for the other two.
    """

    METAS = {
        SECTION_TYPES.CHILD_2: SECTION_TYPES.METADATA_CHILD_2,
        SECTION_TYPES.CHILD_3: SECTION_TYPES.METADATA_CHILD_3,
        SECTION_TYPES.CHILD_4: SECTION_TYPES.METADATA_CHILD_4,
        SECTION_TYPES.CHILD_5: SECTION_TYPES.METADATA_CHILD_5,
        SECTION_TYPES.SPLIT_SECOND_HALF: SECTION_TYPES.METADATA_SPLIT_SECOND_HALF,
        SECTION_TYPES.CHILD_11: SECTION_TYPES.METADATA_CHILD_11,
    }

    _SPECTRA = (SECTION_TYPES.SPLIT_SECOND_HALF, SECTION_TYPES.CHILD_11)

    def _expected_count(self):
        metas = self._spa.payloads_of(self.METAS[self._section_type])
        return metas[0].ifg_points if metas else None

    @property
    def x(self):
        self.check_count()

        if self._section_type not in self._SPECTRA:
            return array("d", range(self.count))

        meta = self._meta(SECTION_TYPES.METADATA_SPECTRUM)
        first, last = meta.wavenumber_max, meta.wavenumber_min
        step = (last - first) / max(self.count - 1, 1)

        return array("d", (first + i * step for i in range(self.count)))

    @property
    def x_unit(self):
        if self._section_type not in self._SPECTRA:
            return UNIT_TYPES.DATAPOINTS_INTERFEROGRAM

        return self._meta(SECTION_TYPES.METADATA_SPECTRUM).xunit
