from ..binary import BinaryStruct, CString, Timestamp32, UInt32
from ..constants import OMNIC_EPOCH


class MemberTitle(BinaryStruct):
    """
    SECTION_TYPES.MEMBER_TITLE: what the file header holds for a single
    spectrum (title and collection time), per member of a group.
    """

    SIZE = 0x108

    title = CString(0x000, 256)

    datetime = Timestamp32(0x100, OMNIC_EPOCH)

    # As SPAHeader.extended_time_raw.
    extended_time_raw = UInt32(0x104)


class MemberTitleShort(BinaryStruct):
    """The older layout, in some of OMNIC's experiment files: the title only."""

    SIZE = 0x100

    title = CString(0x000, 256)
