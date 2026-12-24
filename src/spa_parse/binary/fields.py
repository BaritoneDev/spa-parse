import codecs
import functools
import struct
from datetime import timedelta

from .errors import BinaryFormatError


# ============================================================================
# Fields
# ============================================================================

class Field:
    """
    A field at an explicit byte offset relative to its containing structure.
    """

    # Overlay fields (bit fields) may share bytes with other fields.
    overlay = False

    def __init__(self, offset):
        if offset < 0:
            raise ValueError("field offset cannot be negative")

        self.offset = offset

    @property
    def size(self):
        raise NotImplementedError

    @property
    def end(self):
        return self.offset + self.size

    def __get__(self, instance, owner=None):
        if instance is None:
            # Accessed through the class:
            # SPAHeader.datetime -> UInt32 field object
            return self

        if self._missing(instance):
            return None

        return self.read(
            instance._file,
            instance._offset,
        )

    def __set__(self, instance, value):
        if self._missing(instance):
            raise ValueError("this block ends before the field")

        self.write(
            instance._file,
            instance._offset,
            value,
        )

    def _missing(self, instance):
        limit = instance._partial_size

        return limit is not None and self.end > limit

    def read(self, file, base):
        raise NotImplementedError

    def write(self, file, base, value):
        raise NotImplementedError


class StructField(Field):
    """
    A field backed by Python's struct module.

    Subclasses only need to specify fmt.
    """

    fmt = None

    @property
    def size(self):
        return struct.calcsize(self.fmt)

    def read(self, file, base):
        return struct.unpack_from(
            self.fmt,
            file.mm,
            base + self.offset,
        )[0]

    def write(self, file, base, value):
        struct.pack_into(
            self.fmt,
            file.mm,
            base + self.offset,
            value,
        )


class UInt8(StructField):
    fmt = "<B"


class Int8(StructField):
    fmt = "<b"


class UInt16(StructField):
    fmt = "<H"


class Int16(StructField):
    fmt = "<h"


class UInt32(StructField):
    fmt = "<I"


class Int32(StructField):
    fmt = "<i"


class UInt64(StructField):
    fmt = "<Q"


class Int64(StructField):
    fmt = "<q"


class Float32(StructField):
    fmt = "<f"


class Float64(StructField):
    fmt = "<d"


class Bool16(StructField):
    """A Windows BOOL kept in 16 bits."""

    fmt = "<H"

    def read(self, file, base):
        return bool(super().read(file, base))

    def write(self, file, base, value):
        super().write(file, base, int(bool(value)))


class Array(Field):
    """count values of the struct format code, read as a tuple."""

    def __init__(self, offset, code, count):
        super().__init__(offset)

        self.code = code
        self.count = count
        self.fmt = f"<{count}{code}"

    @property
    def size(self):
        return struct.calcsize(self.fmt)

    def read(self, file, base):
        return struct.unpack_from(self.fmt, file.mm, base + self.offset)

    def write(self, file, base, value):
        struct.pack_into(self.fmt, file.mm, base + self.offset, *value)


class Bytes(Field):
    def __init__(self, offset, size):
        super().__init__(offset)

        if size < 0:
            raise ValueError("field size cannot be negative")

        self._size = size

    @property
    def size(self):
        return self._size

    def read(self, file, base):
        return file.read(
            base + self.offset,
            self.size,
        )

    def write(self, file, base, value):
        if len(value) != self.size:
            raise ValueError(
                f"expected {self.size} bytes, got {len(value)}"
            )

        file.write(
            base + self.offset,
            value,
        )


class BitField(Field):
    """
    width bits of the byte at offset, starting at bit shift (0 is the least
    significant bit).  A single bit reads as bool, wider fields as int.

    Bit fields overlay their byte: they may share it with each other and with
    a byte field covering the same range.
    """

    overlay = True

    def __init__(self, offset, shift=0, width=1):
        super().__init__(offset)

        if width < 1 or shift < 0 or shift + width > 8:
            raise ValueError("bit field must lie within one byte")

        self.shift = shift
        self.width = width
        self.mask = ((1 << width) - 1) << shift

    @property
    def size(self):
        return 1

    def read(self, file, base):
        value = (file.mm[base + self.offset] & self.mask) >> self.shift

        return bool(value) if self.width == 1 else value

    def write(self, file, base, value):
        value = int(value)

        if not 0 <= value < (1 << self.width):
            raise ValueError(f"{value} does not fit in {self.width} bits")

        position = base + self.offset
        byte = file.mm[position] & ~self.mask & 0xFF
        file.mm[position] = byte | (value << self.shift)


# ============================================================================
# Text
# ============================================================================

# Single-byte code pages leave a few byte values undefined (0x81, 0x8D, 0x8F,
# 0x90 and 0x9D in cp1252).  These are mapped to the code point with the same
# value and back, so text round-trips losslessly whatever the code page.

def _undefined_as_code_point(exc):
    if not isinstance(exc, UnicodeDecodeError):
        raise exc

    return "".join(map(chr, exc.object[exc.start:exc.end])), exc.end


_UNDEFINED_AS_CODE_POINT = "spa_parse.undefined_as_code_point"

