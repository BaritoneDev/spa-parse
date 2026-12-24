"""Parameter sets of OMNIC's own files: layouts by field table, older shorter blocks, the series set's arrays."""
import struct

import pytest

from spa_parse import (
    APODIZATION_TYPES,
    FILE_TYPES,
    INFO_TYPES,
    PARAMETER_SETS,
    SECTION_TYPES,
    SERIES_TYPES,
    UNIT_TYPES,
    ParameterSet,
    SPAFile,
)

from test_native_files import native_file, native_paths, os


def write(tmp_path, info_type, data, tail=b""):
    block = struct.pack("<HI", info_type, len(data)) + bytes(data) + tail
    return native_file(tmp_path, [(0x82, info_type << 16, block)])


def test_packed_sizes():
    """The last field ends where OMNIC's object does ."""
    sizes = {info: max(field.end for _, field in cls.fields()) for info, cls in PARAMETER_SETS.items()}

    assert sizes[INFO_TYPES.BENCH_PARAMETERS] == 117
    assert sizes[INFO_TYPES.DISPLAY_PARAMETERS] == 166
    assert sizes[INFO_TYPES.DATA_COLLECTION_PARAMETERS] == 1686 - 4           # a pointer closes it
    assert sizes[INFO_TYPES.SPECTRAL_QUALITY_PARAMETERS] == 1053
    assert sizes[INFO_TYPES.SPECTRUM_HEADER] == 1194
    assert sizes[INFO_TYPES.SERIES_DISPLAY] == 668
    assert sizes[INFO_TYPES.SSC] == 982
    assert sizes[INFO_TYPES.DETECTOR_DC] == 56


def test_older_blocks_end_at_a_field(tmp_path):
    data = bytearray(336)
    struct.pack_into("<fI", data, 0, 4.0, 32)
    struct.pack_into("<h", data, 36, 5)
    struct.pack_into("<h", data, 50, 17)

    with SPAFile(write(tmp_path, INFO_TYPES.DATA_COLLECTION_PARAMETERS, data, b"stale")) as spa:
        spa.check_sizes()
        collect = spa.data_collection_parameters

        assert (collect.Resolution, collect.NumScans) == (4.0, 32)
        assert collect.ApodizationFunction is APODIZATION_TYPES.NB_STRONG
        assert collect.FinalFormat is UNIT_TYPES.ABSORBANCE
        assert collect.SingleSided is False
        assert collect.LongBaseName is None and collect.NumScansBkg is None

        collect.NumScans = 64
        assert collect.NumScans == 64
        with pytest.raises(ValueError):
            collect.NumScansBkg = 64


def series_record(quant=b"", gas=False):
    head = bytearray(752)
    struct.pack_into("<H", head, 0, SERIES_TYPES.TGA_IR)
    struct.pack_into("<5H", head, 0xFE, 6, 0, 0, 0, 0)
    struct.pack_into("<5f", head, 0x1D0, *[1.0] * 5)
    struct.pack_into("<H", head, 0x1E4, 2)
    path = quant + b"\x00"
    actions = struct.pack("<20H20I20f20H20H", 1, *[0] * 19, 60000, *[0] * 19, *[0.5] * 20, *[0] * 40)
    tail = bytearray(304)
    struct.pack_into("<2f", tail, 0x106, 25.0, 760.0)

    return bytes(head) + struct.pack("<HH", 5, len(path)) + path + actions + (bytes(tail) if gas else b"")


@pytest.mark.parametrize("quant, gas, length", [
    (b"", False, 1037), (b"C:\\methods\\gas.qnt", False, 1055), (b"", True, 1341),
])
def test_series_parameters(tmp_path, quant, gas, length):
    data = series_record(quant, gas)
    assert len(data) == length

    with SPAFile(write(tmp_path, INFO_TYPES.SERIES_COLLECT_PARAMETERS, data), mode="rb") as spa:
        series = spa.series_collect_parameters

        assert series.Type is SERIES_TYPES.TGA_IR and series.TimeUnit == 2
        assert series.Recontype == (6, 0, 0, 0, 0) and series.ReconMaxY == (1.0,) * 5
        assert series.QuantMethod == quant.decode()
        assert series.actions.ActionCodes[0] == 1 and series.actions.ActionTimes[0] == 60000
        assert series.actions.ActionThresholds[-1] == 0.5

        if gas:
            assert (series.gas_settings.Temperature, series.gas_settings.Pressure) == (25.0, 760.0)
        else:
            assert series.gas_settings is None


def test_short_series_parameters(tmp_path):
    with SPAFile(write(tmp_path, INFO_TYPES.SERIES_COLLECT_PARAMETERS, series_record()[:486]), mode="rb") as spa:
        series = spa.series_collect_parameters

        assert series.TimeUnit == 2 and series.NumActions is None
        assert series.QuantMethod is None and series.actions is None and series.gas_settings is None


def test_hdf5_export(tmp_path):
    h5py = pytest.importorskip("h5py")
    from spa_parse.hdf5 import to_hdf5

    source = write(tmp_path, INFO_TYPES.SERIES_COLLECT_PARAMETERS, series_record(b"a.qnt", True))

    with h5py.File(to_hdf5(source, tmp_path / "series.h5")) as h5:
        series = h5["experiment/series_collect_parameters"]
        assert series.attrs["Recontype"].tolist() == [6, 0, 0, 0, 0]
        assert bytes(series.attrs["QuantMethod"]) == b"a.qnt"
        assert series["actions"].attrs["ActionTimes"][0] == 60000
        assert series["gas_settings"].attrs["Pressure"] == 760.0


def test_omnic_installation():
    if not os.environ.get("OMNIC_NATIVE_DIR"):
        pytest.skip("needs OMNIC_NATIVE_DIR, the directories of an OMNIC installation")

    # Sizes that end at a pointer, which has no field here; and a
    # report page has unknown bytes after its last field.
    others = {
        INFO_TYPES.DATA_COLLECTION_PARAMETERS: {1686},
        INFO_TYPES.SEARCH_PARAMETERS: {5197},
        INFO_TYPES.REPORT_FIELD_PARAMETERS: {204},
        INFO_TYPES.REPORT_PARAMETERS: {450, 454},
    }
    count = 0

    for path in native_paths():
        with SPAFile(path, mode="rb") as spa:
            for section in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION):
                info = section.payload
                block = getattr(info, "payload", None)

                if not isinstance(block, ParameterSet):
                    continue

                count += 1
                ends = {field.end for _, field in block.fields()} | {field.offset for _, field in block.fields()}

                if info.info_type == INFO_TYPES.SERIES_COLLECT_PARAMETERS:
                    assert block.size == 486 or block.size == block._after_quant() + 280 + 304 * (block.gas_settings is not None)
                else:
                    assert block.size in ends | others.get(info.info_type, set()), (path, info.info_type, block.size)

                for name, _ in block.fields():
                    getattr(block, name)

            if spa.kind == FILE_TYPES.EXPERIMENT and spa.bench_parameters is not None:
                assert spa.bench_parameters.Source in (2, 3)
                assert 8000 < spa.bench_parameters.LaserFreq < 16000

    assert count
