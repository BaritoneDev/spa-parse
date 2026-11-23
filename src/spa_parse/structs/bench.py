from ..binary import BinaryStruct, Enum32, Float32, UInt32
from ..enums import (
    BEAMSPLITTER_TYPES,
    BENCH_FEATURES,
    BENCH_TYPES,
    DETECTOR_TYPES,
    SOURCE_TYPES,
)

# Bits the bench driver sets on every query; a smart accessory's ID is far
# below the smallest value with all of them (0x340020).
_DRIVER_FEATURES = (
    BENCH_FEATURES.AUTOTUNE | BENCH_FEATURES.BENCH_READY
    | BENCH_FEATURES.HPF_SELECTABLE | BENCH_FEATURES.LPF_SELECTABLE
)


class BenchOptics(BinaryStruct):
    """
    SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS

    Construct:
        BenchOptics = Aligned(4, Struct(...))
    """

    # OMNIC translates the stored detector and beamsplitter codes to its own
    # IDs when reading; the enums hold the
    # stored codes.
    bench = Enum32(0x00, BENCH_TYPES)
    detector = Enum32(0x04, DETECTOR_TYPES)
    beamsplitter = Enum32(0x08, BEAMSPLITTER_TYPES)
    source = Enum32(0x0C, SOURCE_TYPES)

    ADC_bits = UInt32(0x10)
    highpass_Hz = Float32(0x14)
    lowpass_Hz = Float32(0x18)

    # OMNIC names; reserved, 0 in all samples.
    sgh = UInt32(0x1C)
    sgl = UInt32(0x20)
    sgp1 = UInt32(0x24)
    sgp2 = UInt32(0x28)

    gain = Float32(0x2C)
    optical_velocity = Float32(0x30)
    # OMNIC "AccessoryID", copied at collection
    # from the bench parameter "Accessories".  With a smart accessory it is
    # the unit's ID: constant per unit across years and datasets, different
    # between units of the same type (three iD7 ATRs: 92149, 93648, 95802;
    # Smart Orbits 1008002 and 1102007).  0 in step-scan, Raman and some
    # files without a smart accessory, 1 for the E.S.P. transmission holder,
    # 10000 unexplained.  Otherwise the driver's feature bitmap
    # (bench_features), e.g. 0x3F0027.
    accessory_id = UInt32(0x34)

    SIZE = 0x38

    @property
    def bench_features(self):
        """accessory_id as BENCH_FEATURES when it is the driver's bitmap, else None."""
        value = self.accessory_id

        if value & _DRIVER_FEATURES != _DRIVER_FEATURES or value >> 24:
            return None

        return BENCH_FEATURES(value)
