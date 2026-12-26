import struct
import warnings

import pytest

from spa_parse import (
    BEAMSPLITTER_TYPES,
    BENCH_TYPES,
    DETECTOR_TYPES,
    HDF_GROUP_NAMES,
    INFO_NAMES,
    INFO_TYPES,
    RESULT_FORMATS,
    SECTION_NAMES,
    SECTION_TYPES,
    SOURCE_TYPES,
    BenchOptics,
    CustomInfoBoxes,
    InterferogramMeta,
    LaserFrequencyInfo,
)
from spa_parse._optional import import_optional_dependency
from spa_parse.binary import BinaryFile


def open_bytes(tmp_path, data):
    path = tmp_path / "payload.bin"
    path.write_bytes(data)
    return BinaryFile(path)


@pytest.mark.parametrize(
    "cls, size",
    [
        (InterferogramMeta, 0x18),
        (CustomInfoBoxes, 0x2D8),
        (BenchOptics, 0x38),
        (LaserFrequencyInfo, 0x04),
    ],
)
def test_sizes(cls, size):
    assert cls.SIZE == size
    assert cls._minimum_size == size             # the fields fill the struct


def test_interferogram_meta(tmp_path):
    data = struct.pack("<IIIfIf", 2048, 32, 7, 1023.5, 1024, 15798.0)

    with open_bytes(tmp_path, data) as file:
        meta = InterferogramMeta(file)

        assert meta.ifg_points == 2048
        assert meta.number_of_scans == 32
        assert meta.unknown == 7
        assert meta.points_ZPD_float == 1023.5
        assert meta.points_ZPD_int == 1024
        assert meta.laser_frequency == 15798.0


def test_custom_info_boxes(tmp_path):
    data = b"first".ljust(64, b"\x00") + b"second".ljust(64, b"\x00")

    with open_bytes(tmp_path, data) as file:
        boxes = CustomInfoBoxes(file)

        assert boxes.custom_info_1 == "first"
        assert boxes.custom_info_2 == "second"


def test_bench_optics(tmp_path):
    data = (
        struct.pack(
            "<IIIIIff",
            BENCH_TYPES(next(iter(BENCH_TYPES))),
            DETECTOR_TYPES(next(iter(DETECTOR_TYPES))),
            BEAMSPLITTER_TYPES(next(iter(BEAMSPLITTER_TYPES))),
            SOURCE_TYPES(next(iter(SOURCE_TYPES))),
            24,
            10.0,
            11000.0,
        )
        + bytes(range(16))
        + struct.pack("<ffI", 8.0, 0.6329, 0)
    )

    with open_bytes(tmp_path, data) as file:
        bench = BenchOptics(file)

        assert isinstance(bench.bench, BENCH_TYPES)
        assert isinstance(bench.detector, DETECTOR_TYPES)
        assert isinstance(bench.beamsplitter, BEAMSPLITTER_TYPES)
        assert isinstance(bench.source, SOURCE_TYPES)
        assert bench.ADC_bits == 24
        assert bench.highpass_Hz == 10.0
        assert bench.lowpass_Hz == 11000.0
        assert (bench.sgh, bench.sgl, bench.sgp1, bench.sgp2) == struct.unpack("<4I", bytes(range(16)))
        assert bench.gain == 8.0
        assert bench.optical_velocity == pytest.approx(0.6329)
        assert bench.accessory_id == 0
        assert bench.bench_features is None


@pytest.mark.parametrize(
    "accessory_id, features",
    [
        (0x3F0027, "AUTOTUNE VARIABLE_APERTURE VALIDATION_WHEEL BENCH_READY HPF_SELECTABLE LPF_SELECTABLE"),
        (0x7F0023, "AUTOTUNE VARIABLE_APERTURE VALIDATION_WHEEL BENCH_READY HPF_SELECTABLE LPF_SELECTABLE MANUAL_LPF"),
        (1102007, None),        # a Smart Orbit's ID
        (10000, None),
    ],
)
def test_bench_features(tmp_path, accessory_id, features):
    from spa_parse import BENCH_FEATURES

    with open_bytes(tmp_path, bytes(0x34) + struct.pack("<I", accessory_id)) as file:
        decoded = BenchOptics(file).bench_features

        if features is None:
            assert decoded is None
        else:
            assert [f.name for f in BENCH_FEATURES if f in decoded] == features.split()


def test_laser_frequency_info(tmp_path):
    with open_bytes(tmp_path, struct.pack("<f", 15798.0)) as file:
        assert LaserFrequencyInfo(file).laser_frequency == 15798.0


def test_name_maps_cover_known_types():
    assert set(SECTION_NAMES) == set(HDF_GROUP_NAMES)
    assert set(INFO_NAMES) == set(INFO_TYPES)
    assert SECTION_NAMES[SECTION_TYPES.SPECTRUM] == "spectrum"
    assert INFO_NAMES[INFO_TYPES.LASERFREQ] == "laserfreq"


def test_optional_dependency_present():
    import json

    assert import_optional_dependency("json") is json


def test_optional_dependency_missing():
    name = "spa_parse_no_such_module"

    with pytest.raises(ImportError, match=name):
        import_optional_dependency(name)

    with pytest.warns(UserWarning, match=name):
        assert import_optional_dependency(name, errors="warn") is None

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert import_optional_dependency(name, errors="ignore") is None

    with pytest.raises(ValueError):
        import_optional_dependency(name, errors="bogus")


def test_section_meta_key_and_reserved(tmp_path):
    from spa_parse import SectionMeta

    record = struct.pack("<BBIIHi", 0x80, 0x01, 0x2BC, 0x80, 2, -1)

    with open_bytes(tmp_path, bytes(16) + record) as file:
        meta = SectionMeta(file, 16)

        assert meta.type is SECTION_TYPES.NEWER_LAYOUT_ZEROS
        assert meta.reserved == 0x01
        assert meta.block_offset == 0x2BC
        assert meta.block_length == 0x80
        assert meta.key_index == 2
        assert meta.index_long == -1
        # The struct's own position is not shadowed by the block offset.
        assert meta.offset == 16


