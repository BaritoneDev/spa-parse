"""
Blocks of series files (.srs).

The layout is described in docs/format/spg-srs.md.
"""

import sys
from array import array

from .._optional import import_optional_dependency
from ..binary import (
    BinaryStruct,
    CString,
    Enum8,
    Enum16,
    Enum32,
    Float32,
    Int64,
    SizeMismatchError,
    UInt8,
    UInt16,
    UInt32,
    UInt64,
)
from ..enums import DIMENSION_TYPES, SECTION_TYPES, SERIES_SECTION_TYPES, SERIES_TYPES, UNIT_TYPES, section_type_of
from .header import SPAHeader, SRS_SIGNATURE_FIELD
from .payloads import SECTION_PAYLOADS, build_payload
from .section import Section


class SRSHeader(SPAHeader):
    """The SPA header under the signature of series files."""

    magic = SRS_SIGNATURE_FIELD


class SRSSectionMeta(BinaryStruct):
    """
    The 22-byte key-table entry of a series file: SectionMeta with a wider
    offset and key_index.

    key_index is 1 for the series itself, 0 for its background (index_long
    then numbers a forward/reverse pair) and 2 and up for its profiles.
    """

    SIZE = 22

    type = Enum8(0x00, SECTION_TYPES)
    reserved = UInt8(0x01)
    block_offset = UInt64(0x02)
    block_length = UInt32(0x0A)
    key_index = UInt32(0x0E)
    index_long = UInt32(0x12)


class SeriesInfo(BinaryStruct):
    """
    SERIES_SECTION_TYPES.SERIES_INFO (262 bytes, padded to 264): the series as
    a whole.  A second dimension (..._2) is used for maps.
    """

    series_type = Enum16(0x000, SERIES_TYPES)
    title = CString(0x002, 64)
    # Of z: minutes in all samples (z_unit); the first and last record.
    min_range = Float32(0x042)
    max_range = Float32(0x046)
    step_size = Float32(0x04A)
    min_range_2 = Float32(0x04E)
    max_range_2 = Float32(0x052)
    step_size_2 = Float32(0x056)
    max_spectra = UInt32(0x05A)                       # = the number of records
    converted = UInt16(0x05E)
    number_converted = UInt32(0x060)
    flow_cell_temperature = Float32(0x064)            # deg C, GC-IR and TGA-IR
    transfer_line_temperature = Float32(0x068)
    gram_schmidt_offset = UInt16(0x06C)
    gram_schmidt_points = UInt16(0x06E)
    phase_points = UInt32(0x070)
    phase_transform_points = UInt32(0x074)
    dimensions = UInt16(0x078)
    z_unit = Enum16(0x07A, UNIT_TYPES)
    z_short_label = CString(0x07C, 32)
    z_long_label = CString(0x09C, 32)
    z_unit_2 = Enum16(0x0BC, UNIT_TYPES)
    z_short_label_2 = CString(0x0BE, 32)
    z_long_label_2 = CString(0x0DE, 32)
    spectra_min = Float32(0x0FE)
    spectra_max = Float32(0x102)

    SIZE = 0x106
    TRAILING = "any"


class SeriesDimension(BinaryStruct):
    """One dimension of the series data, in SeriesDescriptor.dimensions."""

    type = Enum32(0x00, DIMENSION_TYPES)
    # Integers, times scale.  For X these are the ends of the axis in either
    # order: they do not tell in which order the values are stored.
    first_raw = Int64(0x04)
    last_raw = Int64(0x0C)
    scale = Float32(0x14)
    count = UInt32(0x18)
    unit = Enum32(0x1C, UNIT_TYPES)
    short_label = CString(0x20, 150)
    long_label = CString(0xB6, 150)

    SIZE = 0x14C

    @property
    def first(self):
        return self.first_raw * self.scale

    @property
    def last(self):
        return self.last_raw * self.scale


class SeriesDescriptor(BinaryStruct):
    """
    SERIES_SECTION_TYPES.SERIES_DESCRIPTOR: how the data block is laid out.
    """

    # What the data block has besides values (contents).
    RECORD_HEADERS = 1
    SPECTRUM_META = 2
    BENCH_OPTICS = 4

    byte_length = UInt32(0x00)
    version = UInt32(0x04)
    value_size = UInt32(0x08)                         # bytes per value: 4
    is_external = UInt32(0x0C)                        # 1: the data is in filename
    data_key = UInt32(0x10)                           # SERIES_DATA
    record_header = UInt32(0x18)                      # 1: 100 bytes, else 96
    contents = UInt32(0x1C)
    # Within the data block.
    spectrum_meta_offset = UInt32(0x20)
    bench_optics_offset = UInt32(0x24)
    records_offset = UInt32(0x28)
    # Counts 96 bytes for the first record's header, also when it has 100.
    values_offset = UInt32(0x2C)
    filename = CString(0x30, 260)
    title = CString(0x134, 256)                       # "Blob Title" in all samples
    number_of_dimensions = UInt32(0x234)

    _DIMENSIONS = 0x238

    def _size(self):
        return self._DIMENSIONS + self.number_of_dimensions * SeriesDimension.SIZE

    SIZE = _size

    @property
    def record_header_size(self):
        return 100 if self.record_header == 1 else 96

    @property
    def dimensions(self):
        start = self._offset + self._DIMENSIONS
        return [
            SeriesDimension(self._file, start + i * SeriesDimension.SIZE, SeriesDimension.SIZE)
            for i in range(self.number_of_dimensions)
        ]

    def dimension(self, kind):
        """The dimension of a DIMENSION_TYPES kind, or None."""
        return next((d for d in self.dimensions if d.type == kind), None)


