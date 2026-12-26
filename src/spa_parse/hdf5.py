"""
HDF5 export (needs h5py: pip install spa-parse[hdf5]; for zstd/blosc2/lz4
also hdf5plugin: pip install spa-parse[hdf5-compression]).

    from spa_parse.hdf5 import to_hdf5, to_hdf5_collection

    to_hdf5("sample.SPA", "sample.h5")                      # gzip, readable anywhere
    to_hdf5("sample.SPA", "sample.h5", compression="zstd")  # smaller, needs hdf5plugin to read
    to_hdf5_collection(["a.SPA", "b.SPA"], "set.h5")        # one subtree per file

Layout (LAYOUT_VERSION 1), in this order (groups keep insertion order):

    /                          format, layout_version, spa_parse_version, source_name,
                               source_size, source_md5, encoding, title, datetime (ISO 8601,
                               UTC), datetime_unix, file_type, version, key_table_blocks,
                               extended_time, number_of_sections
    /spectrum                  float32 values in stored order; x_first, x_last, x_unit,
                               y_unit, n_points (the x axis is linear: attributes only,
                               axes=True adds /spectrum_x as a dimension scale)
    /spectrum_meta             SpectrumMeta fields
    /interferograms/sample     float32; InterferogramMeta fields, peak_index, opd_step
    /interferograms/background
    /children/<name>           float32; the child spectra OMNIC keeps with the main one
    /ratio_state               RatioState fields, only when one of them is not 0
    /instrument/bench          BenchOptics fields
    /instrument/processing_flags   raw bytes and every bit field
    /experiment/<name>         one group per info subtype in file order (INFO_NAMES; _2, _3
                               for repeats): info_type, aux and the subtype's fields;
                               system/ (rtf, text), peak_table/ (result_format, text or
                               metafile bytes, peaks table)
    /text/comment, /text/history, /text/custom_info
    /series, /gram_schmidt,    instead of the groups above in series files (.srs):
    /profiles, /background     values (spectra x points), x and time (minutes), a table of the
                               records, OMNIC's profiles and the background's spectrum
    /annotations               table: source, type, flags, x, x_label, y_label, text,
                               baseline_start/end, area_start/end (NaN when absent)
    /spectra/<n>/              group files (.spg) and saved reports: one group per member with
                               title, datetime, datetime_unix, extended_time and the layout
                               above, from spectrum to annotations; these are then not in the root
    /sections                  the key table in file order (with type_name), with the HDF5
                               path of each section
    /raw/<index>_<KEY>         bytes of sections without a decoder

Every enum or flag value is followed by <name>_name, its string form (member
name, flag names joined with "|" ("NONE" for no flags), or "UNKNOWN (n)");
tables carry a type_name column.  The computed properties of each struct follow its fields
(e.g. SpectrumMeta.measurement_time in seconds, resolution, opd_step).

Field names are those of the Python structs.  Strings are fixed-length
UTF-8 (decoded with the SPA file's encoding, recorded in the root).  An enum
value is stored with an HDF5 enum type holding just that member, so readers
see its name (h5py.check_enum_dtype); values outside the enum are plain
integers.  Arrays are compressed; scalars are attributes, kept compact in the
object headers.
"""

import enum
import hashlib
import os
from datetime import timezone
from pathlib import Path

import numpy as np

from ._optional import import_optional_dependency
from .binary import BitField, EnumField, StructField, Timestamp32
from .enums import ANNOTATION_TYPES, FILE_TYPES, INFO_TYPES, SECTION_TYPES, SERIES_SECTION_TYPES
from .names import INFO_NAMES, SECTION_NAMES
from .spa_file import SPAFile
from .srs_file import SRSFile, is_srs
from .structs import ChildSpectrum, ExperimentInfo, WheelRecord
from .structs.obc_filters import OBCFILTERS
from .structs.parameter_sets import ParameterSet


FORMAT = "spa_parse.hdf5"
LAYOUT_VERSION = 1

# Arrays up to this many values are stored as one chunk.
SINGLE_CHUNK = 1 << 20

COMPRESSIONS = ("gzip", "zstd", "blosc2", "lz4", None)


def _h5py():
    return import_optional_dependency("h5py", "Required for spa_parse.hdf5 (pip install spa-parse[hdf5]).")


def _version():
    try:
        from importlib.metadata import version

        return version("spa-parse")
    except Exception:
        return "unknown"