def spectrum_meta_bytes(**fields):
    from spa_parse import SpectrumMeta

    data = bytearray(SpectrumMeta.SIZE)
    for name, value in fields.items():
        field = getattr(SpectrumMeta, name)
        struct.pack_into(field.fmt, data, field.offset, value)
    return bytes(data)


@pytest.mark.parametrize("factor, level", [(1, 0), (2, 1), (4, 2), (8, 3), (16, 4)])
def test_level_of_zeropadding(tmp_path, factor, level):
    from spa_parse import SpectrumMeta

    data = spectrum_meta_bytes(resolution_points=4096, FFT_points=2 * 4096 * factor)

    with open_bytes(tmp_path, data) as file:
        assert SpectrumMeta(file).level_of_zeropadding == level


def test_opd_step_and_resolution(tmp_path):
    from spa_parse import UNIT_TYPES, SpectrumMeta

    data = spectrum_meta_bytes(
        xunit=UNIT_TYPES.WAVENUMBERS_CM1,
        dataunit=UNIT_TYPES.ABSORBANCE,
        laser_frequency=15798.0,
        sample_spacing=1.0,
        resolution_points=8192,
    )

    with open_bytes(tmp_path, data) as file:
        meta = SpectrumMeta(file)

        assert meta.xunit is UNIT_TYPES.WAVENUMBERS_CM1
        assert meta.dataunit is UNIT_TYPES.ABSORBANCE
        assert meta.opd_step == pytest.approx(1 / (2 * 15798.0))
        assert meta.resolution == 4.0
        assert meta.resolution_physical == pytest.approx(2 * 15798.0 / 8192)


def test_opd_step_without_reference_frequency(tmp_path):
    from spa_parse import SpectrumMeta

    with open_bytes(tmp_path, spectrum_meta_bytes(sample_spacing=1.0)) as file:
        meta = SpectrumMeta(file)

        assert meta.opd_step == 0.0
        assert meta.resolution_physical == 0.0


def test_strings_decode_as_cp1252(tmp_path):
    # 0x80 and 0x93/0x94 differ between cp1252 and latin1.
    data = b"\x80 \x93quoted\x94".ljust(64, b"\x00") + bytes(64)

    with open_bytes(tmp_path, data) as file:
        assert CustomInfoBoxes(file).custom_info_1 == "€ “quoted”"


def section_file(tmp_path, entries):
    """
    A minimal SPA file holding the given (key, payload) sections.
    """
    header = (
        b"Spectral Data File\r\n".ljust(30, b"\x00")
        + b"synthetic".ljust(256, b"\x00")
        + b"\x1a\x00"
        + struct.pack("<HHHHII", 1, 970, 1, len(entries), 0, 0)
    )
    offset = 0x130 + 16 * 16
    table, body = b"", b""

    for key, payload in entries:
        table += struct.pack("<BBIIHi", key, 0, offset + len(body), len(payload), 0, 0)
        body += payload

    path = tmp_path / "synthetic.SPA"
    path.write_bytes(header + table.ljust(16 * 16, b"\x00") + body)
    return path


def info_section(info_type, payload, aux=0):
    # info_length counts the bytes after itself: aux plus payload.
    data = struct.pack("<HIH", info_type, 2 + len(payload), aux) + payload
    return data + bytes(-len(data) % 4)


def test_section_payload_dispatch(tmp_path):
    from spa_parse import SECTION_PAYLOADS, SPAFile, SpectrumMeta

    path = section_file(tmp_path, [
        (SECTION_TYPES.METADATA_SPECTRUM, bytes(SpectrumMeta.SIZE)),
        (SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS, bytes(BenchOptics.SIZE)),
        (SECTION_TYPES.NEWER_LAYOUT_ZEROS, bytes(12)),
    ])

    with SPAFile(path, mode="rb") as spa:
        meta, bench, flags = spa.active_sections

        assert type(meta.payload) is SECTION_PAYLOADS[meta.type] is SpectrumMeta
        assert isinstance(bench.payload, BenchOptics)
        assert bench.payload.offset == bench.offset
        assert flags.payload is None
        assert flags.raw == bytes(12)


def test_section_payload_too_short(tmp_path):
    from spa_parse import SizeMismatchError, SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS, bytes(BenchOptics.SIZE - 4)),
    ])

    with SPAFile(path, mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].payload


def test_section_payload_trailing_bytes(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.CUSTOM_INFO_1_2, b"box".ljust(0x2D8, b"\x00")),
    ])

    with SPAFile(path, mode="rb") as spa:
        boxes = spa.active_sections[0].payload

        assert boxes.custom_info_1 == "box"
        assert boxes.trailing_size == 0x2D8 - CustomInfoBoxes.SIZE


def test_experiment_info_payloads(tmp_path):
    from spa_parse import ExperimentInfo, SPAFile

    unknown = b"unknown data".ljust(30, b"\x00")
    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.LASERFREQ, struct.pack("<f", 15798.0))),
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.NIR_DARK, unknown)),
    ])

    with SPAFile(path, mode="rb") as spa:
        laser, other = (s.payload for s in spa.active_sections)

        assert isinstance(laser, ExperimentInfo)
        assert laser.info_type is INFO_TYPES.LASERFREQ
        assert laser.info_length == 6
        assert laser.payload_offset == spa.active_sections[0].offset + 8
        assert isinstance(laser.payload, LaserFrequencyInfo)
        assert laser.payload.laser_frequency == 15798.0
        assert laser.tail_raw == b""

        assert other.info_type is INFO_TYPES.NIR_DARK
        assert other.payload is None
        assert other.raw == unknown
        assert other.tail_raw == bytes(2)  # alignment padding

        assert [p.laser_frequency for p in spa.payloads_of(
            SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.LASERFREQ
        )] == [15798.0]
        assert spa.sections_of(
            SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.NIR_DARK
        ) == [spa.active_sections[1]]
        assert spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.STEPSCAN) == []


