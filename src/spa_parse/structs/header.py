from ..binary import (
    BinaryStruct,
    ConstBytes,
    ConstString,
    CString,
    Timestamp32,
    UInt16,
    UInt32,
)
from ..constants import OMNIC_EPOCH, SPA_MAGIC, SRS_MAGIC


SRS_SIGNATURE_FIELD = ConstString(0x000, 30, SRS_MAGIC)


class SPAHeader(BinaryStruct):
    """
    First 0x130 bytes of an SPA file.

    The original Construct definition is:

        magic                 30
        title                256
        constant               2
        file_type              2
        version                2
        unknown                2
        number_of_sections     2
        datetime               4
        extended_time          4

    Total = 304 = 0x130 bytes.
    """

    SIZE = 0x130

    # Compared up to its NUL, as OMNIC does: it leaves the remaining bytes
    # unwritten, and they hold leftover memory in some experiment files.
    magic = ConstString(
        0x000,
        30,
        SPA_MAGIC,
    )

    # Experiment files can have leftover memory after the NUL.
    title = CString(
        0x01E,
        256,
    )

    # 1A 00 (Ctrl-Z) in all spectra but some older (header version 521)
    # demo spectra shipped with OMNIC, which have 00 00.
    marker = ConstBytes(
        0x11E,
        b"\x1A\x00",
        also=(b"\x00\x00",),
    )

    file_type = UInt16(0x120)                         # FILE_TYPES; SPAFile.kind

    version = UInt16(0x122)                           # OMNIC HeaderVersion

    # Key-table capacity in blocks of 16 records: the first block starts at
    # 0x130 + 256 * key_table_blocks in every SPA (1 in all but one library
    # file, which has 3 and 48 slots) and SPG sample (2-38).
    key_table_blocks = UInt16(0x124)

    number_of_sections = UInt16(0x126)

    # The acquisition time of ordinary spectra, in UTC (the history text of
    # one sample series shows the same moment 8 hours earlier, US Pacific
    # time).  OMNIC stores the start second plus the elapsed collection
    # time.  Library/retrieved files can store a counter here
    # instead.  uint32 overflows on 2036-02-06.
    datetime = Timestamp32(0x128, OMNIC_EPOCH)

    # Hundredths of a second of datetime: OMNIC sets datetime =
    # start + elapsed_ms // 1000 and this = (elapsed_ms % 1000) // 10, with
    # the start in whole seconds.  So it repeats across collections with the
    # same settings, which take the same time.  Step-scan and single-scan
    # collections store the start time and 0 here.
    extended_time_raw = UInt32(0x12C)

    # OMNIC reads extended_time only from header version 521 (0x209) on;
    # older spectra hold small values there (0x29, 0x46-0x48, 0x5E) that it
    # ignores.

    @property
    def extended_time(self):
        """
        extended_time_raw, or None in files older than header version 521
        whose value OMNIC ignores (0 is returned as 0).
        """
        value = self.extended_time_raw

        if self.version < 521 and value:
            return None

        return value

    @extended_time.setter
    def extended_time(self, value):
        self.extended_time_raw = value
