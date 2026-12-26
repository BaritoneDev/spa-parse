from ..binary import BinaryStruct, FixedString


class CustomInfoBoxes(BinaryStruct):
    """
    SECTION_TYPES.CUSTOM_INFO_1_2 (728 bytes in all samples)

    Two free-text boxes of 64 bytes of text in the file's code page each,
    followed by four 150-byte custom axis labels.  The label names and
    their order follow OMNIC's spectrum parameter list (CustomInfo1, CustomInfo2, CustomXAxis, CustomYAxis,
    CustomXAxisAbbrev, CustomYAxisAbbrev).  Only CustomYAxis is seen in the
    samples: "Raman Intensity" at +278 in the Raman files.
    """

    custom_info_1 = FixedString(0x00, 64)
    custom_info_2 = FixedString(0x40, 64)
    custom_x_axis = FixedString(0x080, 150)
    custom_y_axis = FixedString(0x116, 150)
    custom_x_axis_abbrev = FixedString(0x1AC, 150)
    custom_y_axis_abbrev = FixedString(0x242, 150)

    SIZE = 0x2D8

    # Without the axis labels: OMNIC reads this version, no sample has it.
    OLDER_SIZES = (0x80,)