def test_experiment_info_extra_data_after_payload(tmp_path):
    from spa_parse import SPAFile

    # PEAK_TABLE sections continue after the info_length payload with a
    # length-prefixed text block (the prefix counts itself and the NUL).
    text = b"peaks..."
    block = struct.pack("<I", 4 + len(text) + 1) + text + b"\x00"
    name = b"PEAKTABLE".ljust(18, b"\x00")
    data = struct.pack("<HIH", INFO_TYPES.PEAK_TABLE, 2 + len(name), 1) + name + block
    data += bytes(-len(data) % 4)

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, data)]), mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert info.raw == b"PEAKTABLE".ljust(18, b"\x00")
        assert info.tail_raw.startswith(block)
        assert info.tail_text == "peaks..."


@pytest.mark.parametrize("data", [
    # info_length runs past the section
    struct.pack("<HIH", INFO_TYPES.LASERFREQ, 40, 0) + bytes(4),
    # more than padding after the info block
    struct.pack("<HIH", INFO_TYPES.LASERFREQ, 6, 0) + bytes(4) + bytes(4),
    # non-NUL padding
    struct.pack("<HIH", INFO_TYPES.DETECTOR_DC, 3, 0) + b"\x01\xff\xff",
    # PEAK_TABLE text block longer than the section
    struct.pack("<HIH", INFO_TYPES.PEAK_TABLE, 2, 0) + struct.pack("<I", 64) + bytes(4),
])
def test_experiment_info_sizes_are_checked(tmp_path, data):
    from spa_parse import SizeMismatchError, SPAFile

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, data)]), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].payload


@pytest.mark.parametrize("cls, size", [
    ("StepscanInfo", 0x56),
    ("ExperimentAccessoryInfo", 923),
    ("ExperimentAccessoryInfoShort", 663),
    ("LaserFrequencyInfo", 4),
    ("PeakTableInfo", 524),
])
def test_info_payload_sizes(cls, size):
    import spa_parse

    cls = getattr(spa_parse, cls)
    assert cls.SIZE == cls._minimum_size == size


def test_stepscan_info(tmp_path):
    from spa_parse import OBC_HPF_TYPES, OBC_LPF_TYPES, OBCFILTERS, SPAFile, STEPMODE_FLAGS, STEPMODE_TYPES, StepscanInfo

    data = bytearray(StepscanInfo.SIZE)
    struct.pack_into("<H", data, 0x00, 100)       # SettlingTime
    struct.pack_into("<f", data, 0x08, 400.0)     # SynchFreq
    struct.pack_into("<I", data, 0x18, 0x10002)   # TRSNPtsAvg, u32 in newer OMNIC
    struct.pack_into("<I", data, 0x1C, 12345)     # TRSDelay
    struct.pack_into("<f", data, 0x3A, 1.0)       # ACDCFactor
    struct.pack_into("<I", data, 0x46, 0x10007)   # PMAmplitude, u32
    struct.pack_into("<H", data, 0x4A, 0x10)      # MiscFlags
    struct.pack_into("<H", data, 0x32, 1)         # SurveyScan
    filters = OBCFILTERS(b_hpf=OBC_HPF_TYPES(3), reserved=0x1200)
    struct.pack_into("<H", data, 0x38, filters.to_int())
    struct.pack_into("<f", data, 0x52, 8.0)       # Resolution

    aux = STEPMODE_TYPES.PEM
    section = struct.pack("<HIH", INFO_TYPES.STEPSCAN, 2 + len(data), aux) + bytes(data)
    section += bytes(-len(section) % 4)

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, section)]), mode="rb") as spa:
        info = spa.active_sections[0].payload
        step = info.payload

        assert isinstance(step, StepscanInfo)
        assert info.stepmode_type is STEPMODE_TYPES.PEM
        assert info.stepmode_flags == STEPMODE_FLAGS(int(aux))
        assert step.SettlingTime == 100
        assert step.SynchFreq == 400.0
        assert step.TRSDelay == 12345
        assert step.TRSNPtsAvg == 0x10002
        assert step.ACDCFactor == 1.0
        assert step.PMAmplitude == 0x10007
        assert step.MiscFlags == 0x10
        assert int(step.SurveyScan) == 1
        assert step.OBCFilters.to_int() == filters.to_int()
        assert step.OBCFilters.b_hpf == OBC_HPF_TYPES(3)
        assert step.Resolution == 8.0


def test_stepmode_only_for_stepscan(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.LASERFREQ, struct.pack("<f", 1.0))),
    ])

    with SPAFile(path, mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert info.stepmode_flags is None
        assert info.stepmode_type is None


@pytest.mark.parametrize("bench, expected", [
    (0x3E5, ("RAMAN_ACCESSORY_TYPES", "MICROSCOPE")),   # DXR Raman microscope
    (0x7A, ("ACCESSORY_TYPE", "Transmission_ESP")),      # iS50
])
def test_accessory_follows_bench(tmp_path, bench, expected):
    from spa_parse import ACCESSORY_TYPE, RAMAN_ACCESSORY_TYPES, ExperimentAccessoryInfo, SPAFile

    optics = bytearray(BenchOptics.SIZE)
    struct.pack_into("<I", optics, 0x00, bench)
    info = bytearray(ExperimentAccessoryInfo.SIZE)
    struct.pack_into("<H", info, 0x193, 1)

    path = section_file(tmp_path, [
        (SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS, bytes(optics)),
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.EXPERIMENT_AND_ACCESSORY, bytes(info), aux=1)),
    ])

    with SPAFile(path, mode="rb") as spa:
        enum, member = expected
        assert spa.accessory is getattr({"ACCESSORY_TYPE": ACCESSORY_TYPE, "RAMAN_ACCESSORY_TYPES": RAMAN_ACCESSORY_TYPES}[enum], member)


def test_accessory_without_block(tmp_path):
    from spa_parse import SPAFile

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.BENCH_SETTINGS_AND_OPTICS, bytes(BenchOptics.SIZE))]), mode="rb") as spa:
        assert spa.accessory is None


