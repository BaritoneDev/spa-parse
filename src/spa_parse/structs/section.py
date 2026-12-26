import struct
from enum import IntEnum

from ..binary import BinaryStruct, Enum8, Int32, SizeMismatchError, UInt8, UInt16, UInt32
from ..enums import FILE_TYPES, SECTION_TYPES, section_key, section_type_of
from .configuration import MenuItem, Signature, SignatureText, ToolbarState, WheelRecord, toolbar_struct

# Object class of the blocks with a filter wheel's position.
WHEEL_CLASS = 0x40


# ============================================================================
# SPA section metadata
# ============================================================================

class SectionMeta(BinaryStruct):
    """
    The 16-byte entry in the SPA section table.

    Layout:

        0x00  UInt8   type (low byte of the key)
        0x01  UInt8   reserved (high byte of the key: 0, or 1 for
                      EXTENDED_SECTION_TYPES)
        0x02  UInt32  block_offset
        0x06  UInt32  block_length
        0x0A  UInt16  key_index
        0x0C  Int32   index_long

    The block position and size are named block_offset/block_length so they
    do not shadow BinaryStruct.offset, the position of this entry itself.

    key_index numbers the records that share a key: 0 for the first, 1 for
    the second, ...  (all 2333 records in the 187 sample files; only
    EXPERIMENT_INFORMATION ever exceeds 0).  index_long is 0 in all spectra.

    In group files key_index is the number of the member, and index_long
    counts its EXPERIMENT_INFORMATION blocks.  OMNIC's own files store the
    class of the owning object in the high word of index_long and an
    instance number in the low word (Section.owner_class).
    """

    SIZE = 16

    type = Enum8(
        0x00,
        SECTION_TYPES,
    )

    reserved = UInt8(0x01)

    block_offset = UInt32(0x02)

    block_length = UInt32(0x06)

    key_index = UInt16(0x0A)

    index_long = Int32(0x0C)


# ============================================================================
# Section
# ============================================================================