codecs.register_error(_UNDEFINED_AS_CODE_POINT, _undefined_as_code_point)


@functools.lru_cache(maxsize=None)
def _undefined_bytes(encoding):
    undefined = set()

    for byte in range(0x100):
        try:
            bytes([byte]).decode(encoding)
        except UnicodeDecodeError:
            undefined.add(byte)

    return frozenset(undefined)


def decode_text(raw, encoding):
    """Decode bytes, keeping undefined bytes as same-valued code points."""
    return raw.decode(encoding, errors=_UNDEFINED_AS_CODE_POINT)


def encode_text(value, encoding):
    """
    Inverse of decode_text.

    A character that cannot be encoded is only written as its own value when
    that byte is undefined in the code page, so nothing is silently replaced
    by a different character.
    """
    try:
        return value.encode(encoding)
    except UnicodeEncodeError:
        pass

    undefined = _undefined_bytes(encoding)
    out = bytearray()

    for char in value:
        try:
            out += char.encode(encoding)
        except UnicodeEncodeError:
            if ord(char) not in undefined:
                raise
            out.append(ord(char))

    return bytes(out)


class FixedString(Bytes):
    """
    A NUL-padded string in a single-byte code page.

    With encoding=None the encoding of the file (BinaryFile.encoding) is used,
    since OMNIC writes text in the code page of the writing PC.
    """

    def __init__(
        self,
        offset,
        size,
        encoding=None,
        strip_null=True,
    ):
        super().__init__(offset, size)

        self.encoding = encoding
        self.strip_null = strip_null

    def _encoding(self, file):
        return self.encoding or file.encoding

    def read(self, file, base):
        raw = super().read(file, base)

        if self.strip_null:
            raw = raw.rstrip(b"\x00")

        return decode_text(raw, self._encoding(file))

    def write(self, file, base, value):
        raw = encode_text(value, self._encoding(file))

        if len(raw) > self.size:
            raise ValueError(
                f"string requires {len(raw)} bytes, "
                f"but field only has {self.size}"
            )

        raw = raw.ljust(self.size, b"\x00")

        super().write(file, base, raw)


class CString(FixedString):
    """
    A NUL-terminated string in a fixed-size buffer: reads stop at the first
    NUL, since OMNIC leaves stale bytes after it in reused buffers.  Writes
    pad with NULs, clearing those bytes.
    """

    def read(self, file, base):
        raw = Bytes.read(self, file, base)
        end = raw.find(b"\x00")

        if end >= 0:
            raw = raw[:end]

        return decode_text(raw, self._encoding(file))


class ConstString(CString):
    """
    A NUL-terminated string in a fixed-size buffer that must equal
    `expected`.  Bytes after the NUL are not compared.
    """

    def __init__(
        self,
        offset,
        size,
        expected,
        encoding=None,
    ):
        super().__init__(
            offset,
            size,
            encoding=encoding,
            strip_null=True,
        )
        self.expected = expected

    def read(self, file, base):
        value = super().read(file, base)

        if value != self.expected:
            raise BinaryFormatError(
                f"invalid constant at "
                f"0x{base + self.offset:X}: "
                f"expected {self.expected!r}, "
                f"got {value!r}"
            )

        return value

    def write(self, file, base, value=None):
        super().write(
            file,
            base,
            self.expected,
        )

class ConstBytes(Bytes):
    """
    A byte field which is validated when read.  Values in `also` are
    accepted too; writes always store `expected`.
    """

    def __init__(self, offset, expected, also=()):
        super().__init__(offset, len(expected))
        self.expected = bytes(expected)
        self.also = tuple(bytes(value) for value in also)

    def read(self, file, base):
        value = super().read(file, base)

        if value != self.expected and value not in self.also:
            raise BinaryFormatError(
                f"invalid constant at 0x{base + self.offset:X}: "
                f"expected {self.expected!r}, got {value!r}"
            )

        return value

    def write(self, file, base, value=None):
        super().write(file, base, self.expected)


# ============================================================================
# Enum fields
# ============================================================================

class EnumField(StructField):
    def __init__(self, offset, enum):
        super().__init__(offset)
        self.enum = enum

    def read(self, file, base):
        value = super().read(file, base)

        try:
            return self.enum(value)
        except ValueError:
            # Preserve unknown values so newer files remain readable.
            return value

    def write(self, file, base, value):
        if isinstance(value, self.enum):
            value = value.value

        super().write(file, base, value)


class Enum8(EnumField):
    fmt = "<B"


class Enum16(EnumField):
    fmt = "<H"


class EnumInt16(EnumField):
    fmt = "<h"


class Enum32(EnumField):
    fmt = "<I"


# ============================================================================
# Timestamp fields
# ============================================================================

class Timestamp32(StructField):
    fmt = "<I"

    def __init__(self, offset, epoch):
        super().__init__(offset)
        self.epoch = epoch

    def read(self, file, base):
        value = super().read(file, base)

        return self.epoch + timedelta(
            seconds=value,
        )

    def write(self, file, base, value):
        delta = value - self.epoch

        if delta.total_seconds() < 0:
            raise ValueError(
                "timestamp cannot be before epoch"
            )

        super().write(
            file,
            base,
            int(delta.total_seconds()),
        )