def test_experiment_accessory_info_short(tmp_path):
    # Older layout: no LongParamSetFileName.
    from spa_parse import ExperimentAccessoryInfo, ExperimentAccessoryInfoShort, SPAFile

    data = bytearray(ExperimentAccessoryInfoShort.SIZE)
    data[0x002:0x00B] = b"TRANS.EXP"
    struct.pack_into("<3f", data, 0x20B, 1.0, 32.0, 4.0)

    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.EXPERIMENT_AND_ACCESSORY, bytes(data), aux=1)),
    ])

    with SPAFile(path, mode="rb") as spa:
        spa.check_sizes()
        info = spa.active_sections[0].payload.payload

        assert type(info) is ExperimentAccessoryInfoShort
        assert not isinstance(info, ExperimentAccessoryInfo)
        assert info.Version == 1
        assert info.ParamSetFileName == "TRANS.EXP"
        assert info.SpecResolution == 4.0
        assert not hasattr(info, "LongParamSetFileName")


def test_experiment_accessory_info(tmp_path):
    from spa_parse import ACCESSORY_TYPE, WINDOW_TYPES, ExperimentAccessoryInfo, SPAFile

    data = bytearray(ExperimentAccessoryInfo.SIZE)
    for offset, text in [(0x002, b"C:\\exp.exp"), (0x052, b"Transmission"), (0x195, b"Aucun"), (0x297, b"C:\\exp.exp")]:
        data[offset:offset + len(text)] = text
    struct.pack_into("<3f", data, 0x20B, 0.5, 32.0, 4.0)
    struct.pack_into("<2I", data, 0x217, 400, 4000)
    struct.pack_into("<4IH", data, 0x1F9, 0x10000, 0, 0, 0, 7)
    struct.pack_into("<2I", data, 0x277, 263, 4)

    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.EXPERIMENT_AND_ACCESSORY, bytes(data))),
    ])

    with SPAFile(path, mode="rb") as spa:
        info = spa.active_sections[0].payload.payload

        assert isinstance(info, ExperimentAccessoryInfo)
        assert (info.Version, info.Status) == (0, 0)  # aux 0 from info_section
        assert info.ParamSetFileName == "C:\\exp.exp"
        assert info.ExperimentTitle == "Transmission"
        assert info.AccessoryName == "Aucun"
        assert info.Window is WINDOW_TYPES(0)
        assert info.SmartAccessoryID is ACCESSORY_TYPE(0)
        assert (info.HiResolution, info.LoResolution, info.SpecResolution) == (0.5, 32.0, 4.0)
        assert (info.LowCutOff, info.HighCutOff) == (400, 4000)
        assert (info.WarnBitmap, info.AbortBitmap, info.WarnBitmap2, info.AbortBitmap2, info.Bench) == (0x10000, 0, 0, 0, 7)
        assert (info.TestBitmap, info.TestBitmap2) == (263, 4)
        assert info.LongParamSetFileName == "C:\\exp.exp"
        assert info.trailing_size == 0


def test_system_status_info(tmp_path):
    from spa_parse import SPAFile, SystemStatusInfo

    rtf, text = b"{\\rtf1 status}\x00", b"status\r\n\x00"
    data = struct.pack("<H", len(rtf)) + rtf + struct.pack("<H", len(text)) + text + bytes(94)

    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.SYSTEM_STATUS, data)),
    ])

    with SPAFile(path, mode="rb") as spa:
        info = spa.active_sections[0].payload.payload

        assert isinstance(info, SystemStatusInfo)
        assert info.rtflength == len(rtf)
        assert info.rtfstring == "{\\rtf1 status}"
        assert info.textlength == len(text)
        assert info.string == "status\r\n"
        assert info.size == 4 + len(rtf) + len(text)
        assert info.trailing_size == 94


def test_peak_table_info(tmp_path):
    from spa_parse import PeakTableInfo, SPAFile

    payload = bytearray(PeakTableInfo.SIZE)
    payload[:9] = b"PEAKTABLE"
    struct.pack_into("<I", payload, 0x200, 42)

    text = b"\r\nFIND PEAKS:\r\n\t Position:\t 3385.65\r\n\x00"
    block = struct.pack("<I", 4 + len(text)) + text
    data = info_section(INFO_TYPES.PEAK_TABLE, bytes(payload), aux=RESULT_FORMATS.TEXT) + block + bytes(-len(block) % 4)

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, data)]), mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert isinstance(info.payload, PeakTableInfo)
        assert info.payload.name == "PEAKTABLE"
        assert info.payload.text_pointer == 42
        assert info.result_format == RESULT_FORMATS.TEXT
        assert info.tail_text == "\r\nFIND PEAKS:\r\n\t Position:\t 3385.65\r\n"


def test_metafile_result(tmp_path):
    from spa_parse import PeakTableInfo, SPAFile

    payload = bytearray(PeakTableInfo.SIZE)
    payload[:13] = b"COMPAREBITMAP"
    struct.pack_into("<IIHH", payload, 0x200, 0, 0x1234, 640, 480)

    bits = bytes(range(10))
    block = struct.pack("<I", 4 + len(bits)) + bits
    data = (
        info_section(INFO_TYPES.PEAK_TABLE, bytes(payload), aux=RESULT_FORMATS.WMF)
        + block + bytes(-len(block) % 4)
    )

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, data)]), mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert info.result_format == RESULT_FORMATS.WMF
        assert (info.payload.metafile_handle, info.payload.width, info.payload.height) == (0x1234, 640, 480)
        assert info.tail_block == bits
        assert info.tail_text is None
        assert info.peak_table is None