def _filters(compression, level):
    """Dataset keyword arguments for a compression name."""
    if compression is None or compression == "none":
        return {}

    if compression == "gzip":
        return dict(compression="gzip", compression_opts=9 if level is None else level, shuffle=True)

    if compression not in COMPRESSIONS:
        raise ValueError(f"unknown compression {compression!r}; use one of {COMPRESSIONS}")

    plugin = import_optional_dependency(
        "hdf5plugin", f"Required for compression={compression!r} (pip install spa-parse[hdf5-compression])."
    )

    if compression == "zstd":
        return dict(shuffle=True, **plugin.Zstd(clevel=19 if level is None else level))
    if compression == "lz4":
        return dict(shuffle=True, **plugin.LZ4())

    return dict(**plugin.Blosc2(cname="zstd", clevel=9 if level is None else level,
                                filters=plugin.Blosc2.BITSHUFFLE))


# Attributes kept in the object header (compact) up to this many per object;
# HDF5's default of 8 moves larger sets into a separate heap and B-tree.
MAX_COMPACT_ATTRIBUTES = 1000


# Properties every BinaryStruct has (position and size bookkeeping), not data.
_BOOKKEEPING = {"offset", "size", "available_size", "trailing_size"}


def _properties(cls):
    """
    Names of the computed @property values of a struct class, in definition
    order (base classes first), e.g. SpectrumMeta.measurement_time (seconds)
    or resolution.  Field descriptors and bookkeeping properties are not
    included.
    """
    names = []

    for klass in reversed(cls.__mro__):
        for name, value in vars(klass).items():
            if isinstance(value, property) and name not in _BOOKKEEPING and name not in names:
                names.append(name)

    return names


def enum_text(value, field=None):
    """
    The string form of an enum or flag value: the member name, flag names
    joined with "|" ("NONE" when no flag is set), or "UNKNOWN (n)" for a value
    outside its enum.
    """
    if isinstance(value, enum.Flag):
        if value.name:
            return value.name
        if int(value) == 0:
            return "NONE"
        names = [m.name for m in type(value) if m.value and (int(value) & m.value) == m.value]
        return "|".join(names) if names else str(int(value))

    if isinstance(value, enum.Enum):
        return value.name

    return f"UNKNOWN ({int(value)})"


