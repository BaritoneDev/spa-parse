"""
Series files (.srs): GC-IR, TGA-IR, kinetics, rapid scan, high-speed and map
data.

Example::

    with SRSFile("run.srs") as srs:
        print(srs.title, len(srs), "spectra")

        x, times, values = srs.to_numpy()        # values[i] is the spectrum at times[i] (minutes)

        record = srs.records[10]
        print(record.time, record.title)

        for profile in srs.profiles:             # e.g. the Gram-Schmidt profile
            print(profile.title, profile.values)

        background = srs.backgrounds[0]          # an ordinary spectrum
        print(background.title, background.spectrum.x[0])
"""

import os
from array import array

from ._optional import import_optional_dependency
from .binary import BinaryFile, BinaryFormatError, SizeMismatchError
from .constants import SECTIONS_OFFSET, SRS_MAGIC
from .enums import DIMENSION_TYPES, FILE_TYPES, INFO_TYPES, SECTION_TYPES, SERIES_SECTION_TYPES
from .spa_file import GroupMember, SectionContainer
from .structs import BenchOptics, SpectrumMeta
from .structs.series import SeriesRecord, SRSHeader, SRSSection, SRSSectionMeta


SERIES_INDEX = 1
BACKGROUND_INDEX = 0


def is_srs(filepath):
    """Whether the file starts with the signature of series files."""
    signature = SRS_MAGIC.encode("latin1")

    with open(filepath, "rb") as file:
        return file.read(len(signature)) == signature


class SeriesBackground(GroupMember):
    """
    A background of a series, with the attributes of an SPAFile.  Like the
    series, and unlike a .SPA, its spectrum runs from the low to the high
    wavenumber (its x axis takes care of that).
    """

    ascending_x = True


class SeriesProfile(SectionContainer):
    """
    A profile: one value per spectrum of the series, from SRSFile.profiles.

    title and header (SpectrumHeaderParameters) come from OMNIC's spectrum
    header of the profile; description_history and processing_flags are
    available as on a spectrum.
    """

    def __init__(self, series, index, sections, header):
        self.series = series
        self.file = series.file
        self.index = index
        self.active_sections = sections
        self.header = header

    @property
    def title(self):
        """For example "Gram-Schmidt" or "Area: 1750 - 1150 cm-1"."""
        return self.header.Title if self.header is not None else ""

    @property
    def values(self):
        payloads = self.payloads_of(SERIES_SECTION_TYPES.PROFILE)
        return payloads[0].values if payloads else array("f")

    def to_numpy(self):
        """(times in minutes, values) as numpy arrays."""
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.asarray(self.series.times), np.asarray(self.values)

    def __repr__(self):
        return f"<SeriesProfile {self.index} title={self.title!r}>"


