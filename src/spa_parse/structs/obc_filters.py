from ..binary import StructField
from ..enums import OBC_HPF_TYPES, OBC_LPF_TYPES


# =============================================================================
# OBC FILTERS
# =============================================================================
#
# IMPORTANT:
#
# OBCFILTERS is NOT a conventional FlagsEnum.
#
# It is a packed value containing four independent 2-bit selectors:
#
#   bits 0-1 : A low-pass filter
#   bits 2-3 : A high-pass filter
#   bits 4-5 : B low-pass filter
#   bits 6-7 : B high-pass filter
#
# The upper byte (bits 8-15) is currently not assigned here.
#
# This is therefore represented as four IntEnums plus a small packing/unpacking
# class.  This gives unambiguous reading and also provides a safe mechanism for
# writing the value back to the SPA file.
#
# Do NOT convert the four filter fields into IntFlag values.  The class below
# preserves the unknown upper byte so that a read-modify-write operation does
# not accidentally destroy information that is not yet understood.
#


class OBCFILTERS:
    """
    Packed OBC filter configuration.

    On disk, the low byte is interpreted as four 2-bit fields:

        bits 0-1   A LPF
        bits 2-3   A HPF
        bits 4-5   B LPF
        bits 6-7   B HPF

    Bits 8-15 are preserved as raw/reserved bits.

    Examples
    --------
    Reading:

        filters = OBCFILTERS.from_int(raw)

        filters.a_lpf
        filters.a_hpf
        filters.b_lpf
        filters.b_hpf

    Writing:

        raw = OBCFILTERS(
            a_lpf=OBC_LPF_TYPES.KHZ_50,
            a_hpf=OBC_HPF_TYPES.HZ_10,
            b_lpf=OBC_LPF_TYPES.KHZ_20,
            b_hpf=OBC_HPF_TYPES.HZ_200,
        ).to_int()

    """

    # Masks for the four 2-bit fields.
    A_LPF_MASK = 0x03
    A_HPF_MASK = 0x0C
    B_LPF_MASK = 0x30
    B_HPF_MASK = 0xC0

    # Bits outside the four defined fields.
    DEFINED_MASK = 0x00FF
    RESERVED_MASK = 0xFF00

    def __init__(
        self,
        a_lpf=OBC_LPF_TYPES.KHZ_11,
        a_hpf=OBC_HPF_TYPES.HZ_1,
        b_lpf=OBC_LPF_TYPES.KHZ_11,
        b_hpf=OBC_HPF_TYPES.HZ_1,
        reserved=0x0000,
    ):
        self.a_lpf = OBC_LPF_TYPES(a_lpf)
        self.a_hpf = OBC_HPF_TYPES(a_hpf)
        self.b_lpf = OBC_LPF_TYPES(b_lpf)
        self.b_hpf = OBC_HPF_TYPES(b_hpf)

        # Preserve the currently unknown/reserved upper byte when rewriting.
        self.reserved = reserved & self.RESERVED_MASK

    @classmethod
    def from_int(cls, value: int):
        """
        Decode the 16-bit on-disk value.
        """

        value &= 0xFFFF

        return cls(
            a_lpf=(value >> 0) & 0x03,
            a_hpf=(value >> 2) & 0x03,
            b_lpf=(value >> 4) & 0x03,
            b_hpf=(value >> 6) & 0x03,
            reserved=value & cls.RESERVED_MASK,
        )

    def to_int(self) -> int:
        """
        Encode the filter configuration into the 16-bit on-disk value.
        """

        value = self.reserved & self.RESERVED_MASK

        value |= (int(self.a_lpf) & 0x03) << 0
        value |= (int(self.a_hpf) & 0x03) << 2
        value |= (int(self.b_lpf) & 0x03) << 4
        value |= (int(self.b_hpf) & 0x03) << 6

        return value & 0xFFFF

    @classmethod
    def read(cls, stream):
        """
        Read a little-endian uint16 from a binary stream and decode it.
        """

        raw = int.from_bytes(stream.read(2), "little")
        return cls.from_int(raw)

    def write(self, stream):
        """
        Encode and write the configuration as a little-endian uint16.
        """

        stream.write(self.to_int().to_bytes(2, "little"))

    def __int__(self):
        return self.to_int()

    def __index__(self):
        return self.to_int()

    def __repr__(self):
        return (
            f"OBCFILTERS("
            f"a_lpf={self.a_lpf.name}, "
            f"a_hpf={self.a_hpf.name}, "
            f"b_lpf={self.b_lpf.name}, "
            f"b_hpf={self.b_hpf.name}, "
            f"reserved=0x{self.reserved:04X}"
            f")"
        )


class OBCFiltersField(StructField):
    """
    A uint16 field read as OBCFILTERS and written from OBCFILTERS or int.
    """

    fmt = "<H"

    def read(self, file, base):
        return OBCFILTERS.from_int(super().read(file, base))

    def write(self, file, base, value):
        super().write(file, base, int(value))
