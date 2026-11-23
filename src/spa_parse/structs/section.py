from ..binary import BinaryStruct, Enum8, Int32, SizeMismatchError, UInt8, UInt16, UInt32
from ..enums import SECTION_TYPES


# ============================================================================
# SPA section metadata
# ============================================================================

class SectionMeta(BinaryStruct):
    """
    The 16-byte entry in the SPA section table.

    Layout:

        0x00  UInt8   type (key)
        0x01  UInt8   reserved (variant-dependent; 0x01 for NEWER_LAYOUT_ZEROS)
        0x02  UInt32  block_offset
        0x06  UInt32  block_length
        0x0A  UInt16  key_index
        0x0C  Int32   index_long

    The block position and size are named block_offset/block_length so they
    do not shadow BinaryStruct.offset, the position of this entry itself.

    key_index numbers the records that share a key: 0 for the first, 1 for
    the second, ...  (all 2333 records in the 187 sample files; only
    EXPERIMENT_INFORMATION ever exceeds 0).  index_long is 0 in all samples.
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

    def __init__(
        self,
        file,
        meta_offset,
        spa=None,
    ):
        self.file = file
        # The owning SPAFile, used by payloads that need other sections
        # (the x axis of data arrays).
        self.spa = spa

        self.meta = SectionMeta(
            file,
            meta_offset,
            SectionMeta.SIZE,
        )

    @property
    def type(self):
        return self.meta.type

    @type.setter
    def type(self, value):
        self.meta.type = value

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

        payload = build_payload(
            SECTION_PAYLOADS,
            self.type,
            self.file,
            self.offset,
            self.length,
        )

        if hasattr(payload, "_bind") and self.spa is not None:
            payload._bind(self.spa, self.type)

        return payload

    def check_bounds(self):
        """The block the key record points to must lie inside the file."""
        if self.end > self.file.size:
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
            self.length,
        )

    @property
    def raw_view(self):
        """
        Zero-copy view into the mmap, valid until the file is closed.
        """
        self.check_bounds()

        return self.file.view(self.offset, self.length)

    def __repr__(self):
        return (
            f"Section("
            f"type={self.type!r}, "
            f"offset=0x{self.offset:X}, "
            f"length=0x{self.length:X}, "
            f"end=0x{self.end:X}"
            f")"
        )