def test_tail_text_absent_for_padding(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.DETECTOR_DC, bytes(5))),
    ])

    with SPAFile(path, mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert len(info.tail_raw) == 3
        assert info.tail_text is None


ENGLISH_PEAKS = (
    "\r\nWed Mar 20 14:34:32 2024 (GMT+07:00)\r\nFIND PEAKS:\r\n"
    "\t Spectrum:\tLongan\r\n\t Region:\t4000.00\t   400.00\r\n"
    "\t Absolute threshold:\t87.855\r\n\t Sensitivity:\t50\r\n\t Peak list:\r\n"
    "\t\t Position:\t  576.51\t Intensity:\t  61.401\r\n"
    "\t\t Position:\t 3385.65\t Intensity:\t  53.741\r\n"
)

FRENCH_PEAKS = (
    "\r\nLun Mai 03 12:22:38 2021 (GMT+02:00)\r\nPOINTE de PICS:\r\n"
    "\t Spectre:\tTb(Cot)(Cnt)\r\n\t Région:\t4000,00\t   400,00\r\n"
    "\t Seuil   :\t94,660\r\n\t Sensibilité:\t60\r\n\t Liste de pics:\r\n"
    "\t\t Position:\t  409,41\t Intensité:\t  34,192\r\n"
)


def test_parse_peak_table_english():
    from spa_parse import parse_peak_table

    table = parse_peak_table(ENGLISH_PEAKS)

    assert table.header == ("Wed Mar 20 14:34:32 2024 (GMT+07:00)", "FIND PEAKS:")
    assert table.settings == (
        ("Spectrum", "Longan"),
        ("Region", "4000.00\t   400.00"),
        ("Absolute threshold", "87.855"),
        ("Sensitivity", "50"),
        ("Peak list", ""),
    )
    assert table.peaks == ((576.51, 61.401), (3385.65, 53.741))


def test_parse_peak_table_is_language_independent():
    from spa_parse import parse_peak_table

    table = parse_peak_table(FRENCH_PEAKS)

    assert table.header[1] == "POINTE de PICS:"
    assert [label for label, _ in table.settings] == [
        "Spectre", "Région", "Seuil", "Sensibilité", "Liste de pics",
    ]
    assert table.peaks == ((409.41, 34.192),)


def test_parse_peak_table_rejects_malformed_peak_line():
    from spa_parse import parse_peak_table

    with pytest.raises(ValueError):
        parse_peak_table("FIND PEAKS:\r\n\t\t Position:\t 576.51\r\n")


def test_text_sections(tmp_path):
    from spa_parse import Comment, DescriptionAndHistory, SPAFile

    history = b"Acquisition\r\n\t Resolution:\t 4.000\r\n".ljust(40, b"\x00")
    comment = b"my note".ljust(12, b"\x00")
    path = section_file(tmp_path, [
        (SECTION_TYPES.DESCRIPTION_AND_HISTORY, history),
        (SECTION_TYPES.USER_TEXT_COMMENT_BOX, comment),
    ])

    with SPAFile(path) as spa:
        hist, note = (s.payload for s in spa.active_sections)

        assert isinstance(hist, DescriptionAndHistory)
        assert hist.text == "Acquisition\r\n\t Resolution:\t 4.000\r\n"
        assert hist.trailing_size == 0

        assert isinstance(note, Comment)
        note.text = "€ 5"
        assert spa.active_sections[1].raw == b"\x80 5".ljust(12, b"\x00")
        assert note.text == "€ 5"

        # No room for the NUL terminator: refused, section unchanged.
        with pytest.raises(ValueError):
            note.text = "x" * 12
        assert note.text == "€ 5"


def test_text_section_uses_file_encoding(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.DESCRIPTION_AND_HISTORY, b"Rozdzielczo\x9c\xe6".ljust(16, b"\x00")),
    ])

    with SPAFile(path, mode="rb", encoding="cp1250") as spa:
        assert spa.active_sections[0].payload.text == "Rozdzielczość"


def test_text_section_leading_nuls_are_padding(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.DESCRIPTION_AND_HISTORY, b"\x00\x00\x00\x00Collected\r\n".ljust(20, b"\x00")),
    ])

    with SPAFile(path, mode="rb") as spa:
        assert spa.active_sections[0].payload.text == "Collected\r\n"


def test_processing_flags(tmp_path):
    from spa_parse import ProcessingFlags, SPAFile

    raw = bytes.fromhex("02 00 0c 04 00 10 80 00 00 00 00 00")
    path = section_file(tmp_path, [(SECTION_TYPES.PROCESSING_FLAGS, raw)])

    with SPAFile(path) as spa:
        flags = spa.active_sections[0].payload

        assert isinstance(flags, ProcessingFlags)
        assert flags.raw == raw
        assert flags.has_background and flags.absorbance_or_log
        assert flags.photoacoustic and not flags.kubelka_munk

        assert not (flags.atr_corrected or flags.smoothed or flags.baseline_corrected)
        assert flags.bitfield_0 == 2 and flags.bitfield_6u_bg == 8

        flags.absorbance_or_log = False
        flags.kubelka_munk = True
        assert flags.raw == bytes.fromhex("02 00 04 06 00 10 80 00 00 00 00 00")

        flags.atr_corrected = True
        flags.smoothed = True
        flags.baseline_corrected = True
        flags.subtracted_or_added = True
        assert flags.raw == bytes.fromhex("02 00 84 0f 02 10 80 00 00 00 00 00")
        assert flags.bitfield_4 == 2 and flags.bitfield_2_u == 8 and flags.truncated
        assert flags.element_multiplied_or_divided and not flags.fft


def test_resolution_rounds_points_up_to_a_power_of_two(tmp_path):
    from spa_parse import SpectrumMeta

    # A step-scan sample with 493 points after the peak: OMNIC reports 64.
    data = spectrum_meta_bytes(sample_spacing=1.0, resolution_points=493)

    with open_bytes(tmp_path, data) as file:
        assert SpectrumMeta(file).resolution == 64.0


def test_comment_lines(tmp_path):
    from spa_parse import SPAFile

    raw = b"IRSF = 3.142\x00FWHM = Range:( 2000.000  400.000 )\x00".ljust(56, b"\x00")
    path = section_file(tmp_path, [(SECTION_TYPES.USER_TEXT_COMMENT_BOX, raw)])

    with SPAFile(path) as spa:
        comment = spa.active_sections[0].payload

        assert comment.lines == ["IRSF = 3.142", "FWHM = Range:( 2000.000  400.000 )"]
        assert comment.text == "IRSF = 3.142\r\nFWHM = Range:( 2000.000  400.000 )"

        comment.text = "first\r\nsecond"
        assert spa.active_sections[0].raw == b"first\x00second".ljust(56, b"\x00")
        assert comment.lines == ["first", "second"]