class _Writer:
    """Writes SPA files into an open h5py File; holds the compression filters."""

    def __init__(self, h5, compression, level, axes):
        self.h5py = _h5py()
        self.h5 = h5
        self.filters = _filters(compression, level)
        self.compression = compression
        self.axes = axes

    # -- objects -------------------------------------------------------------

    def group(self, parent, name):
        """A group that keeps link and attribute order and compact attributes."""
        h5p, h5g = self.h5py.h5p, self.h5py.h5g
        gcpl = h5p.create(h5p.GROUP_CREATE)
        gcpl.set_link_creation_order(h5p.CRT_ORDER_TRACKED | h5p.CRT_ORDER_INDEXED)
        gcpl.set_attr_creation_order(h5p.CRT_ORDER_TRACKED)
        gcpl.set_attr_phase_change(MAX_COMPACT_ATTRIBUTES, 0)
        return self.h5py.Group(h5g.create(parent.id, name.encode(), gcpl=gcpl))

    def string_dtype(self, encoded):
        # Fixed-length UTF-8: variable-length strings need a global heap
        # (4 KiB per collection), which dominates small files.
        return self.h5py.string_dtype("utf-8", max(len(encoded), 1))

    def enum_dtype(self, enum_cls, members, base):
        return self.h5py.enum_dtype({m.name: m.value for m in members}, basetype=np.dtype(base))

    # -- attributes ----------------------------------------------------------

    def attr(self, target, name, value, field=None):
        """
        One attribute.  An enum member gets an HDF5 enum type holding just
        that member (name and value, a few bytes); a value outside the enum
        or a flag combination is stored as its integer.  Enum and flag
        values are followed by <name>_name, their string form.
        """
        attrs = target.attrs
        base = np.dtype(field.fmt).newbyteorder("=") if isinstance(field, StructField) else None
        is_enum = isinstance(value, enum.Enum) or isinstance(field, EnumField)

        if is_enum:
            # The value, then its string form as <name>_name.
            self._enum_value(target, name, value, base)
            self.attr(target, f"{name}_name", enum_text(value, field))
        elif isinstance(value, bool) or isinstance(field, BitField) and field.width == 1:
            attrs.create(name, bool(value), dtype="?")
        elif isinstance(value, OBCFILTERS):
            attrs.create(name, value.to_int(), dtype="u2")
        elif isinstance(value, (bytes, bytearray)):
            if value:
                attrs.create(name, np.frombuffer(bytes(value), dtype="u1"))
            else:
                attrs.create(name, self.h5py.Empty("u1"))
        elif isinstance(value, str):
            encoded = value.encode("utf-8")
            attrs.create(name, encoded, dtype=self.string_dtype(encoded))
        elif base is not None and isinstance(value, (int, float)):
            attrs.create(name, value, dtype=base)
        elif isinstance(value, (int, float, np.number)):
            attrs[name] = value
        elif isinstance(value, tuple):
            attrs.create(name, np.array(value, dtype=f"<{field.code}"))
        elif value is None:
            pass
        else:
            self.attr(target, name, str(value))

    def _enum_value(self, target, name, value, base):
        attrs = target.attrs

        if isinstance(value, enum.Flag):
            attrs.create(name, int(value), dtype=base or "u4")
        elif isinstance(value, enum.Enum):
            attrs.create(name, int(value), dtype=self.enum_dtype(type(value), [value], base or "u4"))
        else:
            attrs.create(name, int(value), dtype=base or "u4")

    def struct_attrs(self, target, struct, skip=()):
        """The struct's fields, then its computed properties (see _properties)."""
        for name, field in type(struct).fields():
            if name in skip or isinstance(field, Timestamp32):
                continue

            self.attr(target, name, getattr(struct, name), field)

        for name in _properties(type(struct)):
            if name in skip:
                continue

            try:
                value = getattr(struct, name)
            except Exception:
                continue   # not computable for this record (e.g. needs other sections)

            if isinstance(value, (enum.Enum, bool, int, float, str, bytes, np.number)):
                self.attr(target, name, value)
            elif isinstance(value, ParameterSet):
                self.struct_attrs(self.group(target, name), value)

    # -- datasets ------------------------------------------------------------

    def array(self, parent, name, values, dtype="<f4"):
        data = np.asarray(values, dtype=dtype)
        kwargs = dict(self.filters) if data.size else {}

        if kwargs:
            kwargs["chunks"] = data.shape if data.size <= SINGLE_CHUNK else True

        return parent.create_dataset(name, data=data, **kwargs)

    def text(self, parent, name, value):
        encoded = value.encode("utf-8")
        return parent.create_dataset(name, data=encoded, dtype=self.string_dtype(encoded))

    def raw(self, parent, name, data):
        return self.array(parent, name, np.frombuffer(bytes(data), dtype="u1"), dtype="u1")

    # -- one SPA file --------------------------------------------------------

    def write(self, group, spa, source_path=None):
        spa.check_sizes()
        paths = {}

        self._root(group, spa)

        if source_path is not None:
            self.attr(group, "source_path", source_path)

        if any(member is not spa for member in spa.spectra):
            self._members(group, spa, paths)
        else:
            self._contents(group, spa, paths)

        self._native(group, spa, paths)
        self._raw_and_sections(group, spa, paths)

    def write_series(self, group, srs, source_path=None):
        """A series file (SRSFile)."""
        srs.check_sizes()
        data = srs.file.read(0, srs.file.size)
        paths = {}

        for name, value in (
            ("format", FORMAT), ("layout_version", np.uint16(LAYOUT_VERSION)), ("spa_parse_version", _version()),
            ("source_name", Path(srs.filepath).name), ("source_size", np.uint32(len(data))),
            ("source_md5", hashlib.md5(data).hexdigest()), ("encoding", srs.file.encoding), ("title", srs.title),
            ("file_type", np.uint16(srs.header.file_type)), ("version", np.uint16(srs.header.version)),
        ):
            self.attr(group, name, value)

        if source_path is not None:
            self.attr(group, "source_path", source_path)

        self._series(group, srs, paths)
        self._profiles(group, srs, paths)

        backgrounds = self.group(group, "background") if srs.backgrounds else None

        for background in srs.backgrounds:
            target = self.group(backgrounds, str(background.index))
            self.attr(target, "title", background.title)

            if background.datetime is not None:
                self.attr(target, "datetime", background.datetime.astimezone(timezone.utc).isoformat())

            self._contents(target, background, paths)

            for section in background.sections_of(SECTION_TYPES.MEMBER_TITLE)[:1]:
                paths[section.index] = target.name

        self._series_sections(group, srs, paths)

    def _series(self, group, srs, paths):
        parent = self.group(group, "series")
        x, times, values = srs.to_numpy()

        dataset = parent.create_dataset("values", data=values, chunks=(1, values.shape[1]), **self.filters)
        self.attr(dataset, "x_unit", srs.x_unit, type(srs.spectrum_meta).xunit)
        self.attr(dataset, "y_unit", srs.y_unit, type(srs.spectrum_meta).dataunit)

        for axis, name, scale in ((0, "time", times), (1, "x", x)):
            target = self.array(parent, name, scale, dtype="<f8")
            target.make_scale(name)
            dataset.dims[axis].attach_scale(target)

        self.attr(parent["time"], "unit", "min")

        records = srs.records
        titles = [record.title.encode("utf-8") for record in records]
        names = ["number_of_scans", "start_time_cs", "temperature", "pressure", "stage_x", "stage_y", "detector_id",
                 "peak_height", "direction"]
        fields = dict(type(records[0]).fields()) if records else {}
        rows = [tuple(getattr(record, name) or 0 for name in names) + (title,) for record, title in zip(records, titles)]
        dtype = np.dtype([(name, fields[name].fmt) for name in names if fields]
                         + [("title", self.string_dtype(b"x" * max(map(len, titles), default=1)))])

        if rows:
            parent.create_dataset("records", data=np.array(rows, dtype=dtype), **self.filters)

        for name, struct, section_type in (
            ("info", srs.info, SERIES_SECTION_TYPES.SERIES_INFO),
            ("spectrum_meta", srs.spectrum_meta, SECTION_TYPES.METADATA_SPECTRUM),
            ("bench", srs.bench_optics, SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS),
            ("processing_flags", srs.processing_flags, SECTION_TYPES.PROCESSING_FLAGS),
            ("custom_info", srs.custom_info, SECTION_TYPES.CUSTOM_INFO_1_2),
            ("descriptor", srs.descriptor, SERIES_SECTION_TYPES.SERIES_DESCRIPTOR),
        ):
            if struct is None:
                continue

            target = self.group(parent, name)
            self.struct_attrs(target, struct)
            self._mark(srs, paths, section_type, target.name)

        for i, dimension in enumerate(srs.descriptor.dimensions):
            self.struct_attrs(self.group(parent["descriptor"], f"dimension_{i}"), dimension)

        self._mark(srs, paths, SERIES_SECTION_TYPES.SERIES_DATA, dataset.name)

        if srs.description_history is not None:
            history = self.text(parent, "history", srs.description_history.text)
            self._mark(srs, paths, SECTION_TYPES.DESCRIPTION_AND_HISTORY, history.name)

        if srs.display is not None:
            target = self.group(parent, "display")
            self.struct_attrs(target, srs.display)

            for section in srs.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION):
                if section.owner_class == INFO_TYPES.SERIES_DISPLAY:
                    paths[section.index] = target.name

    def _mark(self, srs, paths, section_type, name, key_index=1):
        for section in srs.sections_of(section_type):
            if section.key_index == key_index:
                paths[section.index] = name

    def _profiles(self, group, srs, paths):
        basis, interferograms = srs.basis_vectors, srs.gram_schmidt

        if basis or interferograms is not None:
            parent = self.group(group, "gram_schmidt")

            if basis:
                dataset = self.array(parent, "basis", [vector.values for vector in basis])

                for section in srs.sections_of(SERIES_SECTION_TYPES.BASIS_VECTOR):
                    paths[section.index] = dataset.name

            if interferograms is not None:
                dataset = self.array(parent, "interferograms", interferograms.to_numpy())
                self._mark(srs, paths, SERIES_SECTION_TYPES.GRAM_SCHMIDT_INTERFEROGRAMS, dataset.name, 0)

        parent = self.group(group, "profiles") if srs.profiles else None

        for profile in srs.profiles:
            target = self.group(parent, str(profile.index))
            self.attr(target, "title", profile.title)
            values = self.array(target, "values", profile.values)
            self._mark(srs, paths, SERIES_SECTION_TYPES.PROFILE, values.name, profile.index)

            if profile.header is not None:
                header = self.group(target, "header")
                self.struct_attrs(header, profile.header)

                for section in srs.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION):
                    if (section.owner_class, section.owner_instance) == (INFO_TYPES.SPECTRUM_HEADER, profile.index):
                        paths[section.index] = header.name

            if profile.description_history is not None:
                history = self.text(target, "history", profile.description_history.text)
                self._mark(srs, paths, SECTION_TYPES.DESCRIPTION_AND_HISTORY, history.name, profile.index)

            if profile.processing_flags is not None:
                flags = self.group(target, "processing_flags")
                self.struct_attrs(flags, profile.processing_flags)
                self._mark(srs, paths, SECTION_TYPES.PROCESSING_FLAGS, flags.name, profile.index)

    def _series_sections(self, group, srs, paths):
        """/raw for the blocks not written elsewhere, and the key table."""
        raw, rows = None, []

        for section in srs.sections:
            kind = getattr(section.type, "name", f"KEY_{section.key:02X}")

            if section.index not in paths:
                raw = raw or self.group(group, "raw")
                paths[section.index] = self.raw(raw, f"{section.index:02d}_{kind}", section.raw).name

            rows.append((section.index, section.key, kind.encode(), section.offset, section.length,
                         section.key_index, section.index_long, paths[section.index].encode()))

        dtype = np.dtype([
            ("index", "<u2"), ("key", "<u2"), ("type_name", self.string_dtype(b"x" * max(len(row[2]) for row in rows))),
            ("block_offset", "<u8"), ("block_length", "<u4"), ("key_index", "<u4"), ("index_long", "<u4"),
            ("path", self.string_dtype(b"x" * max(len(row[-1]) for row in rows))),
        ])
        group.create_dataset("sections", data=np.array(rows, dtype=dtype))

    def _contents(self, group, spa, paths):
        """The decoded sections of an SPAFile or GroupMember."""
        self._spectrum(group, spa, paths)
        self._interferograms(group, spa, paths)
        self._children(group, spa, paths)
        self._instrument(group, spa, paths)
        self._experiment(group, spa, paths)
        self._text(group, spa, paths)
        self._annotations(group, spa, paths)

    def _members(self, group, spa, paths):
        parent = self.group(group, "spectra")
        width = len(str(len(spa.spectra) - 1))

        for member in spa.spectra:
            target = self.group(parent, f"{member.index:0{width}d}")
            self.attr(target, "title", member.title)
            stamp = member.datetime

            if stamp is not None:
                self.attr(target, "datetime", stamp.astimezone(timezone.utc).isoformat())
                self.attr(target, "datetime_unix", np.int64(stamp.timestamp()))
                self.attr(target, "extended_time", np.uint32(member.extended_time))

            self._contents(target, member, paths)

            for section in member.sections_of(SECTION_TYPES.MEMBER_TITLE)[:1]:
                paths[section.index] = target.name

    def _native(self, group, spa, paths):
        """What only OMNIC's own files hold: quant methods, menus, toolbars, wheel positions."""
        if spa.quant_method is not None:
            self._quant_method(group, spa.quant_method, paths)

        kinds = [("menu", 0xA1), ("toolbar", 0xA2)] if spa.kind == FILE_TYPES.CONFIGURATION else []
        items = {name: [s for s in spa.active_sections if s.key == key] for name, key in kinds}
        items["wheels"] = [s for s in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
                           if isinstance(s.payload, WheelRecord)]

        for name, sections in items.items():
            if not sections:
                continue

            parent = self.group(group, name)

            for i, section in enumerate(sections):
                target = self.group(parent, str(i))
                self.struct_attrs(target, section.payload)
                paths[section.index] = target.name

    def _quant_method(self, group, method, paths):
        parent = self.group(group, "quant_method")

        for name, key in (("header", 0x98), ("options", 0x9F), ("collection", 0x185)):
            struct = getattr(method, name)

            if struct is not None:
                target = self.group(parent, name)
                self.struct_attrs(target, struct)
                paths[method.section(key).index] = target.name

        for name in method.names:
            block = method[name]

            if isinstance(block.values, list):
                texts = [text.encode("utf-8") for text in block.values]
                dtype = self.string_dtype(b"x" * max(map(len, texts), default=1))
                dataset = parent.create_dataset(name, data=np.array(texts, dtype=dtype))
            else:
                values = block.to_numpy()
                dataset = self.array(parent, name, values, dtype=values.dtype)

            paths[method.section(name).index] = dataset.name

        if method.description:
            paths[method.section(0x83).index] = self.text(parent, "description", method.description).name

    def _root(self, group, spa):
        header = spa.header
        data = spa.file.read(0, spa.file.size)
        stamp = header.datetime

        for name, value in (
            ("format", FORMAT),
            ("layout_version", np.uint16(LAYOUT_VERSION)),
            ("spa_parse_version", _version()),
            ("source_name", Path(spa.filepath).name),
            ("source_size", np.uint32(len(data))),
            ("source_md5", hashlib.md5(data).hexdigest()),
            ("encoding", spa.file.encoding),
            ("title", header.title),
            ("datetime", stamp.astimezone(timezone.utc).isoformat()),
            ("datetime_unix", np.int64(stamp.timestamp())),
        ):
            self.attr(group, name, value)
        self.attr(group, "file_type", header.file_type, type(header).file_type)
        self.attr(group, "version", header.version, type(header).version)
        self.attr(group, "key_table_blocks", header.key_table_blocks, type(header).key_table_blocks)
        self.attr(group, "extended_time_raw", header.extended_time_raw, type(header).extended_time_raw)
        if header.extended_time is not None:
            self.attr(group, "extended_time", header.extended_time, type(header).extended_time_raw)
        self.attr(group, "number_of_sections", header.number_of_sections, type(header).number_of_sections)

    def _index(self, spa, section_type, info_type=None):
        """Key-table indices of the active sections of a kind."""
        sections = spa.sections_of(section_type, info_type)
        return [section.index for section in sections]

    def _spectrum(self, group, spa, paths):
        spectrum, meta = spa.spectrum, spa.spectrum_meta

        if spectrum is not None:
            dataset = self.array(group, "spectrum", spectrum.values)
            paths[self._index(spa, SECTION_TYPES.SPECTRUM)[0]] = dataset.name

            if meta is not None:
                x = spectrum.x
                dataset.attrs["x_first"] = np.float32(x[0])
                dataset.attrs["x_last"] = np.float32(x[-1])
                self.attr(dataset, "x_unit", meta.xunit, type(meta).xunit)
                self.attr(dataset, "y_unit", meta.dataunit, type(meta).dataunit)
            dataset.attrs["n_points"] = spectrum.count

            if self.axes and meta is not None:
                scale = self.array(group, "spectrum_x", spectrum.x, dtype="<f8")
                scale.make_scale("x")
                dataset.dims[0].attach_scale(scale)

        if meta is not None:
            target = self.group(group, "spectrum_meta")
            self.struct_attrs(target, meta)
            paths[self._index(spa, SECTION_TYPES.METADATA_SPECTRUM)[0]] = target.name

    def _interferograms(self, group, spa, paths):
        kinds = (
            ("sample", SECTION_TYPES.SAMPLE_INTERFEROGRAM, SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM),
            ("background", SECTION_TYPES.BACKGROUND_INTERFEROGRAM, SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM),
        )
        parent = None

        for name, data_type, meta_type in kinds:
            data = spa.payloads_of(data_type)

            if not data:
                continue

            parent = parent or self.group(group, "interferograms")
            ifg = data[0]
            dataset = self.array(parent, name, ifg.values)
            paths[self._index(spa, data_type)[0]] = dataset.name

            metas = spa.payloads_of(meta_type)
            if metas:
                self.struct_attrs(dataset, metas[0])
                paths[self._index(spa, meta_type)[0]] = dataset.name

                if ifg.peak_index is not None:
                    dataset.attrs["peak_index"] = ifg.peak_index

            try:
                dataset.attrs["opd_step"] = ifg.opd_step
            except Exception:
                pass

    def _children(self, group, spa, paths):
        """The spectra OMNIC keeps with the main one, and how it was ratioed."""
        parent = None

        for data_type, meta_type in ChildSpectrum.METAS.items():
            for child in spa.payloads_of(data_type)[:1]:
                parent = parent or self.group(group, "children")
                dataset = self.array(parent, SECTION_NAMES[data_type], child.values)
                paths[self._index(spa, data_type)[0]] = dataset.name

                for meta in spa.payloads_of(meta_type)[:1]:
                    self.struct_attrs(dataset, meta)
                    paths[self._index(spa, meta_type)[0]] = dataset.name

        state = spa.ratio_state

        # Empty in nearly every file; the bytes are in /raw all the same.
        if state is not None and (state.ratio_mode or state.unknown or state.sign_marker):
            target = self.group(group, "ratio_state")
            self.struct_attrs(target, state)
            paths[self._index(spa, SECTION_TYPES.NEWER_LAYOUT_ZEROS)[0]] = target.name

    def _instrument(self, group, spa, paths):
        bench, flags = spa.bench_optics, spa.processing_flags

        if bench is None and flags is None:
            return

        parent = self.group(group, "instrument")

        if bench is not None:
            target = self.group(parent, "bench")
            self.struct_attrs(target, bench)
            paths[self._index(spa, SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS)[0]] = target.name

        if flags is not None:
            target = self.group(parent, "processing_flags")
            self.struct_attrs(target, flags)
            paths[self._index(spa, SECTION_TYPES.PROCESSING_FLAGS)[0]] = target.name

    def _experiment(self, group, spa, paths):
        sections = spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
        parent = None
        used = {}

        for section in sections:
            index = section.index
            info = section.payload

            if not isinstance(info, ExperimentInfo):
                continue  # no info header: written below, or to /raw

            info_type = info.info_type
            inner = info.payload

            if inner is None:
                continue  # no decoder: written to /raw

            base = INFO_NAMES.get(info_type, f"info_{int(info_type)}")
            used[base] = used.get(base, 0) + 1
            name = base if used[base] == 1 else f"{base}_{used[base]}"

            parent = parent or self.group(group, "experiment")
            target = self.group(parent, name)
            self.attr(target, "info_type", info_type, ExperimentInfo.info_type)
            target.attrs["aux"] = np.uint16(info.aux)
            paths[index] = target.name

            if info_type == INFO_TYPES.SYSTEM_STATUS:
                self.text(target, "rtf", inner.rtfstring)
                self.text(target, "text", inner.string)
            elif info_type == INFO_TYPES.PEAK_TABLE:
                self.attr(target, "result_format", info.result_format)
                self.struct_attrs(target, inner)
                text = info.tail_text
                if text is not None:
                    self.text(target, "text", text)
                elif info.tail_block is not None:
                    self.raw(target, "metafile", info.tail_block)
                table = info.peak_table
                if table is not None:
                    peaks = np.array([tuple(p) for p in table.peaks], dtype=[("position", "<f8"), ("intensity", "<f8")])
                    target.create_dataset("peaks", data=peaks)
            else:
                if info_type == INFO_TYPES.STEPSCAN:
                    self.attr(target, "stepmode_type", info.stepmode_type)
                    self.attr(target, "stepmode_flags", info.stepmode_flags)
                self.struct_attrs(target, inner)

    def _text(self, group, spa, paths):
        comment, history, custom = spa.comment, spa.description_history, spa.custom_info

        if comment is None and history is None and custom is None:
            return

        parent = self.group(group, "text")

        if comment is not None:
            dataset = self.text(parent, "comment", comment.text)
            dataset.attrs["lines"] = len(comment.lines)
            paths[self._index(spa, SECTION_TYPES.USER_TEXT_COMMENT_BOX)[0]] = dataset.name

        if history is not None:
            dataset = self.text(parent, "history", history.text)
            paths[self._index(spa, SECTION_TYPES.DESCRIPTION_AND_HISTORY)[0]] = dataset.name

        if custom is not None:
            target = self.group(parent, "custom_info")
            self.struct_attrs(target, custom)
            paths[self._index(spa, SECTION_TYPES.CUSTOM_INFO_1_2)[0]] = target.name

    def _annotations(self, group, spa, paths):
        rows, indices = [], []

        def number(v):
            return np.nan if v is None else v

        for section_type in (SECTION_TYPES.BASIC_ANNOTATIONS, SECTION_TYPES.ANNOTATIONS):
            for section in spa.sections_of(section_type):
                indices.append(section.index)

                for record in section.payload:
                    rows.append((
                        int(section_type), int(record.type), enum_text(record.type).encode(),
                        int(record.type), record.x, record.x_label, record.y_label,
                        record.text.encode("utf-8"),
                        number(record.baseline_start), number(record.baseline_end),
                        number(record.area_start), number(record.area_end),
                    ))

        if not indices:
            return

        sources = [SECTION_TYPES(t) for t in sorted({row[0] for row in rows})] or [SECTION_TYPES.BASIC_ANNOTATIONS]
        kinds = [ANNOTATION_TYPES(t) for t in sorted({row[1] for row in rows}) if t in ANNOTATION_TYPES._value2member_map_]
        dtype = np.dtype([
            ("source", self.enum_dtype(SECTION_TYPES, sources, "u1")),
            ("type", self.enum_dtype(ANNOTATION_TYPES, kinds, "u2")),
            ("type_name", self.string_dtype(b"x" * max((len(row[2]) for row in rows), default=1))),
            ("flags", "<u2"), ("x", "<f4"), ("x_label", "<f4"), ("y_label", "<f4"),
            ("text", self.string_dtype(b"x" * max((len(row[7]) for row in rows), default=1))),
            ("baseline_start", "<f4"), ("baseline_end", "<f4"), ("area_start", "<f4"), ("area_end", "<f4"),
        ])
        dataset = group.create_dataset("annotations", data=np.array(rows, dtype=dtype))

        for index in indices:
            paths[index] = dataset.name

    def _raw_and_sections(self, group, spa, paths):
        raw = None

        for index, section in enumerate(spa.active_sections):
            if index in paths:
                continue

            raw = raw or self.group(group, "raw")
            key = getattr(section.type, "name", f"KEY_{int(section.type):02X}")
            dataset = self.raw(raw, f"{index:02d}_{key}", section.raw)
            dataset.attrs["block_offset"] = np.uint32(section.offset)
            dataset.attrs["block_length"] = np.uint32(section.length)
            paths[index] = dataset.name

        known = [s.type for s in spa.active_sections if isinstance(s.type, SECTION_TYPES)]
        members = sorted(set(known), key=int)
        rows = [
            (index, s.key & 0xFF, enum_text(s.type).encode(), s.reserved, s.offset, s.length,
             s.key_index, s.index_long, paths[index].encode())
            for index, s in enumerate(spa.active_sections)
        ]
        dtype = np.dtype([
            ("index", "<u2"), ("type", self.enum_dtype(SECTION_TYPES, members, "u1")),
            ("type_name", self.string_dtype(b"x" * max(len(row[2]) for row in rows))), ("reserved", "u1"),
            ("block_offset", "<u4"), ("block_length", "<u4"), ("key_index", "<u2"), ("index_long", "<i4"),
            ("path", self.string_dtype(b"x" * max(len(row[-1]) for row in rows))),
        ])
        group.create_dataset("sections", data=np.array(rows, dtype=dtype))


