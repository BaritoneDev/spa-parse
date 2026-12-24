"""
Generic, format-agnostic machinery for describing binary layouts at explicit
byte offsets on top of a memory-mapped file.
"""

from .errors import BinaryFormatError, FieldOverlapError, SizeMismatchError
from .file import BinaryFile
from .fields import (
    Field,
    StructField,
    UInt8,
    Int8,
    UInt16,
    Int16,
    UInt32,
    Int32,
    UInt64,
    Int64,
    Float32,
    Float64,
    Bool16,
    Array,
    Bytes,
    BitField,
    FixedString,
    CString,
    ConstString,
    ConstBytes,
    EnumField,
    Enum8,
    Enum16,
    EnumInt16,
    Enum32,
    Timestamp32,
    decode_text,
    encode_text,
)
from .structure import BinaryStructMeta, BinaryStruct
