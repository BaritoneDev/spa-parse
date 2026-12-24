"""
User libraries: OMNIC's spectral library files (.lbd with the spectra, .lbt
with the texts).

Example::

    with Library("polymers.lbd") as library:
        print(library.title, len(library), library.fields)

        for entry in library:
            print(entry.name, entry.texts)
            x, y = entry.to_numpy()

Only libraries that users made themselves can be read.  Commercial libraries
are protected; they raise ProtectedLibraryError.
"""

import os
import struct
import sys
from array import array
from pathlib import Path

from ._optional import import_optional_dependency
from .binary import BinaryFile, BinaryFormatError, SizeMismatchError, decode_text
from .enums import UNIT_TYPES


class ProtectedLibraryError(BinaryFormatError):
    """The library is a commercial one."""


_COMMERCIAL_NAMES = ("THERMO", "NICOLET")

# First digit of a field's code -> bytes in the record (text and spectra apart).
_TEXT, _SPECTRUM = 1, 4
_SIZES = {2: 4, 3: 2, 5: 1, 6: 4}


class LibraryHeader:
    """
    The header of a library file: decimal numbers and texts in ASCII, padded
    with blanks, each ending in CR LF.
    """

    def __init__(self, file, start, count_at):
        self._file = file

        try:
            self.length = self._number(0x000)
            self.version = self._text(0x0FE)
            self.entries = self._number(0x116)
            self.fields = self._descriptors(count_at, start)
        except ValueError as exc:
            raise BinaryFormatError(f"{file.filepath} is not a library file ({exc})") from None

        if self.length not in (1024, 2794):
            raise BinaryFormatError(f"{file.filepath} is not a library file (header of {self.length} bytes)")

        self.company = self._text(0x008)
        self.copyright = self._text(0x05A)
        self.title = self._text(0x0AC)

        # Commercial libraries: marked as protected, or by their publisher.
        if file.read(0x3FF, 1) != b"\x00" or any(name in self.company.upper() for name in _COMMERCIAL_NAMES):
            raise ProtectedLibraryError(f"{file.filepath}: {self.title!r} is a protected commercial library")

        self.deleted_entries = self._number(0x3EC)

    def _raw(self, offset):
        return self._file.read(offset, 82).split(b"\r\n")[0]

    def _text(self, offset):
        return decode_text(self._raw(offset), self._file.encoding).strip(" \x00")

    def _number(self, offset):
        return int(self._raw(offset))

    def _float(self, offset):
        return float(self._raw(offset))

    def _descriptors(self, count_at, start):
        """[(code, name)] of the fields of a record."""
        lines = self._file.read(start, 1024 - start).split(b"\r\n")
        fields = []

        for i in range(self._number(count_at)):
            fields.append((int(lines[2 * i]), decode_text(lines[2 * i + 1], self._file.encoding).strip()))

        return fields


class _SpectraHeader(LibraryHeader):
    """The header of the .lbd file."""

    def __init__(self, file):
        super().__init__(file, 0x1A8, 0x1A2)

        self.record_size = self._number(0x122)
        self.x_unit = self._unit(0x13E)
        self.y_unit = self._unit(0x146)
        self.bits = self._number(0x14E)
        self.value_size = self._number(0x156)
        self.points = self._number(0x15E)
        self.x_first = self._float(0x166)
        self.x_last = self._float(0x172)

    def _unit(self, offset):
        value = self._number(offset)

        try:
            return UNIT_TYPES(value)
        except ValueError:
            return value


class LibraryEntry:
    """
    One spectrum of a library.

    texts   {field name: text}; name is the compound name
    x       ascending, evenly spaced
    y       float values.  8- and 16-bit libraries hold spectra normalised to
            0...1 (Library.is_normalized): the original scale is lost.
    """

    def __init__(self, library, index):
        self.library = library
        self.index = index
        self._offset = library.header.length + index * library.header.record_size

    def _field(self, code, fmt):
        offset = self.library._offsets.get(code)

        if offset is None:
            return None

        return struct.unpack_from(fmt, self.library.file.mm, self._offset + offset)[0]

    @property
    def is_deleted(self):
        """Deleted in OMNIC, but not yet removed from the file."""
        return bool(self._field(512, "<B"))

    @property
    def search_norm(self):
        """The number OMNIC stores for its searches ("Pre-calc value")."""
        return self._field(213, "<f")

    @property
    def texts(self):
        pointer = self.library._offsets.get(609)

        if pointer is None or self.library.text_file is None:
            return {}

        return self.library._read_texts(_pointer(self.library.file.read(self._offset + pointer, 4)))

    @property
    def name(self):
        return next(iter(self.texts.values()), "")

    @property
    def y(self):
        header = self.library.header
        raw = self.library.file.read(self._offset + self.library._offsets[400], header.points * header.value_size)
        values = array({1: "B", 2: "H", 4: "f"}[header.value_size])
        values.frombytes(raw)

        if sys.byteorder == "big":
            values.byteswap()

        if header.value_size == 4:
            return values

        scale = (1 << header.bits) - 1
        return array("f", (value / scale for value in values))

    @property
    def x(self):
        return self.library.x

    def to_numpy(self):
        """(x, y) as numpy arrays."""
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.asarray(self.x), np.asarray(self.y)

    def __repr__(self):
        return f"<LibraryEntry {self.index} {self.name!r}>"