def _write_file(target, overwrite, fill):
    """Write through a temporary file, renamed into place on success."""
    h5py = _h5py()
    target = Path(target)

    if target.exists() and not overwrite:
        raise FileExistsError(f"{target} exists (use overwrite=True)")

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial")

    try:
        h5p, h5f = h5py.h5p, h5py.h5f
        fcpl = h5p.create(h5p.FILE_CREATE)
        fcpl.set_link_creation_order(h5p.CRT_ORDER_TRACKED | h5p.CRT_ORDER_INDEXED)
        fcpl.set_attr_creation_order(h5p.CRT_ORDER_TRACKED)
        fcpl.set_attr_phase_change(MAX_COMPACT_ATTRIBUTES, 0)
        fapl = h5p.create(h5p.FILE_ACCESS)
        fapl.set_libver_bounds(h5f.LIBVER_V110, h5f.LIBVER_LATEST)

        with h5py.File(h5f.create(str(partial).encode(), h5f.ACC_TRUNC, fcpl=fcpl, fapl=fapl)) as h5:
            fill(h5)
        os.replace(partial, target)
    finally:
        if partial.exists():
            partial.unlink()

    return target


def to_hdf5(spa, target, *, compression="gzip", level=None, axes=False, overwrite=False):
    """
    Write one SPA, group or series file (an SPAFile, SRSFile or a path) to the HDF5 file target.

    compression: "gzip" (default, readable by any HDF5), "zstd", "blosc2" or
    "lz4" (need hdf5plugin to write and read), or None.  level overrides the
    default level.  axes=True also stores the spectrum's x axis.  The SPA is
    checked first (SPAFile.check_sizes); a damaged file raises and nothing
    is written.  Returns the target path.
    """
    if isinstance(spa, (str, os.PathLike)):
        with SRSFile(spa) if is_srs(spa) else SPAFile(spa, mode="rb") as opened:
            return to_hdf5(opened, target, compression=compression, level=level, axes=axes, overwrite=overwrite)

    def fill(h5):
        writer = _Writer(h5, compression, level, axes)
        (writer.write_series if isinstance(spa, SRSFile) else writer.write)(h5, spa)

    return _write_file(target, overwrite, fill)


