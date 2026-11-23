"""
High-level SPA file access.

Example::

    with SPAFile("measurement.SPA", mode="rb") as spa:
        print(spa.title)

        section = spa.active_sections[0]

        print(section)
        print(section.type)
        print(hex(section.offset))
        print(section.length)

        # Lazy payload access:
        data = section.raw

        # Zero-copy access:
        view = section.raw_view

    # Typed payloads, e.g. the spectrum with its x axis:
    with SPAFile("measurement.SPA", mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]
        x, y = spectrum.x, spectrum.values   # or spectrum.to_numpy()

    # Text written by a non-Western OMNIC install (default: cp1252):
    with SPAFile("polish.SPA", mode="rb", encoding="cp1250") as spa:
        print(spa.title)

    # Modification (opened with the default mode="r+b"):
    with SPAFile("measurement.SPA") as spa:
        spa.title = "Modified title"
        spa.sections[0].index_long = 123
        spa.flush()
"""

import os

from .binary import BinaryFile, BinaryFormatError
from .constants import (
    HEADER_OFFSET,
    PHYSICAL_SECTION_COUNT,
    SECTIONS_OFFSET,
    SPA_MAGIC,
)
from .enums import ACCESSORY_TYPE, DISPERSIVE_RAMAN_BENCHES, RAMAN_ACCESSORY_TYPES, SECTION_TYPES
from .names import INFO_NAMES, SECTION_NAMES
from .structs import Annotations, BasicAnnotations, DataArray, ExperimentInfo, Section, SectionMeta, SPAHeader


def _attribute_map():
    """
    Convenience attribute name -> list of (section type, info type) lookups,
    tried in order.  Experiment information is reached through its
    subtypes; sections without a payload struct are left out.
    """
    attributes = {}

    for section_type, name in SECTION_NAMES.items():
        if section_type in (SECTION_TYPES.EXPERIMENT_INFORMATION, SECTION_TYPES.NEWER_LAYOUT_ZEROS):
            continue

        attributes.setdefault(name, []).append((section_type, None))

    for info_type, name in INFO_NAMES.items():
        attributes.setdefault(name, []).append((SECTION_TYPES.EXPERIMENT_INFORMATION, info_type))

    return attributes


ATTRIBUTES = _attribute_map()


# ============================================================================
# SPA file
# ============================================================================

