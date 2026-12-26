"""Every size version of a struct is accepted: older, shorter blocks and the newest ones."""
import struct

import pytest

from spa_parse import (
    BENCH_TYPES,
    FILE_TYPES,
    INFO_TYPES,
    SECTION_TYPES,
    CustomInfoBoxes,
    InterferogramMeta,
    SizeMismatchError,
    SPAFile,
    StepscanInfo,
    section_key,
)
from spa_parse.structs.parameter_sets import PARAMETER_SETS
from spa_parse.structs.quant import QuantMethodHeader, QuantOptions

from test_native_files import info_block, native_file
from test_quant_configuration import container, quant_blocks


def spectrum(tmp_path, *blocks):
    return native_file(tmp_path, [(section_key(key), 0, data) for key, data in blocks], file_type=FILE_TYPES.SPECTRUM)


def only_payload(path):
    with SPAFile(path, mode="rb") as spa:
        spa.check_sizes()
        payload = spa.active_sections[0].payload
        repr(payload)
        return payload.size, {name: getattr(payload, name) for name, _ in payload.fields()}


@pytest.mark.parametrize("key, cls", [
    (SECTION_TYPES.CUSTOM_INFO_1_2, CustomInfoBoxes),
    (SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM, InterferogramMeta),
    (SECTION_TYPES.METADATA_CHILD_4, InterferogramMeta),
])
def test_sections(tmp_path, key, cls):
    for size in (*cls.OLDER_SIZES, cls.SIZE):
        found, values = only_payload(spectrum(tmp_path, (key, bytes(size))))

        assert found == size
        assert {name for name, value in values.items() if value is None} == {
            name for name, field in cls.fields() if field.end > size}

    for size in {cls.SIZE + 4, cls.SIZE - 2, cls.OLDER_SIZES[0] - 4}:
        with pytest.raises(SizeMismatchError):
            only_payload(spectrum(tmp_path, (key, bytes(size))))


def test_writing_a_missing_field(tmp_path):
    with SPAFile(spectrum(tmp_path, (SECTION_TYPES.CUSTOM_INFO_1_2, bytes(128)))) as spa:
        spa.custom_info.custom_info_2 = "sample"
        assert spa.custom_info.custom_info_2 == "sample"

        with pytest.raises(ValueError):
            spa.custom_info.custom_x_axis = "label"


@pytest.mark.parametrize("masks, size", [(1, 6), (1, 8), (1, 12), (2, 10), (2, 12), (3, 14), (3, 16)])
def test_processing_flags(tmp_path, masks, size):
    data = struct.pack("<HI", masks, 1 << 2) + b"\x80" * (size - 6)

    with SPAFile(spectrum(tmp_path, (SECTION_TYPES.PROCESSING_FLAGS, data)), mode="rb") as spa:
        spa.check_sizes()
        flags = spa.processing_flags

        assert flags.has_background is True and flags.fft is False
        # Padding after a single mask is not a second mask.
        assert flags.element_multiplied_or_divided is (None if masks == 1 else True)
        assert flags.raw == data[:12]
        assert "has_background" in repr(flags)


def test_writing_short_processing_flags(tmp_path):
    flags = struct.pack("<HI", 1, 4) + bytes(2)
    path = spectrum(tmp_path, (SECTION_TYPES.PROCESSING_FLAGS, flags), (SECTION_TYPES.CUSTOM_INFO_1_2, b"\xff" * 728))

    with SPAFile(path) as spa:
        with pytest.raises(ValueError):
            spa.processing_flags.raw = bytes(12)
        with pytest.raises(ValueError):
            spa.processing_flags.element_multiplied_or_divided = True

        spa.processing_flags.raw = struct.pack("<HI", 1, 8) + bytes(2)
        assert spa.processing_flags.absorbance_or_log is True
        assert spa.custom_info.custom_info_1 == spa.active_sections[1].raw[:64].decode("cp1252")


@pytest.mark.parametrize("masks, size", [(2, 8), (2, 14), (0, 2)])
def test_processing_flags_of_another_size(tmp_path, masks, size):
    path = spectrum(tmp_path, (SECTION_TYPES.PROCESSING_FLAGS, struct.pack("<H", masks).ljust(size, b"\x00")))

    with pytest.raises(SizeMismatchError):
        only_payload(path)