def read_floats(file, offset, count):
    """count float32 values as array('f')."""
    values = array("f")
    values.frombytes(file.read(offset, count * 4))

    if sys.byteorder == "big":
        values.byteswap()

    return values


class SeriesRecord(BinaryStruct):
    """
    One spectrum of the series: this header, then its values.

    x and to_numpy need the series, so records come from SRSFile.records.
    """

    number_of_scans = UInt32(0x00)
    start_time_cs = UInt32(0x04)                      # 1/100 s since the start
    temperature = Float32(0x08)
    pressure = Float32(0x0C)
    title = CString(0x10, 64)
    stage_x = Float32(0x50)
    stage_y = Float32(0x54)
    # OMNIC's own detector ID (1 MCT/A, 12 DTGS KBr, 14 DTGS TEC, ...), not
    # the code in BenchOptics.
    detector_id = UInt32(0x58)
    peak_height = Float32(0x5C)
    # In OMNIC's 100-byte headers: 1 or 0 by turns in a bidirectional series,
    # where 1 goes with a negative centreburst.
    direction = UInt32(0x60)

    index = None
    series = None

    @property
    def _partial_size(self):
        return self.series.descriptor.record_header_size

    @property
    def time(self):
        """Minutes since the start of the series, as OMNIC shows it."""
        return self.start_time_cs / 6000

    @property
    def values(self):
        return read_floats(self._file, self._offset + self._partial_size, self.series.number_of_points)

    @property
    def x(self):
        return self.series.x

    def to_numpy(self):
        """(x, values) as numpy arrays."""
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.asarray(self.x), np.asarray(self.values)


class BasisVector(BinaryStruct):
    """
    SERIES_SECTION_TYPES.BASIS_VECTOR: one Gram-Schmidt basis vector.

    In two samples the first three values are leftover memory instead
    of data.
    """

    time = UInt32(0x00)                               # 0 in all samples

    def _size(self):
        return self.available_size

    SIZE = _size

    @property
    def values(self):
        return read_floats(self._file, self._offset + 4, self.available_size // 4 - 1)


class GramSchmidtInterferograms(BinaryStruct):
    """
    SERIES_SECTION_TYPES.GRAM_SCHMIDT_INTERFEROGRAMS: the part of every
    interferogram that the Gram-Schmidt profile is computed from.  All 0xFF
    (NaN) in high-speed series, which have no such profile.
    """

    rows = UInt32(0x00)
    points = UInt32(0x04)

    def _size(self):
        return 8 + 4 * self.rows * self.points

    SIZE = _size

    @property
    def values(self):
        """rows * points values, one interferogram after the other."""
        return read_floats(self._file, self._offset + 8, self.rows * self.points)

    def to_numpy(self):
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.asarray(self.values).reshape(self.rows, self.points)


class ProfileValues(BinaryStruct):
    """SERIES_SECTION_TYPES.PROFILE: a profile's values, one per record."""

    def _size(self):
        return self.available_size // 4 * 4

    SIZE = _size

    @property
    def values(self):
        return read_floats(self._file, self._offset, self.available_size // 4)


SERIES_PAYLOADS = {
    **SECTION_PAYLOADS,
    SERIES_SECTION_TYPES.SERIES_INFO: SeriesInfo,
    SERIES_SECTION_TYPES.SERIES_DESCRIPTOR: SeriesDescriptor,
    SERIES_SECTION_TYPES.BASIS_VECTOR: BasisVector,
    SERIES_SECTION_TYPES.GRAM_SCHMIDT_INTERFEROGRAMS: GramSchmidtInterferograms,
    SERIES_SECTION_TYPES.PROFILE: ProfileValues,
}


class SRSSection(Section):
    """A block of a series file; type is a SERIES_SECTION_TYPES or SECTION_TYPES member, or the key."""

    META = SRSSectionMeta
    PAYLOADS = SERIES_PAYLOADS

    @property
    def type(self):
        try:
            return SERIES_SECTION_TYPES(self.key)
        except ValueError:
            return section_type_of(self.key)

    @property
    def is_free(self):
        return self.key == SECTION_TYPES.LIBRARY_GRID_SLOT
