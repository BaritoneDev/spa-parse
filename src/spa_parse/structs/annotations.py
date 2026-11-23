import struct

from ..binary import BinaryFormatError, BinaryStruct, Enum16, Float32, SizeMismatchError, UInt16, UInt32, decode_text, encode_text
from ..enums import ANNOTATION_FLAGS, ANNOTATION_TYPES


class _AnnotationRecord(BinaryStruct):
    """
    One annotation: a fixed header, a NUL-terminated text and up to four
    optional floats, packed without alignment.

    type      ANNOTATION_TYPES; the same uint16 read as ANNOTATION_FLAGS
              gives .flags, which decide the optional floats:
                  BASELINE         baseline_start, baseline_end
                  AREA or CURSOR   area_start, area_end
              (None when absent)
    x         annotated position on the x axis
    x_label, y_label
              position of the label
    text      decoded with the file's encoding; writes must keep the
              encoded length, since later records would move

    Numeric fields can be written in place.  Changing type changes the
    record layout and is not checked.
    """

    _TEXT = None  # offset of the text

    def _size(self):
        return self._extras_offset() + 4 * len(self._extras())

    SIZE = _size

    @property
    def flags(self):
        return ANNOTATION_FLAGS(int(self.type))

    def _text_end(self):
        start = self._offset + self._TEXT
        end = self._file.mm.find(b"\x00", start, self._offset + self.available_size)

        if end < 0:
            raise BinaryFormatError(f"{type(self).__name__}: text has no NUL terminator")

        return end

    def _extras_offset(self):
        return self._text_end() + 1 - self._offset

    def _extras(self):
        flags = self.flags
        names = []

        if flags & ANNOTATION_FLAGS.BASELINE:
            names += ["baseline_start", "baseline_end"]
        if flags & (ANNOTATION_FLAGS.AREA | ANNOTATION_FLAGS.CURSOR):
            names += ["area_start", "area_end"]

        return names

    def _extra(self, name):
        names = self._extras()

        if name not in names:
            return None

        offset = self._offset + self._extras_offset() + 4 * names.index(name)
        return struct.unpack_from("<f", self._file.mm, offset)[0]

    @property
    def text(self):
        start = self._offset + self._TEXT
        return decode_text(self._file.read(start, self._text_end() - start), self._file.encoding)

    @text.setter
    def text(self, value):
        start = self._offset + self._TEXT
        raw = encode_text(value, self._file.encoding)

        if len(raw) != self._text_end() - start or b"\x00" in raw:
            raise ValueError("annotation text can only be replaced by text of the same encoded length")

        self._file.write(start, raw)

    baseline_start = property(lambda self: self._extra("baseline_start"))
    baseline_end = property(lambda self: self._extra("baseline_end"))
    area_start = property(lambda self: self._extra("area_start"))
    area_end = property(lambda self: self._extra("area_end"))

    def __repr__(self):
        extras = "".join(f", {name}={self._extra(name)!r}" for name in self._extras())
        return (
            f"{type(self).__name__}(type={self.type!r}, x={self.x!r}, "
            f"x_label={self.x_label!r}, y_label={self.y_label!r}, text={self.text!r}{extras})"
        )


class BasicAnnotation(_AnnotationRecord):
    """A BASIC_ANNOTATIONS record (no length prefix)."""

    type = Enum16(0x00, ANNOTATION_TYPES)
    x = Float32(0x02)
    x_label = Float32(0x06)
    y_label = Float32(0x0A)

    _TEXT = 0x0E


class Annotation(_AnnotationRecord):
    """An ANNOTATIONS record: length (counting itself) precedes the type."""

    length = UInt16(0x00)
    type = Enum16(0x02, ANNOTATION_TYPES)
    x = Float32(0x04)
    x_label = Float32(0x08)
    y_label = Float32(0x0C)

    _TEXT = 0x10


class _AnnotationList(BinaryStruct):
    """
    A count followed by packed records, NUL-padded to the section length.

    Behaves as a read-only sequence of records (len, index, iterate);
    .records gives them as a list.  A record that runs past the section
    raises BinaryFormatError; an Annotation whose length field differs
    from its layout raises SizeMismatchError, as do non-NUL bytes after
    the last record.
    """

    RECORD = None

    # OMNIC preallocates the section; the rest after the records is NUL.
    TRAILING = "zero"

    count = UInt32(0x00)

    def _size(self):
        return self._records_end()

    SIZE = _size

    def _walk(self):
        offset = self._offset + 4
        end = self._offset + self.available_size

        for index in range(self.count):
            if offset >= end:
                raise BinaryFormatError(
                    f"{type(self).__name__}: record {index} of {self.count} starts past the section"
                )

            record = self.RECORD(self._file, offset, end - offset)
            size = record.size

            if offset + size > end:
                raise BinaryFormatError(
                    f"{type(self).__name__}: record {index} runs past the section"
                )

            stated = getattr(record, "length", size)

            if stated != size:
                raise SizeMismatchError(
                    f"{type(self).__name__}: record {index} states {stated} bytes, "
                    f"its layout gives {size}"
                )

            yield record
            offset += size

    def _records_end(self):
        end = self._offset + 4

        for record in self._walk():
            end = record.offset + record.size

        return end - self._offset

    @property
    def records(self):
        return list(self._walk())

    def __len__(self):
        return self.count

    def __iter__(self):
        return self._walk()

    def __getitem__(self, index):
        return self.records[index]

    def __repr__(self):
        return f"{type(self).__name__}(count={self.count})"


class BasicAnnotations(_AnnotationList):
    """
    SECTION_TYPES.BASIC_ANNOTATIONS: peak labels (types REGION and CURSOR
    only, 3399 records in 870 samples).
    """

    RECORD = BasicAnnotation


class Annotations(_AnnotationList):
    """
    SECTION_TYPES.ANNOTATIONS: labels with a length prefix, including area
    and height measurements with their baseline and range.
    """

    RECORD = Annotation