def _pointer(raw):
    # A uint32 with its middle bytes swapped.
    return raw[0] | raw[2] << 8 | raw[1] << 16 | raw[3] << 24


class Library:
    """
    A user library: a sequence of LibraryEntry.

    path is the .lbd or the .lbt file; the other one is looked for next to it.
    Without a .lbt the entries have no texts.  Read-only.
    """

    def __init__(self, path, encoding=BinaryFile.DEFAULT_ENCODING):
        path = Path(os.path.abspath(os.fspath(path)))
        self.filepath = str(path)
        self.file = self.text_file = None

        spectra, texts = self._partner(path, ".lbd"), self._partner(path, ".lbt")

        if spectra is None:
            raise FileNotFoundError(f"no .lbd file next to {path}")

        try:
            self.file = BinaryFile(spectra, mode="rb", encoding=encoding)
            self.header = _SpectraHeader(self.file)

            if texts is not None:
                self.text_file = BinaryFile(texts, mode="rb", encoding=encoding)
                self.text_header = LibraryHeader(self.text_file, 0x270, 0x26A)

            self._offsets = self._layout()
        except Exception:
            self.close()
            raise

    @staticmethod
    def _partner(path, suffix):
        if path.suffix.lower() == suffix:
            return path

        # OMNIC writes the suffix in either case.
        for candidate in path.parent.glob("*"):
            if candidate.stem == path.stem and candidate.suffix.lower() == suffix:
                return candidate

        return None

    def _layout(self):
        """Field code -> offset in a record of the .lbd file."""
        header, offsets, position = self.header, {}, 0

        for code, name in header.fields:
            kind = code // 100

            if kind == _TEXT:                         # the padding, last
                break

            offsets.setdefault(code, position)
            position += header.points * header.value_size if kind == _SPECTRUM else _SIZES[kind]

        if 400 not in offsets or header.value_size not in (1, 2, 4) or position > header.record_size:
            raise BinaryFormatError(f"{self.file.filepath}: unknown record layout")

        size = header.length + (header.entries + header.deleted_entries) * header.record_size

        if size > self.file.size:
            raise SizeMismatchError(f"{self.file.filepath}: {self.file.size} bytes, its header needs {size}")

        return offsets

    def _read_texts(self, offset):
        file = self.text_file
        end = offset + 2 + int.from_bytes(file.read(offset, 2), "little")
        position, texts = offset + 2, {}

        for code, name in self.text_header.fields:
            kind = code // 100

            if kind != _TEXT:
                position += _SIZES.get(kind, 0)
                continue

            length = int.from_bytes(file.read(position, 1), "little")

            if position + 1 + length > min(end, file.size):
                raise SizeMismatchError(f"{file.filepath}: text field {name!r} runs past its record")

            texts[name] = decode_text(file.read(position + 1, length), file.encoding).strip(" \x00")
            position += 1 + length

        return texts

    @property
    def title(self):
        return self.header.title

    @property
    def fields(self):
        """The names of the text fields."""
        return [] if self.text_file is None else [name for code, name in self.text_header.fields if code // 100 == _TEXT]

    @property
    def x(self):
        """array('d') x axis of all spectra, ascending."""
        first, last, n = self.header.x_first, self.header.x_last, self.header.points
        step = (last - first) / (n - 1) if n > 1 else 0.0

        return array("d", (first + i * step for i in range(n)))

    @property
    def x_unit(self):
        return self.header.x_unit

    @property
    def y_unit(self):
        return self.header.y_unit

    @property
    def is_normalized(self):
        """Whether the spectra are scaled to 0...1 (8- and 16-bit libraries)."""
        return self.header.value_size != 4

    def __len__(self):
        """The number of records, deleted ones included (LibraryEntry.is_deleted)."""
        return self.header.entries + self.header.deleted_entries

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [LibraryEntry(self, i) for i in range(*index.indices(len(self)))]

        if not -len(self) <= index < len(self):
            raise IndexError(index)

        return LibraryEntry(self, index % len(self))

    def to_numpy(self):
        """(x, spectra): the axis and a float32 array of shape (entries, points)."""
        np = import_optional_dependency("numpy", "Required for to_numpy().")
        return np.asarray(self.x), np.array([entry.y for entry in self], dtype="f4").reshape(len(self), -1)

    def close(self):
        for file in (self.file, self.text_file):
            if file is not None:
                file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def __repr__(self):
        return f"<Library {self.title!r}, {len(self)} spectra>"