class Section:
    """
    A section-table entry plus its lazily accessed payload.

    No section payload is read until .payload or .raw is requested.
    """

    # The key-table entry; series files have a longer one.
    META = SectionMeta

    # Section type -> payload struct; None: SECTION_PAYLOADS.
    PAYLOADS = None

    def __init__(
        self,
        file,
        meta_offset,
        spa=None,
        index=None,
    ):
        self.file = file
        # The owning SPAFile, used by payloads that need other sections
        # (the x axis of data arrays).
        self.spa = spa
        # Where such payloads look for them: the file, or in a group file the
        # GroupMember the section belongs to.
        self.container = spa
        # Position in the key table.
        self.index = index

        self.meta = self.META(
            file,
            meta_offset,
            self.META.SIZE,
        )

    @property
    def key(self):
        """The uint16 key of this entry (SectionMeta.type and .reserved)."""
        return int(self.meta.type) | self.meta.reserved << 8

    @key.setter
    def key(self, value):
        self.meta.type = value & 0xFF
        self.meta.reserved = value >> 8

    @property
    def type(self):
        """
        The SECTION_TYPES member with this key, or the uint16 key itself.
        """
        return section_type_of(self.key)

    @type.setter
    def type(self, value):
        self.key = section_key(value)

    @property
    def owner_class(self):
        """
        High word of index_long: the class ID (INFO_TYPES numbering) of the
        object the block belongs to in OMNIC's own files; 0 in spectra.
        """
        return self.meta.index_long >> 16 & 0xFFFF

    @property
    def owner_instance(self):
        """
        Low word of index_long: 0 in spectra; in group files it counts the
        member's EXPERIMENT_INFORMATION blocks.
        """
        return self.meta.index_long & 0xFFFF

    @property
    def strict(self):
        """Whether the exact size rules of spectra apply (SPAFile.strict_sizes)."""
        return self.spa is None or self.spa.strict_sizes

    @property
    def is_free(self):
        """
        A slot OMNIC freed when it rewrote a block, holding the old block
        (key 1 in OMNIC's own files).  No spectrum has key 1.
        """
        return not self.strict and self.key == SECTION_TYPES.LIBRARY_GRID_SLOT

    @property
    def reserved(self):
        return self.meta.reserved

    @reserved.setter
    def reserved(self, value):
        self.meta.reserved = value

    @property
    def offset(self):
        return self.meta.block_offset

    @offset.setter
    def offset(self, value):
        self.meta.block_offset = value

    @property
    def length(self):
        return self.meta.block_length

    @length.setter
    def length(self, value):
        self.meta.block_length = value

    @property
    def key_index(self):
        return self.meta.key_index

    @key_index.setter
    def key_index(self, value):
        self.meta.key_index = value

    @property
    def index_long(self):
        return self.meta.index_long

    @index_long.setter
    def index_long(self, value):
        self.meta.index_long = value

    @property
    def end(self):
        return self.offset + self.length

    @property
    def payload(self):
        """
        The typed payload struct, or None if this section type is not
        ported yet (use .raw).

        A new struct is built on every access; structs are views on the
        mmap, so this is cheap and follows edits of .type.
        """
        from .payloads import SECTION_PAYLOADS, build_payload

        self.check_bounds()

        if self.type == SECTION_TYPES.EXPERIMENT_INFORMATION and not self._has_info_header():
            if self.owner_class == WHEEL_CLASS:
                return self._build(WheelRecord)

            return self._owned_info()

        cls = self._native_struct()

        if cls is not None:
            return self._build(cls)

        # A key outside the enums is a plain int, which would equal the member
        # with the same low byte (0x7B of a quant method, METADATA_CHILD_2).
        if not isinstance(self.type, IntEnum):
            return None

        payload = build_payload(
            self.PAYLOADS or SECTION_PAYLOADS,
            self.type,
            self.file,
            self.offset,
            self.available_length,
            strict=self.strict,
        )

        if hasattr(payload, "_bind") and self.container is not None:
            payload._bind(self.container, self.type)

        return payload

    def _owned_info(self):
        from .experiment_info import OwnedExperimentInfo
        from .parameter_sets import PARAMETER_SETS

        info_type, info_length = struct.unpack("<HI", self.file.read(self.offset, 6).ljust(6, b"\x00"))

        if self.owner_class not in PARAMETER_SETS or info_type or not info_length:
            return None

        info = OwnedExperimentInfo(self.file, self.offset, self.available_length, self.owner_class)
        info.check_size()
        return info

    def _build(self, cls):
        payload = cls(self.file, self.offset, self.available_length)

        if self.available_length < cls.minimum_size():
            raise SizeMismatchError(f"{cls.__name__}: {self.available_length}-byte block")

        payload.check_size()
        return payload

    def _native_struct(self):
        # Keys with their own meaning in one kind of OMNIC's files.
        kind = getattr(self.spa, "kind", None)

        if kind == FILE_TYPES.CONFIGURATION:
            if self.key == 0xA2:
                return toolbar_struct(int.from_bytes(self.file.read(self.offset, 2), "little"))

            return {0xA1: MenuItem, 0xAD: ToolbarState}.get(self.key)

        if kind in (FILE_TYPES.QUANT_METHOD, FILE_TYPES.REPORT):
            return {0xC7: Signature, 0xD6: SignatureText}.get(self.key)

        return None

    def _has_info_header(self):
        # Blocks of class 0x40 in experiment files have no info header, and in
        # a few of class 0x38 its type is 0; the others repeat their class.
        return self.owner_class in (0, int.from_bytes(self.file.read(self.offset, 2), "little"))

    @property
    def available_length(self):
        """
        length, less what lies past the end of the file.  Only OMNIC's own
        files can lack bytes there: the unwritten tail of their last block.
        """
        return max(min(self.length, self.file.size - self.offset), 0)

    def check_bounds(self):
        """
        The block the key record points to must lie inside the file.  In
        OMNIC's own files it is enough that it starts there.
        """
        end = self.end if self.strict else self.offset

        if end > self.file.size:
            raise SizeMismatchError(
                f"{self.type!r}: block [0x{self.offset:X}, 0x{self.end:X}) "
                f"runs past the end of the {self.file.size}-byte file"
            )

    @property
    def raw(self):
        """
        Return the section payload.

        This is a bytes copy. Use raw_view for a zero-copy mmap view.
        """
        self.check_bounds()

        return self.file.read(
            self.offset,
            self.available_length,
        )

    @property
    def raw_view(self):
        """
        Zero-copy view into the mmap, valid until the file is closed.
        """
        self.check_bounds()

        return self.file.view(self.offset, self.available_length)

    def __repr__(self):
        return (
            f"Section("
            f"type={self.type!r}, "
            f"offset=0x{self.offset:X}, "
            f"length=0x{self.length:X}, "
            f"end=0x{self.end:X}"
            f")"
        )