def to_hdf5_collection(paths, target, *, compression="gzip", level=None, axes=False, overwrite=False,
                       encoding=None):
    """
    Write several SPA files into one HDF5 file: each under /<file stem> (made
    unique with _2, _3, ...) with the complete single-file layout, its own
    metadata and settings; nothing is shared or merged between the files.
    Each subtree records source_name (the original file name) and
    source_path (relative to the inputs' common folder); /files lists
    group, source_name and source_path for all files, in input order.
    """
    paths = [Path(p).resolve() for p in paths]
    common = Path(os.path.commonpath(paths)) if paths else Path()
    if len(paths) == 1:
        common = paths[0].parent

    def fill(h5):
        writer = _Writer(h5, compression, level, axes)
        writer.attr(h5, "format", FORMAT)
        writer.attr(h5, "layout_version", np.uint16(LAYOUT_VERSION))
        writer.attr(h5, "collection", True)
        writer.attr(h5, "count", np.uint32(len(paths)))
        names, rows = {"files"}, []   # "files" is the index

        for path in paths:
            name, n = path.stem, 1
            while name in names:
                n += 1
                name = f"{path.stem}_{n}"
            names.add(name)
            rows.append((name, path, path.relative_to(common).as_posix()))

        # First the index: group name -> original file, in input order.
        if rows:
            encoded = [(name.encode(), path.name.encode(), relative.encode()) for name, path, relative in rows]
            widths = [max(len(row[i]) for row in encoded) for i in range(3)]
            dtype = np.dtype([(field, writer.string_dtype(b"x" * width))
                              for field, width in zip(("group", "source_name", "source_path"), widths)])
            h5.create_dataset("files", data=np.array(encoded, dtype=dtype))

        kwargs = {} if encoding is None else {"encoding": encoding}

        for name, path, relative in rows:
            if is_srs(path):
                with SRSFile(path, **kwargs) as srs:
                    writer.write_series(writer.group(h5, name), srs, source_path=relative)
                continue

            with SPAFile(path, mode="rb", **kwargs) as spa:
                writer.write(writer.group(h5, name), spa, source_path=relative)

    return _write_file(target, overwrite, fill)