def test_key_table_capacity_follows_first_block(tmp_path):
    from spa_parse import SPAFile

    path = section_file(tmp_path, [(SECTION_TYPES.METADATA_SPECTRUM, bytes(140))])
    data = bytearray(path.read_bytes())

    # Move the block 32 slots further: the table then has 48 slots.
    block = bytes(data[0x230:])
    data[0x230:] = bytes(32 * 16) + block
    data[0x132:0x136] = (0x230 + 32 * 16).to_bytes(4, "little")
    path.write_bytes(bytes(data))

    with SPAFile(path, mode="rb") as spa:
        assert len(spa.sections) == 48
        assert spa.active_sections[0].offset == 0x430


def test_search_table_is_not_a_peak_table(tmp_path):
    from spa_parse import SPAFile

    payload = b"SEARCHTABLE".ljust(524, b"\x00")
    text = b"\r\n\tSpectrum:\tLimonite\r\n\tHit List:\r\n\t\tIndex \tMatch \tCompound name\r\n\x00"
    block = struct.pack("<I", 4 + len(text)) + text
    data = info_section(INFO_TYPES.PEAK_TABLE, payload, aux=RESULT_FORMATS.TEXT) + block + bytes(-len(block) % 4)

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, data)]), mode="rb") as spa:
        info = spa.active_sections[0].payload

        assert info.payload.name == "SEARCHTABLE"
        assert info.peak_table is None
        assert "Hit List" in info.tail_text


def array_file(tmp_path, meta, data_entries):
    return section_file(tmp_path, [(SECTION_TYPES.METADATA_SPECTRUM, meta)] + data_entries)


def test_spectrum_array_and_x_axis(tmp_path):
    from spa_parse import UNIT_TYPES, SPAFile, Spectrum

    values = [1.0, 2.5, -3.0, 4.0, 0.5]
    meta = spectrum_meta_bytes(
        spectrum_points=5, xunit=UNIT_TYPES.WAVENUMBERS_CM1,
        wavenumber_max=4000.0, wavenumber_min=3000.0,
    )
    path = array_file(tmp_path, meta, [(SECTION_TYPES.SPECTRUM, struct.pack("<5f", *values))])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        assert isinstance(spectrum, Spectrum)
        assert spectrum.count == 5
        assert list(spectrum.values) == values
        assert list(spectrum.x) == [4000.0, 3750.0, 3500.0, 3250.0, 3000.0]
        assert spectrum.x_unit is UNIT_TYPES.WAVENUMBERS_CM1

        view = spectrum.view
        assert list(view) == values
        view.release()

        x, y = spectrum.to_numpy()
        assert list(x) == list(spectrum.x) and list(y) == values


def test_interferogram_x_axis_is_optical_path_difference(tmp_path):
    from spa_parse import InterferogramMeta, SPAFile

    meta = spectrum_meta_bytes(laser_frequency=15798.0, sample_spacing=2.0)
    ifg_meta = struct.pack("<IIIfIf", 6, 1, 0, 2.0, 2, 15798.0)
    ifg = struct.pack("<6f", 0.1, 0.5, 9.0, 0.4, 0.2, 0.1)
    path = array_file(tmp_path, meta, [
        (SECTION_TYPES.SAMPLE_INTERFEROGRAM, ifg),
        (SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM, ifg_meta),
    ])

    with SPAFile(path, mode="rb") as spa:
        interferogram = spa.payloads_of(SECTION_TYPES.SAMPLE_INTERFEROGRAM)[0]
        step = 2.0 / (2 * 15798.0)

        assert interferogram.peak_index == 2
        assert interferogram.x_unit == "cm"
        assert list(interferogram.x) == pytest.approx([(i - 2) * step for i in range(6)])
        assert interferogram.values[interferogram.peak_index] == 9.0


def test_unbound_array_has_no_x_axis(tmp_path):
    from spa_parse import Spectrum

    with open_bytes(tmp_path, struct.pack("<2f", 1.0, 2.0)) as file:
        spectrum = Spectrum(file, 0, 8)

        assert list(spectrum.values) == [1.0, 2.0]
        with pytest.raises(RuntimeError):
            spectrum.x


def test_spectrum_unit_conversion(tmp_path):
    from spa_parse import UNIT_TYPES, SPAFile

    meta = spectrum_meta_bytes(
        spectrum_points=3, xunit=UNIT_TYPES.WAVENUMBERS_CM1,
        wavenumber_max=4000.0, wavenumber_min=2000.0,
    )
    path = array_file(tmp_path, meta, [(SECTION_TYPES.SPECTRUM, struct.pack("<3f", 1.0, 1.0, 1.0))])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        assert list(spectrum.axis("um")) == pytest.approx([2.5, 1e4 / 3000, 5.0])
        assert list(spectrum.axis("meV")) == pytest.approx([495.937, 371.953, 247.968], rel=1e-5)

        x, y = spectrum.convert("nm", jacobian=True)
        assert list(y) == pytest.approx([4000.0 ** 2 / 1e7, 3000.0 ** 2 / 1e7, 2000.0 ** 2 / 1e7])

        x, y = spectrum.convert("nm")
        assert list(y) == [1.0, 1.0, 1.0]

        with pytest.raises(ValueError):
            spectrum.points  # not an interferogram


def test_raman_shift_has_no_wavelength_without_laser(tmp_path):
    from spa_parse import UNIT_TYPES, SPAFile

    meta = spectrum_meta_bytes(spectrum_points=2, xunit=UNIT_TYPES.RAMAN_SHIFT_CM1, wavenumber_max=100.0, wavenumber_min=50.0)
    path = array_file(tmp_path, meta, [(SECTION_TYPES.SPECTRUM, struct.pack("<2f", 1.0, 2.0))])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        assert list(spectrum.axis("meV")) == pytest.approx([12.398, 6.199], rel=1e-4)
        with pytest.raises(ValueError):
            spectrum.axis("nm")
        with pytest.raises(ValueError):
            spectrum.axis("eV", absolute=True)


