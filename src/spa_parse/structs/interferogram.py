from ..binary import BinaryStruct, Float32, UInt32


class InterferogramMeta(BinaryStruct):
    """
    SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM
    SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM
    and the METADATA_ sections of the child spectra

    Construct:
        IFG_Meta_s = Aligned(4, Struct(...))
    """

    ifg_points = UInt32(0x00)
    number_of_scans = UInt32(0x04)
    unknown = UInt32(0x08)
    points_ZPD_float = Float32(0x0C)
    points_ZPD_int = UInt32(0x10)
    laser_frequency = Float32(0x14)

    SIZE = 0x18

    # OMNIC accepts any shorter block; none is known.
    OLDER_SIZES = (0x04, 0x08, 0x0C, 0x10, 0x14)