class SPAFile:
    """
    High-level SPA file.

    The header and section table are parsed immediately, but section
    payloads remain lazy.

    Convenience attributes give the first payload of a kind, or None:
    spa.spectrum, spa.spectrum_meta, spa.ifg, spa.ifg_meta, spa.ifg_bg,
    spa.comment, spa.description_history, spa.bench_optics,
    spa.processing_flags, spa.custom_info, spa.annotations, and for the
    experiment-information subtypes spa.experiment_accessory, spa.system,
    spa.laserfreq, spa.stepscan_meta, spa.peak_table, ...  (names from
    SECTION_NAMES and INFO_NAMES; ATTRIBUTES lists them).  payloads_of
    gives all payloads of a kind.

    encoding is the Windows code page of the PC that wrote the file; OMNIC
    does not record it.  Bytes the code page leaves undefined round-trip
    unchanged.
    """

    HEADER_OFFSET = HEADER_OFFSET
    SECTIONS_OFFSET = SECTIONS_OFFSET

    PHYSICAL_SECTION_COUNT = PHYSICAL_SECTION_COUNT

    MAGIC = SPA_MAGIC.encode("latin1")

    def __init__(self, filepath, mode="r+b", encoding=BinaryFile.DEFAULT_ENCODING):
        self.filepath = os.path.abspath(
            os.fspath(filepath)
        )

        self.file = BinaryFile(
            self.filepath,
            mode=mode,
            encoding=encoding,
        )

        self.header = SPAHeader(
            self.file,
            self.HEADER_OFFSET,
            SPAHeader.SIZE,
        )

        self._validate_header()

        self.sections = self._read_sections()

    def _validate_header(self):
        # Reading the constant fields raises BinaryFormatError on mismatch.
        self.header.magic
        self.header.marker

    def _table_capacity(self):
        """
        Number of key-table slots: the room between the table start and the
        first block an active record points to.  That is 16 in nearly all
        files (first block at 0x230) and 48 in one library sample.

        The active records must fit in front of the blocks they point to;
        otherwise (e.g. an SPG file, which shares the signature) the file is
        rejected.
        """
        count = self.number_of_sections
        table_end = self.SECTIONS_OFFSET + count * SectionMeta.SIZE

        if table_end > self.file.size:
            raise BinaryFormatError(
                f"{count} key records do not fit in a "
                f"{self.file.size}-byte file; not an SPA file?"
            )

        offsets = [
            section.offset
            for section in (
                Section(self.file, self.SECTIONS_OFFSET + i * SectionMeta.SIZE)
                for i in range(count)
            )
            if section.length
        ]

        if not offsets:
            return max(count, self.PHYSICAL_SECTION_COUNT)

        first_block = min(offsets)

        if first_block < table_end:
            raise BinaryFormatError(
                f"{count} key records overlap the block at "
                f"0x{first_block:X}; not an SPA file?"
            )

        return (first_block - self.SECTIONS_OFFSET) // SectionMeta.SIZE

    def _read_sections(self):
        sections = []

        for i in range(
            self._table_capacity()
        ):
            meta_offset = (
                self.SECTIONS_OFFSET
                + i * SectionMeta.SIZE
            )

            sections.append(
                Section(
                    self.file,
                    meta_offset,
                    spa=self,
                )
            )

        return sections

    @property
    def title(self):
        return self.header.title

    @title.setter
    def title(self, value):
        self.header.title = value

    @property
    def number_of_sections(self):
        return self.header.number_of_sections

    @property
    def active_sections(self):
        """
        Sections indicated by number_of_sections.

        .sections holds every slot of the key table (usually 16).
        """
        return self.sections[
            :self.number_of_sections
        ]

    def sections_of(self, section_type, info_type=None):
        """
        Active sections of section_type, in file order.

        With info_type, only EXPERIMENT_INFORMATION sections of that
        subtype are returned.
        """
        sections = [
            section for section in self.active_sections
            if section.type == section_type
        ]

        if info_type is not None:
            sections = [
                section for section in sections
                if section.payload.info_type == info_type
            ]

        return sections

    def payloads_of(self, section_type, info_type=None):
        """
        Payloads of sections_of(section_type, info_type).

        With info_type the subtype payloads are returned, i.e.
        ExperimentInfo.payload rather than the ExperimentInfo itself.
        """
        payloads = [
            section.payload
            for section in self.sections_of(section_type, info_type)
        ]

        if info_type is not None:
            payloads = [payload.payload for payload in payloads]

        return payloads

    def __getattr__(self, name):
        lookups = ATTRIBUTES.get(name) if not name.startswith("_") else None

        if lookups is None:
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

        for section_type, info_type in lookups:
            payloads = self.payloads_of(section_type, info_type)

            if payloads:
                return payloads[0]

        return None

    def __dir__(self):
        return sorted(set(super().__dir__()) | set(ATTRIBUTES))

    @property
    def section_types(self):
        """Types of the active sections, in file order."""
        return [section.type for section in self.active_sections]

    @property
    def info_types(self):
        """Subtypes of the EXPERIMENT_INFORMATION sections, in file order."""
        return [
            section.payload.info_type
            for section in self.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
        ]

    @property
    def accessory(self):
        """
        The accessory ID of the experiment (SmartAccessoryID of the first
        EXPERIMENT_AND_ACCESSORY block) in the bench's numbering:
        RAMAN_ACCESSORY_TYPES on DISPERSIVE_RAMAN_BENCHES, else
        ACCESSORY_TYPE.  An ID outside the enum is returned as an int; None
        without the block.
        """
        info = self.experiment_accessory

        if info is None:
            return None

        value = int(info.SmartAccessoryID)
        bench = self.bench_optics.bench if self.bench_optics is not None else None
        enum = RAMAN_ACCESSORY_TYPES if bench in DISPERSIVE_RAMAN_BENCHES else ACCESSORY_TYPE

        try:
            return enum(value)
        except ValueError:
            return value

    @property
    def datetime(self):
        return self.header.datetime

    def check_sizes(self):
        """
        Check every size the file states against what it points to.

        - each key record's block lies inside the file;
        - each payload struct fills its block (padding only where the
          struct allows it, e.g. annotation and system-status padding);
        - experiment information: info_length against the section and the
          subtype struct, and the PEAK_TABLE text block;
        - data arrays: the number of values against the metadata;
        - annotations: each record against its length field.

        Payload access performs the same checks lazily; this runs them all.
        Raises SizeMismatchError (or BinaryFormatError) at the first problem.
        """
        for section in self.active_sections:
            section.check_bounds()
            payload = section.payload

            if isinstance(payload, ExperimentInfo):
                payload.payload
            elif isinstance(payload, DataArray):
                payload.check_count()
            elif isinstance(payload, (Annotations, BasicAnnotations)):
                payload.records

    def flush(self):
        self.file.flush()

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(
        self,
        exc_type,
        exc,
        tb,
    ):
        self.close()

    def __repr__(self):
        return (
            f"<{type(self).__name__} "
            f"path={self.filepath!r}, "
            f"title={self.title!r}, "
            f"sections={self.number_of_sections}>"
        )


# ============================================================================
# Test / inspection helper
# ============================================================================

def inspect_spa(filepath):
    """
    Small helper for trying the implementation.
    """

    with SPAFile(filepath, mode="rb") as spa:
        print(spa)
        print()

        print("Header")
        print("------")
        print(f"  title:              {spa.title!r}")
        print(f"  file_type:          {spa.header.file_type}")
        print(f"  version:            {spa.header.version}")
        print(f"  number_of_sections: {spa.number_of_sections}")
        print(f"  datetime:           {spa.header.datetime}")
        print(f"  extended_time:      {spa.header.extended_time}")
        print()

        print("Sections")
        print("--------")

        for i, section in enumerate(spa.sections):
            print(
                f"  [{i:2}] "
                f"type={section.type!r:<32} "
                f"offset=0x{section.offset:08X} "
                f"length=0x{section.length:08X} "
                f"end=0x{section.end:08X} "
                f"payload={_payload_label(section)}"
            )


def _payload_label(section):
    try:
        payload = section.payload
    except Exception as exc:
        return f"<error: {exc}>"

    if payload is None:
        return "raw"

    label = type(payload).__name__

    if isinstance(payload, ExperimentInfo):
        info_type = payload.info_type
        name = getattr(info_type, "name", info_type)
        inner = payload.payload
        label += f"[{name}: {type(inner).__name__ if inner is not None else 'raw'}]"

    return label