class SRSFile:
    """
    A series file: many spectra on one x axis, with their times, background(s)
    and profiles.

    The file is opened read-only.  encoding is the Windows code page of the PC
    that wrote it, as for SPAFile.
    """

    # OMNIC pads its blocks to 4 bytes from uncleared memory.
    strict_sizes = False

    def __init__(self, filepath, encoding=BinaryFile.DEFAULT_ENCODING):
        self.filepath = os.path.abspath(os.fspath(filepath))
        self.file = BinaryFile(self.filepath, mode="rb", encoding=encoding)

        try:
            self.header = SRSHeader(self.file, 0, SRSHeader.SIZE)
            self.header.magic
            self.sections = self._read_sections()
            self._read_layout()
        except Exception:
            self.file.close()
            raise

    def _read_sections(self):
        count = self.header.number_of_sections
        size = SRSSectionMeta.SIZE

        if SECTIONS_OFFSET + count * size > self.file.size:
            raise BinaryFormatError(f"{count} key records do not fit in a {self.file.size}-byte file")

        return [SRSSection(self.file, SECTIONS_OFFSET + i * size, spa=self, index=i) for i in range(count)]

    def _read_layout(self):
        found = {section.type: section for section in self.active_sections if section.key_index == SERIES_INDEX}
        data = found.get(SERIES_SECTION_TYPES.SERIES_DATA)
        descriptor = found.get(SERIES_SECTION_TYPES.SERIES_DESCRIPTOR)

        if data is None or descriptor is None:
            raise BinaryFormatError("no series data block: an older series layout, which is not supported")

        data.check_bounds()
        self._data = data
        self.descriptor = descriptor.payload

        if self.descriptor.is_external:
            raise BinaryFormatError(f"the series data is in another file: {self.descriptor.filename!r}")
        if self.descriptor.value_size != 4 or not self.descriptor.contents & self.descriptor.RECORD_HEADERS:
            raise BinaryFormatError("unknown layout of the series data")

        # Next to 0x82 blocks, everything of the series itself has key_index 1.
        self._header = SectionContainer()
        self._header.active_sections = [s for s in self.active_sections if s.key_index == SERIES_INDEX]

    @property
    def kind(self):
        return FILE_TYPES.SERIES

    @property
    def active_sections(self):
        """All blocks but the freed ones, in key-table order."""
        return [section for section in self.sections if not section.is_free]

    def sections_of(self, section_type):
        return [section for section in self.active_sections if section.type == section_type]

    # -- the series ----------------------------------------------------------

    @property
    def info(self):
        """SeriesInfo: type, title, time range, temperatures; None if absent."""
        payloads = self._header.payloads_of(SERIES_SECTION_TYPES.SERIES_INFO)
        return payloads[0] if payloads else None

    @property
    def title(self):
        """The title of the series (the header's file title may differ)."""
        return self.info.title if self.info is not None else self.header.title

    @property
    def spectrum_meta(self):
        """
        SpectrumMeta of the series' spectra.  OMNIC stores it twice; this is
        the copy at the head of the data, which has to be there.
        """
        return SpectrumMeta(self.file, self._data.offset + self.descriptor.spectrum_meta_offset, SpectrumMeta.SIZE)

    @property
    def bench_optics(self):
        return BenchOptics(self.file, self._data.offset + self.descriptor.bench_optics_offset, BenchOptics.SIZE)

    @property
    def processing_flags(self):
        return self._header.processing_flags

    @property
    def custom_info(self):
        return self._header.custom_info

    @property
    def description_history(self):
        return self._header.description_history

    @property
    def display(self):
        """SeriesDisplayParameters: how OMNIC shows the series, or None."""
        return self._information(INFO_TYPES.SERIES_DISPLAY).get(0)

    def _information(self, info_type):
        """Parameter sets of a class by instance number."""
        return {
            section.owner_instance: section.payload.payload
            for section in self.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
            if section.owner_class == info_type and section.payload is not None
        }

    # -- the spectra ---------------------------------------------------------

    @property
    def number_of_points(self):
        return self.spectrum_meta.spectrum_points

    @property
    def _record_size(self):
        return self.descriptor.record_header_size + 4 * self.number_of_points

    @property
    def number_of_spectra(self):
        return (self._data.length - self.descriptor.records_offset) // self._record_size

    def __len__(self):
        return self.number_of_spectra

    @property
    def _records_start(self):
        return self._data.offset + self.descriptor.records_offset

    @property
    def records(self):
        """The spectra, as a list of SeriesRecord; their values are read when asked for."""
        size, records = self._record_size, []

        for i in range(self.number_of_spectra):
            record = SeriesRecord(self.file, self._records_start + i * size, size)
            record.series, record.index = self, i
            records.append(record)

        return records

    @property
    def times(self):
        """array('d') with the time of each spectrum, in minutes."""
        return array("d", (record.time for record in self.records))

    @property
    def is_interferogram(self):
        """Whether the series holds interferograms (rapid scan before processing)."""
        return self.descriptor.dimension(DIMENSION_TYPES.X).unit == 2

    @property
    def x(self):
        """
        array('d') x axis: ascending wavenumbers, the opposite of a .SPA, or
        point numbers from 0 for interferograms.
        """
        meta, n = self.spectrum_meta, self.number_of_points

        if self.is_interferogram:
            return array("d", range(n))

        low, high = sorted((meta.wavenumber_min, meta.wavenumber_max))
        step = (high - low) / (n - 1) if n > 1 else 0.0

        return array("d", (low + i * step for i in range(n)))

    @property
    def x_unit(self):
        return self.spectrum_meta.xunit

    @property
    def y_unit(self):
        return self.spectrum_meta.dataunit

    def to_numpy(self):
        """
        (x, times, values): the x axis, the times in minutes and a float32
        array of shape (spectra, points).
        """
        np = import_optional_dependency("numpy", "Required for to_numpy().")

        skip = self.descriptor.record_header_size
        dtype = np.dtype({"names": ["values"], "formats": [("<f4", (self.number_of_points,))],
                          "offsets": [skip], "itemsize": self._record_size})
        raw = self.file.read(self._records_start, self.number_of_spectra * self._record_size)
        values = np.frombuffer(raw, dtype=dtype)["values"].copy()

        return np.asarray(self.x), np.asarray(self.times), values

    # -- backgrounds, profiles, Gram-Schmidt ---------------------------------

    @property
    def backgrounds(self):
        """
        The background(s) as spectra with the attributes of an SPAFile: one, or
        a forward and a reverse one in bidirectional series.  A rapid scan has
        its background as an interferogram, also in .spectrum.
        """
        groups = {}

        for section in self.active_sections:
            if section.key_index == BACKGROUND_INDEX and isinstance(section.type, SECTION_TYPES) \
                    and section.type != SECTION_TYPES.EXPERIMENT_INFORMATION:
                groups.setdefault(section.index_long, []).append(section)

        return [
            SeriesBackground(self, i, sections) for i, (_, sections) in enumerate(sorted(groups.items()))
            if any(section.type == SECTION_TYPES.METADATA_SPECTRUM for section in sections)
        ]

    @property
    def profiles(self):
        headers = self._information(INFO_TYPES.SPECTRUM_HEADER)
        profiles = []

        for number in sorted(s.key_index for s in self.sections_of(SERIES_SECTION_TYPES.PROFILE)):
            sections = [s for s in self.active_sections
                        if s.key_index == number and s.type != SECTION_TYPES.EXPERIMENT_INFORMATION]
            profiles.append(SeriesProfile(self, number, sections, headers.get(number)))

        return profiles

    @property
    def basis_vectors(self):
        """The Gram-Schmidt basis: a list of BasisVector, empty in high-speed series."""
        sections = self.sections_of(SERIES_SECTION_TYPES.BASIS_VECTOR)
        return [section.payload for section in sorted(sections, key=lambda s: s.key_index)]

    @property
    def gram_schmidt(self):
        """GramSchmidtInterferograms, or None."""
        sections = self.sections_of(SERIES_SECTION_TYPES.GRAM_SCHMIDT_INTERFEROGRAMS)
        return sections[0].payload if sections else None

    # -- the file ------------------------------------------------------------

    def check_sizes(self):
        """
        Check the sizes the file states against each other: the blocks, the
        data block against the numbers of points and records, the background
        and the profiles.  Raises SizeMismatchError.
        """
        for section in self.active_sections:
            section.check_bounds()

            if section.end > self.file.size:
                raise SizeMismatchError(f"{section.type!r}: block runs past the end of the file")

            payload = section.payload

            if hasattr(payload, "payload"):
                payload.payload

        rest = (self._data.length - self.descriptor.records_offset) % self._record_size

        if rest:
            raise SizeMismatchError(f"series data: {rest} bytes left after {len(self)} records")

        for kind, count in ((DIMENSION_TYPES.X, self.number_of_points), (DIMENSION_TYPES.Z, len(self))):
            dimension = self.descriptor.dimension(kind)

            if dimension is not None and dimension.count != count:
                raise SizeMismatchError(f"series data: the descriptor states {dimension.count} for {kind.name}, not {count}")

        for background in self.backgrounds:
            if background.spectrum is not None:
                background.spectrum.check_count()

        for profile in self.profiles:
            if len(profile.values) != len(self):
                raise SizeMismatchError(f"{profile!r}: {len(profile.values)} values for {len(self)} spectra")

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def __repr__(self):
        return f"<SRSFile path={self.filepath!r}, title={self.title!r}, spectra={len(self)}>"


def inspect_srs(filepath):
    """Print what a series file holds."""
    with SRSFile(filepath) as srs:
        info, meta, times = srs.info, srs.spectrum_meta, srs.times
        name = lambda value: getattr(value, "name", value)

        print(srs)
        print()
        print(f"  type:         {name(info.series_type) if info is not None else None}")
        print(f"  version:      {srs.header.version}")
        print(f"  spectra:      {len(srs)}, {times[0]:.3f} to {times[-1]:.3f} min")
        print(f"  points:       {srs.number_of_points}, {srs.x[0]:.2f} to {srs.x[-1]:.2f} ({name(srs.x_unit)})")
        print(f"  values:       {name(srs.y_unit)} ({name(meta.data_type)})")
        print()

        for background in srs.backgrounds:
            print(f"  background {background.index}: {background.title!r}, {background.datetime}")
        for profile in srs.profiles:
            print(f"  profile {profile.index}: {profile.title!r}")

        print()

        for section in srs.sections:
            print(f"  [{section.index:2}] type={section.type!r:<62} offset=0x{section.offset:08X} "
                  f"length=0x{section.length:08X} key_index={section.key_index} index_long=0x{section.index_long:X}")
