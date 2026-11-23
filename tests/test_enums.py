from datetime import datetime, timezone

from spa_parse import constants
from spa_parse.enums import (
    ACCESSORY_TYPE,
    BEAMPATH_TYPES,
    BENCH_TYPES,
    RAMAN_ACCESSORY_TYPES,
    DETECTOR_TYPES,
    ERROR_FLAGS,
    OBC_HPF_TYPES,
    OBC_LPF_TYPES,
    QUALITY_TESTS,
    SECTION_TYPES,
    STEPMODE_FLAGS,
    STEPMODE_TYPES,
    UNIT_TYPES,
)
from spa_parse.structs import OBCFILTERS


def test_enum_snapshot():
    # Values as they were in spa_unit_mappings_native.py before the split.
    assert SECTION_TYPES.LIBRARY_GRID_SLOT == 0x01
    assert SECTION_TYPES.METADATA_SPECTRUM == 0x02
    assert SECTION_TYPES.SPECTRUM == 0x03
    assert SECTION_TYPES.NEWER_LAYOUT_ZEROS == 0x80
    assert (SECTION_TYPES.METADATA_SPLIT_SECOND_HALF, SECTION_TYPES.SPLIT_SECOND_HALF) == (0x88, 0x8B)
    assert STEPMODE_TYPES.DCPEM == 0x404
    assert UNIT_TYPES.WAVENUMBERS_CM1 == 0x01
    assert UNIT_TYPES.TIME_HOURS == 0x2C
    assert DETECTOR_TYPES.TEC_INGAAS_1_9UM == 0x2D
    assert BEAMPATH_TYPES.RightMicroscopeBack == 0x14
    assert ACCESSORY_TYPE.Sample_Shuttle == 0x1FC
    assert BENCH_TYPES.NICOLET_IS20 == 0x88
    assert BENCH_TYPES.ALMEGA == 0x3E7
    assert ERROR_FLAGS.NOT_A_MEASUREMENT == 0xFFFFFFFF


def test_bench_name_aliases():
    assert BENCH_TYPES.VALERIAN_UV is BENCH_TYPES.VARIAN_UV
    assert BENCH_TYPES.S_240M is BENCH_TYPES.S_740M
    assert BENCH_TYPES.DETERMINATIR is BENCH_TYPES.DETERMINATOR
    assert BENCH_TYPES(0x45).name == "DETERMINATOR"


def test_raman_accessory_types():
    assert RAMAN_ACCESSORY_TYPES(1) is RAMAN_ACCESSORY_TYPES.MICROSCOPE
    assert [int(m) for m in RAMAN_ACCESSORY_TYPES] == [1, 2, 3, 11, 12, 13, 14, 15, 16, 50, 100]


def test_error_flags_are_thermos_bit_numbers():
    # OMNIC labels bits 0-9 of the map; one member per bit, in order.
    members = [
        ERROR_FLAGS.INVALID_BUFFER_OWNERSHIP,
        ERROR_FLAGS.INVALID_DATA_POINTS,
        ERROR_FLAGS.COADD_FAILED,
        ERROR_FLAGS.CORRELATION_REJECT,
        ERROR_FLAGS.BUFFER_SPACE_EMPTY,
        ERROR_FLAGS.COSMIC_RAY_REJECTION,
        ERROR_FLAGS.CHECKSUM_ERROR,
        ERROR_FLAGS.ADC_SATURATION,
        ERROR_FLAGS.TIMEOUT,
        ERROR_FLAGS.COMMUNICATIONS_FAILED,
    ]

    assert [int(member) for member in members] == [1 << bit for bit in range(10)]


def test_error_flag_aliases():
    assert ERROR_FLAGS.NO_CENTERBURST is ERROR_FLAGS.COADD_FAILED
    assert ERROR_FLAGS.CENTERBURST_SHIFTED is ERROR_FLAGS.CORRELATION_REJECT


def test_quality_test_bits_cover_every_message():
    # Bit n of TestBitmap is message n + 2: messages 2-32, with no gap.
    assert {int(member) for member in QUALITY_TESTS} == {1 << bit for bit in range(31)}


def test_stepmode_alias():
    assert STEPMODE_FLAGS.PEM_SAVE_A is STEPMODE_FLAGS.SYNCStep


def test_constants():
    assert constants.SPA_MAGIC == "Spectral Data File\r\n"
    assert constants.OMNIC_EPOCH == datetime(1899, 12, 31, tzinfo=timezone.utc)
    assert constants.SECTIONS_OFFSET == 0x130
    assert constants.PHYSICAL_SECTION_COUNT == 16
    assert not hasattr(constants, "ANNOTATION_REGION_00")  # now ANNOTATION_TYPES.REGION_00


def test_obc_filters_roundtrip_all_values():
    for value in range(0x10000):
        assert OBCFILTERS.from_int(value).to_int() == value


def test_obc_filters_fields():
    filters = OBCFILTERS(
        a_lpf=OBC_LPF_TYPES.KHZ_50,
        a_hpf=OBC_HPF_TYPES.HZ_10,
        b_lpf=OBC_LPF_TYPES.KHZ_20,
        b_hpf=OBC_HPF_TYPES.HZ_200,
        reserved=0xAB00,
    )

    assert filters.to_int() == 0xAB00 | 0b11_01_01_10
    assert int(filters) == filters.to_int()

    decoded = OBCFILTERS.from_int(filters.to_int())
    assert decoded.a_lpf is OBC_LPF_TYPES.KHZ_50
    assert decoded.a_hpf is OBC_HPF_TYPES.HZ_10
    assert decoded.b_lpf is OBC_LPF_TYPES.KHZ_20
    assert decoded.b_hpf is OBC_HPF_TYPES.HZ_200
    assert decoded.reserved == 0xAB00