def test_raman_shift_with_laser(tmp_path):
    from spa_parse import UNIT_TYPES, SPAFile

    meta = spectrum_meta_bytes(
        spectrum_points=2, xunit=UNIT_TYPES.RAMAN_SHIFT_CM1, wavenumber_max=100.0, wavenumber_min=50.0,
        raman_frequency=12500.0,  # an 800 nm laser
    )
    path = array_file(tmp_path, meta, [(SECTION_TYPES.SPECTRUM, struct.pack("<2f", 1.0, 2.0))])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        # The shift itself still converts as a shift; absolute goes via the laser.
        assert list(spectrum.axis("cm-1")) == [100.0, 50.0]
        assert list(spectrum.axis("cm-1", absolute=True)) == [12400.0, 12450.0]
        assert list(spectrum.axis("nm")) == pytest.approx([1e7 / 12400, 1e7 / 12450])

        x, y = spectrum.convert("nm", jacobian=True)
        assert list(y) == pytest.approx([1.0 * 12400**2 / 1e7, 2.0 * 12450**2 / 1e7])


def test_interferogram_points_and_retardation(tmp_path):
    from spa_parse import SPAFile

    meta = spectrum_meta_bytes(laser_frequency=15798.0, sample_spacing=1.0)
    ifg_meta = struct.pack("<IIIfIf", 5, 1, 0, 1.0, 1, 15798.0)
    path = array_file(tmp_path, meta, [
        (SECTION_TYPES.BACKGROUND_INTERFEROGRAM, struct.pack("<5f", 0, 9, 1, 0, 0)),
        (SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM, ifg_meta),
    ])

    with SPAFile(path, mode="rb") as spa:
        ifg = spa.payloads_of(SECTION_TYPES.BACKGROUND_INTERFEROGRAM)[0]
        step = 1 / (2 * 15798.0)

        assert list(ifg.points) == [-1, 0, 1, 2, 3]
        assert list(ifg.retardation) == pytest.approx([p * step for p in ifg.points])
        assert ifg.to_retardation(3) == pytest.approx(3 * step)
        assert ifg.to_points(3 * step) == pytest.approx(3)
        assert list(ifg.to_points(ifg.retardation)) == pytest.approx(list(ifg.points))


def test_standalone_interferogram_retardation(tmp_path):
    from spa_parse import DATA_TYPES, UNIT_TYPES, SPAFile

    meta = spectrum_meta_bytes(
        data_type=DATA_TYPES.INTERFEROGRAM, xunit=UNIT_TYPES.DATAPOINTS_INTERFEROGRAM,
        spectrum_points=4, wavenumber_max=0.0, wavenumber_min=3.0,
        points_before_zpd=1, laser_frequency=15798.0, sample_spacing=2.0,
    )
    path = array_file(tmp_path, meta, [(SECTION_TYPES.SPECTRUM, struct.pack("<4f", 0, 5, 1, 0))])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        assert list(spectrum.x) == [0.0, 1.0, 2.0, 3.0]
        assert list(spectrum.points) == [-1, 0, 1, 2]
        assert spectrum.retardation[1] == 0.0
        assert spectrum.opd_step == pytest.approx(2.0 / (2 * 15798.0))


def annotation_record(type_, x, x_label, y_label, text, extras=(), length=False):
    data = struct.pack("<H3f", type_, x, x_label, y_label) + text + b"\x00"
    data += struct.pack(f"<{len(extras)}f", *extras)

    return struct.pack("<H", len(data) + 2) + data if length else data


def annotation_section(records, padding=0):
    data = struct.pack("<I", len(records)) + b"".join(records)
    return data + bytes(-len(data) % 4 + padding)


def test_basic_annotations(tmp_path):
    from spa_parse import ANNOTATION_FLAGS, ANNOTATION_TYPES, BasicAnnotations, SPAFile

    payload = annotation_section([
        annotation_record(0x1008, 1600.0, 1600.0, 0.5, b"1600"),
        annotation_record(0x0008, 1000.0, 1010.0, 0.25, b"1000,00"),
    ], padding=16)
    path = section_file(tmp_path, [(SECTION_TYPES.BASIC_ANNOTATIONS, payload)])

    with SPAFile(path) as spa:
        annotations = spa.active_sections[0].payload

        assert isinstance(annotations, BasicAnnotations)
        assert len(annotations) == 2
        assert annotations.size == 4 + 19 + 22
        assert annotations.trailing_size == len(payload) - annotations.size

        first, second = annotations
        assert first.type == ANNOTATION_TYPES.CURSOR
        assert first.flags == ANNOTATION_FLAGS.ANNOTATION | ANNOTATION_FLAGS.ALWAYS
        assert (first.x, first.x_label, first.y_label, first.text) == (1600.0, 1600.0, 0.5, "1600")
        assert first.baseline_start is None and first.area_end is None
        assert second.offset == first.offset + first.size
        assert (second.type, second.x_label, second.text) == (ANNOTATION_TYPES.REGION, 1010.0, "1000,00")

        # In-place edits: numbers freely, text only at the same length.
        second.y_label = 0.75
        second.text = "1000.00"
        assert annotations[1].y_label == 0.75 and annotations[1].text == "1000.00"

        with pytest.raises(ValueError):
            second.text = "1000"