@pytest.mark.parametrize("file_type", [FILE_TYPES.SPECTRUM, FILE_TYPES.EXPERIMENT])
@pytest.mark.parametrize("size", [*StepscanInfo.OLDER_SIZES, StepscanInfo.SIZE])
def test_stepscan(tmp_path, file_type, size):
    data = bytearray(StepscanInfo.SIZE)
    struct.pack_into("<HH", data, 0, 100, 80)
    struct.pack_into("<H", data, 0x4C, 32)
    struct.pack_into("<ff", data, 0x4E, 1.0, 128.0)
    block = info_block(INFO_TYPES.STEPSCAN, bytes(data[:size]))
    path = native_file(tmp_path, [(0x82, 0, block + bytes(-len(block) % 4))], file_type=file_type)

    with SPAFile(path, mode="rb") as spa:
        spa.check_sizes()
        info = spa.stepscan_meta

        assert (info.size, info.SettlingTime, info.IntegrationTime, info.SettlingFactorRange) == (size, 100, 80, 32)
        assert info.SampleSpacing == (1.0 if size > 0x4E else None)
        assert info.Resolution == (128.0 if size == 0x56 else None)


@pytest.mark.parametrize("info_type", list(PARAMETER_SETS))
def test_parameter_sets_may_end_anywhere(tmp_path, info_type):
    cls = PARAMETER_SETS[info_type]
    end = max(field.end for _, field in cls.fields())

    for size in sorted({2, *(field.end for _, field in cls.fields()), end + 40}):
        block = struct.pack("<HI", info_type, size) + bytes(size)

        with SPAFile(native_file(tmp_path, [(0x82, 0, block)]), mode="rb") as spa:
            spa.check_sizes()
            payload = spa.active_sections[0].payload.payload
            assert all((getattr(payload, name) is None) == (field.end > size) for name, field in cls.fields()
                       if type(field).__module__.startswith("spa_parse.binary"))


def test_info_type_zero(tmp_path):
    # The owning object's class tells what the block is.
    data = bytearray(486)
    struct.pack_into("<ffI", data, 0x44, 20.0, 1.0, 10)
    block = struct.pack("<HI", 0, len(data)) + data
    path = native_file(tmp_path, [(0x82, INFO_TYPES.SERIES_COLLECT_PARAMETERS << 16, block)])

    with SPAFile(path, mode="rb") as spa:
        spa.check_sizes()
        assert spa.info_types == [INFO_TYPES.SERIES_COLLECT_PARAMETERS]
        settings = spa.series_collect_parameters
        assert (settings.TotalTime, settings.StepSize, settings.NumBkgScans) == (20.0, 1.0, 10)


@pytest.mark.parametrize("size", [374, 890, 892])
def test_quant_header(tmp_path, size):
    blocks = quant_blocks()
    blocks[0] = (0x98, 0, 0, blocks[0][3].ljust(size, b"\x00")[:size])

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        spa.check_sizes()
        header = spa.quant_method.header
        assert header.NumStandards == 3
        assert {name for name, field in QuantMethodHeader.fields() if getattr(header, name) is None} == {
            name for name, field in QuantMethodHeader.fields() if field.end > size}


# The sizes in OMNIC's own files, and what the newest known version writes.
@pytest.mark.parametrize("size", [228, 272, 364, 372, 2472, 2492, 2508, 2520, 2540, 2650, 2940, 2982, 3100])
def test_quant_options(tmp_path, size):
    options = bytearray(3100)
    struct.pack_into("<H", options, 156, 1)
    struct.pack_into("<f", options, 0xA68, 2.5)
    options[0xA76:0xA7A] = b"mine"
    struct.pack_into("<I", options, 0xBA2, 7)
    blocks = quant_blocks()
    blocks[1] = (0x9F, 0, 0, bytes(options[:size]))

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        spa.check_sizes()
        found = spa.quant_method.options

        assert found.SaveArraysAsSingle is True
        assert found.ReferencePathlength == (2.5 if size > 2650 else None)
        assert found.MethodCopyright == ("mine" if size > 2650 else None)
        assert found.Unlock_UserBlock == (7 if size >= 2982 else None)
        assert all((getattr(found, name) is None) == (field.end > size) for name, field in QuantOptions.fields())


