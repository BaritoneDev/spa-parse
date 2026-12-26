from ..binary import BinaryStruct, Int32, UInt32


class RatioState(BinaryStruct):
    """
    SECTION_TYPES.NEWER_LAYOUT_ZEROS: three numbers and 116 unused bytes, all 0
    in almost every sample.  OMNIC ratios the spectrum itself; nothing here
    has to be applied to the stored values.
    """

    # 1-16: how the ratio was made; from 1000 on it is not repeated when OMNIC
    # reprocesses the file.  100: SPLIT_SECOND_HALF is the reference
    # spectrum of a quantification; 101: CHILD_11 is there too.
    ratio_mode = UInt32(0x00)
    # TQ Analyst sets it to 1 in some spectra it recalculates.
    unknown = UInt32(0x04)
    # Meant to keep a ratio of beams with opposite signs positive: newer OMNIC
    # versions use 1 and 2, but never write them.  -1 in one sample.
    sign_marker = Int32(0x08)

    SIZE = 0x80
