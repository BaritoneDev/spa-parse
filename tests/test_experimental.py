"""Synthetic tests for spa_parse.experimental."""
import struct

from spa_parse import (
    BEAMPATH_TYPES,
    BENCH_TYPES,
    INFO_TYPES,
    SECTION_TYPES,
    SOURCE_TYPES,
    SPAFile,
)
from spa_parse.experimental import (
    BenchAccessoryParameters,
    BenchParameters,
    DetectorDCParameters,
    DisplayParameters,
    SpectralQualityParameters,
    parameter_set,
)

from test_structs import section_file


def parameter_section(info_type, data):
    # For these subtypes the struct starts at aux: info_length = len(data).
    section = struct.pack("<HI", info_type, len(data)) + data
    return section + bytes(-len(section) % 4)


def first_parameter_set(path):
    with SPAFile(path, mode="rb") as spa:
        info = spa.active_sections[0].payload
        assert info.payload is None  # not registered in INFO_PAYLOADS
        ps = parameter_set(info)
        return ps, {name: getattr(ps, name) for name, _ in type(ps).fields()}


def test_detector_dc(tmp_path):
    data = struct.pack("<14f", -0.0002, 16.0, -0.0001, 10.0, *[0.0] * 9, 1.0)
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.DETECTOR_DC, data))])

    ps, values = first_parameter_set(path)

    assert isinstance(ps, DetectorDCParameters) and ps.size == len(data) == 56
    assert values["DCCountSample"] == 16.0 and values["DCCountBackground"] == 10.0
    assert values["UnApplied"] == 1.0
    assert abs(values["DCOffsetSample"] + 0.0002) < 1e-9


def test_bench_parameters(tmp_path):
    data = bytearray(BenchParameters.SIZE)
    struct.pack_into("<fHfHHH5f", data, 0x00, 0.9, BENCH_TYPES.NICOLET_IS5, 8.03,
                     BEAMPATH_TYPES.TopMain, SOURCE_TYPES.IR, 1,
                     80.0, 0.4747, 1.0, 200.0, 11000.0)
    struct.pack_into("<HfHHIIff", data, 0x24, 24, 1.0, 0, 0, 16672, 8224, 15799.0, 0.0)
    struct.pack_into("<f", data, 0x46, 5.0)
    data[0x4C:0x5D] = b"AKX0901272\x00stale".ljust(17, b"\x00")
    struct.pack_into("<HHII3f", data, 0x5D, 115, 13, 200, 4128807, 100.0, 400.0, 4000.0)
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.BENCH_PARAMETERS, bytes(data)))])

    ps, values = first_parameter_set(path)

    assert isinstance(ps, BenchParameters) and ps.size == 117
    assert values["BenchType"] is BENCH_TYPES.NICOLET_IS5
    assert values["Beamsplitter"] == 1
    assert values["BeamPath"] is BEAMPATH_TYPES.TopMain
    assert (values["SDP"], values["PeakPosition"], values["LaserFreq"]) == (16672, 8224, 15799.0)
    assert values["SerialNum"] == "AKX0901272"  # stale bytes after the NUL are ignored
    assert (values["SettleTime"], values["Accessories"], values["HighCutoff"]) == (200, 4128807, 4000.0)


def test_spectral_quality_parameters(tmp_path):
    def record(long_title):
        data = bytearray(1053 if long_title else 793)
        struct.pack_into("<H", data, 0, 4 if long_title else 1)
        data[0x02:0x0D] = b"C:\\tdome.ex"
        data[0x52:0x5E] = b"Thunderdome\x00"
        data[0x92:0x99] = b"Default"
        if long_title:
            data[-260:-250] = b"C:\\long.ex"
        return bytes(data)

    for long_title in (True, False):
        path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS, record(long_title)))])

        with SPAFile(path, mode="rb") as spa:
            ps = parameter_set(spa.active_sections[0].payload)

            assert isinstance(ps, SpectralQualityParameters)
            assert ps.ParamSetTitle == "C:\\tdome.ex" and ps.ExperimentTitle == "Thunderdome"
            assert ps.LongParamSetTitle == ("C:\\long.ex" if long_title else None)
            assert len(ps.body) == 392


def test_display_parameters(tmp_path):
    data = bytearray(162)
    struct.pack_into("<ff", data, 0x18, 4000.0, 400.0)
    struct.pack_into("<f", data, 0x34, 2500.0)
    struct.pack_into("<Ihff", data, 0x60, 1, 2, -0.5, 3.0)
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.DISPLAY_PARAMETERS, bytes(data)))])

    ps, values = first_parameter_set(path)

    assert isinstance(ps, DisplayParameters) and ps.size == 162
    assert (values["XStart"], values["XEnd"], values["PeakLoc"]) == (4000.0, 400.0, 2500.0)
    assert (values["SelectedColor"], values["YAxisMode"], values["YStartScale"], values["YEndScale"]) == (1, 2, -0.5, 3.0)


def test_bench_accessory_parameters(tmp_path):
    data = struct.pack("<10f7H", 100, 100, 0, 20, 20, 0, 0, 0, 8002, 8002, 0xFFFF, 0, 0, 1, 0, 3, 4)
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.BENCH_ACCESSORY_PARAMETERS, data))])

    ps, values = first_parameter_set(path)

    assert isinstance(ps, BenchAccessoryParameters) and ps.size == 54
    assert (values["GCFIDInput"], values["GCRefTemp"], values["GCCntlStat"]) == (8002.0, 8002.0, 0xFFFF)
    assert (values["MicEnaVPort"], values["MainUserPort"], values["UserPort2"]) == (1, 3, 4)


def test_unlisted_subtype_has_no_parameter_set(tmp_path):
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.OPTIONS_PARAMETERS, bytes(8)))])

    with SPAFile(path, mode="rb") as spa:
        assert parameter_set(spa.active_sections[0].payload) is None


def test_short_detector_dc(tmp_path):
    from spa_parse.experimental import DetectorDCParametersShort

    data = struct.pack("<4f4I", -0.048, 200.0, -0.049, 200.0, 0, 0, 0, 0)
    path = section_file(tmp_path, [(SECTION_TYPES.EXPERIMENT_INFORMATION, parameter_section(INFO_TYPES.DETECTOR_DC, data))])

    ps, values = first_parameter_set(path)

    assert isinstance(ps, DetectorDCParametersShort) and ps.size == 32
    assert values["DCCountSample"] == 200.0 and values["Parameter3"] == 0