def test_annotations_with_optional_floats(tmp_path):
    from spa_parse import ANNOTATION_TYPES, Annotations, SPAFile

    payload = annotation_section([
        annotation_record(0x0088, 1500.0, 1500.0, 0.1, b"Area=1.00", (1600.0, 1400.0), length=True),
        annotation_record(0x0148, 1200.0, 1210.0, 0.2, b"Corrected Ht=0.50", (1300.0, 1100.0, 1200.0, 1200.0), length=True),
        annotation_record(0x1148, 900.0, 900.0, 0.3, b"Ht", (950.0, 850.0, 900.0, 900.0), length=True),
        annotation_record(0x1048, 800.0, 800.0, 0.4, b"B", (850.0, 750.0), length=True),
    ])
    path = section_file(tmp_path, [(SECTION_TYPES.ANNOTATIONS, payload)])

    with SPAFile(path, mode="rb") as spa:
        area, height, region_00, unnamed = spa.active_sections[0].payload

        assert isinstance(spa.active_sections[0].payload, Annotations)

        for record in (area, height, region_00, unnamed):
            assert record.length == record.size

        assert area.type == ANNOTATION_TYPES.AREA
        assert (area.area_start, area.area_end, area.baseline_start) == (1600.0, 1400.0, None)
        assert height.type == ANNOTATION_TYPES.HEIGHTCORR
        assert (height.baseline_start, height.baseline_end) == (1300.0, 1100.0)
        assert (height.area_start, height.area_end) == (1200.0, 1200.0)
        assert region_00.type == ANNOTATION_TYPES.REGION_00
        assert (region_00.baseline_end, region_00.area_start) == (850.0, 900.0)
        # A combination missing from ANNOTATION_TYPES stays an int; the
        # flags still decide the layout.
        assert unnamed.type == 0x1048
        assert (unnamed.baseline_start, unnamed.baseline_end, unnamed.area_start) == (850.0, 750.0, None)


def test_annotations_past_the_section_raise(tmp_path):
    from spa_parse import BinaryFormatError, SPAFile

    payload = struct.pack("<I", 3) + annotation_record(0x0008, 1.0, 1.0, 1.0, b"1")
    path = section_file(tmp_path, [(SECTION_TYPES.BASIC_ANNOTATIONS, payload + bytes(-len(payload) % 4))])

    with SPAFile(path, mode="rb") as spa:
        with pytest.raises(BinaryFormatError):
            spa.active_sections[0].payload.records


def test_block_past_the_end_of_the_file_is_rejected(tmp_path):
    from spa_parse import SizeMismatchError, SPAFile

    path = section_file(tmp_path, [(SECTION_TYPES.PROCESSING_FLAGS, bytes(12))])

    with SPAFile(path) as spa:
        spa.active_sections[0].length = 1000

        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].raw
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].payload


@pytest.mark.parametrize("section_type, data", [
    (SECTION_TYPES.PROCESSING_FLAGS, bytes(16)),                       # 4 bytes too many
    (SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM, bytes(28)),         # 4 bytes too many
    (SECTION_TYPES.SPECTRUM, bytes(10)),                              # not whole float32 values
    (SECTION_TYPES.BASIC_ANNOTATIONS, struct.pack("<I", 0) + b"junk"), # non-NUL after the records
])
def test_payload_must_fill_its_section(tmp_path, section_type, data):
    from spa_parse import SizeMismatchError, SPAFile

    with SPAFile(section_file(tmp_path, [(section_type, data)]), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].payload


def test_system_status_padding_must_be_nul(tmp_path):
    from spa_parse import SizeMismatchError, SPAFile, SystemStatusInfo

    strings = struct.pack("<H", 3) + b"rtf" + struct.pack("<H", 3) + b"txt"

    for padding, ok in ((bytes(94), True), (b"\x01" + bytes(93), False)):
        path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.SYSTEM_STATUS, strings + padding))])

        with SPAFile(path, mode="rb") as spa:
            info = spa.active_sections[0].payload

            if ok:
                assert isinstance(info.payload, SystemStatusInfo) and info.payload.string == "txt"
            else:
                with pytest.raises(SizeMismatchError):
                    info.payload


def test_array_count_must_match_its_metadata(tmp_path):
    from spa_parse import SizeMismatchError, SPAFile, SpectrumMeta

    meta = bytearray(SpectrumMeta.SIZE)
    struct.pack_into("<I", meta, 0x04, 5)  # spectrum_points
    values = struct.pack("<4f", 1, 2, 3, 4)
    path = section_file(tmp_path, [(SECTION_TYPES.METADATA_SPECTRUM, bytes(meta)), (SECTION_TYPES.SPECTRUM, values)])

    with SPAFile(path, mode="rb") as spa:
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]

        with pytest.raises(SizeMismatchError):
            spectrum.values
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()


def test_annotation_length_field_must_match(tmp_path):
    from spa_parse import SizeMismatchError, SPAFile

    record = bytearray(annotation_record(0x0008, 1.0, 1.0, 1.0, b"1", length=True))
    record[0] += 2  # wrong length
    payload = annotation_section([bytes(record)])

    with SPAFile(section_file(tmp_path, [(SECTION_TYPES.ANNOTATIONS, payload)]), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].payload


def test_convenience_attributes_synthetic(tmp_path):
    from spa_parse import ProcessingFlags, SPAFile

    path = section_file(tmp_path, [
        (SECTION_TYPES.PROCESSING_FLAGS, bytes(12)),
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.LASERFREQ, struct.pack("<f", 15798.0))),
    ])

    with SPAFile(path, mode="rb") as spa:
        assert isinstance(spa.processing_flags, ProcessingFlags)
        assert spa.laserfreq.laser_frequency == 15798.0
        assert spa.spectrum is None and spa.annotations is None
        assert spa.section_types == [SECTION_TYPES.PROCESSING_FLAGS, SECTION_TYPES.EXPERIMENT_INFORMATION]
        assert spa.info_types == [INFO_TYPES.LASERFREQ]
        assert "laserfreq" in dir(spa)

        with pytest.raises(AttributeError):
            spa.no_such_attribute

        spa.check_sizes()



def test_processing_flags_above_the_jcamp_labels(tmp_path):
    from spa_parse import SPAFile

    # Bit n (n >= 32) is BitField(6 + (n - 32) // 8, (n - 32) % 8).
    for bit, name in (
        (42, "raman_shift_to_wavenumber"),
        (43, "region_replaced"),
        (44, "co2_corrected"),
        (45, "h2o_corrected"),
    ):
        raw = bytearray(12)
        raw[6 + (bit - 32) // 8] = 1 << ((bit - 32) % 8)
        path = section_file(tmp_path, [(SECTION_TYPES.PROCESSING_FLAGS, bytes(raw))])

        with SPAFile(path) as spa:
            flags = spa.active_sections[0].payload

            assert [named for named in flags.NAMED if getattr(flags, named)] == [name]