def test_quant_collection_and_numbers(tmp_path):
    collection = struct.pack("<3I6f3I2f2I3f3I", 2, 57, 57, 8, 100, 1, 1, 1, 1.256, 5, BENCH_TYPES.NICOLET_IS5, 9,
                             11749, 0, 0, 5, 4000, 12000, 3.857, 1, 16, 0).ljust(164, b"\x00")
    blocks = quant_blocks()[:12] + [
        (0x185, 0, 0, collection),
        (0x73, 0, 0, struct.pack("<HHI2H", 2, 1, 2, 3, 4)),
        # Two components; what follows is leftover memory.
        (0xC3, 0, 0, struct.pack("<8H", 1, 0, 9, 9, 9, 9, 9, 9)),
    ]
    path = container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD)

    with SPAFile(path, mode="rb") as spa:
        spa.check_sizes()
        method = spa.quant_method
        found = method.collection

        assert (found.NumScans, found.Resolution, found.BenchID) == (57, 8.0, BENCH_TYPES.NICOLET_IS5)
        assert (found.LaserFreq, found.FirstX, found.LastX) == (11749.0, 4000.0, 12000.0)
        assert (found.XAxisID, found.YAxisID, found.Field21) == (1, 16, 0)
        assert method["significant_digits"].values == (3, 4)
        assert method["component_types"].values == (1, 0)

    blocks[-1] = (0xC3, 0, 0, bytes(2))

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        assert spa.quant_method.header.NumComponents == 2
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()


def child_file(tmp_path, count=4):
    meta = bytearray(140)
    struct.pack_into("<IIIIff", meta, 0, 0, 2, 1, 17, 4000.0, 1000.0)
    info = struct.pack("<IIIfIf", count, 8, 0, 1.0, 1, 15798.0)
    values = struct.pack("<4f", 1, 2, 3, 4)

    return spectrum(
        tmp_path,
        (SECTION_TYPES.METADATA_SPECTRUM, bytes(meta)), (SECTION_TYPES.SPECTRUM, struct.pack("<2f", 5, 6)),
        (SECTION_TYPES.NEWER_LAYOUT_ZEROS, struct.pack("<IIi", 100, 0, -1).ljust(128, b"\x00")),
        (SECTION_TYPES.CHILD_2, values), (SECTION_TYPES.METADATA_CHILD_2, info),
        (SECTION_TYPES.SPLIT_SECOND_HALF, values), (SECTION_TYPES.METADATA_SPLIT_SECOND_HALF, info),
    )


def test_child_spectra(tmp_path):
    with SPAFile(child_file(tmp_path), mode="rb") as spa:
        spa.check_sizes()

        assert list(spa.child_2.values) == [1, 2, 3, 4] and list(spa.child_2.x) == [0, 1, 2, 3]
        assert spa.child_2_meta.number_of_scans == 8
        assert list(spa.split_second_half.x) == [4000, 3000, 2000, 1000]
        assert spa.child_4 is None and list(spa.spectrum.values) == [5, 6]
        assert (spa.ratio_state.ratio_mode, spa.ratio_state.sign_marker) == (100, -1)

    with SPAFile(child_file(tmp_path, count=5), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()


def test_child_spectra_in_hdf5(tmp_path):
    h5py = pytest.importorskip("h5py")
    from spa_parse.hdf5 import to_hdf5

    with h5py.File(to_hdf5(child_file(tmp_path), tmp_path / "children.h5")) as h5:
        assert h5["children/child_2"][:].tolist() == [1, 2, 3, 4]
        assert h5["children/split_second_half"].attrs["number_of_scans"] == 8
        assert h5["ratio_state"].attrs["ratio_mode"] == 100
        assert "raw" not in h5


def test_quant_keys_are_not_child_spectra(tmp_path):
    # 0x7B of a quant method and 0x17B of a spectrum share the low byte.
    path = native_file(tmp_path, [(0x7B, 0, bytes(28))], file_type=FILE_TYPES.QUANT_METHOD)

    with SPAFile(path, mode="rb") as spa:
        assert spa.active_sections[0].payload is None and spa.child_2_meta is None
