"""Quant methods, menus and toolbars, wheel positions, report fields and signatures."""
import os
import struct

import pytest

from spa_parse import (
    FILE_TYPES,
    INFO_TYPES,
    QUANT_BLOCKS,
    REPORT_FIELD_TYPES,
    SizeMismatchError,
    SPAFile,
)

from test_native_files import native_file, native_paths

np = pytest.importorskip("numpy")


def container(tmp_path, blocks, file_type):
    """blocks: (key, key_index, index_long, payload)."""
    path = native_file(tmp_path, [(key, sub, data) for key, _, sub, data in blocks], file_type=file_type)
    data = bytearray(path.read_bytes())

    for i, (_, index, _, _) in enumerate(blocks):
        struct.pack_into("<H", data, 0x130 + 16 * i + 0x0A, index)

    path.write_bytes(data)
    return path


def array(rows, columns, code, values, slack=4):
    return struct.pack(f"<HHI{len(values)}{code}", rows, columns, len(values), *values) + bytes(slack)


def strings(*texts):
    data = b"".join(text.encode() + b"\x00" for text in texts)
    return struct.pack("<HH", len(texts), len(data)) + data


def quant_blocks(single=True):
    header = bytearray(890)
    struct.pack_into("<4HfI", header, 0, 31, 2, 3, 1, 1.928, 4)
    options = bytearray(2650)
    struct.pack_into("<H", options, 156, single)
    struct.pack_into("<H", options, 228, 12)
    code = "f" if single else "d"
    region = [109, 6, 0, 0, 408.0, 0, 586.0, 0, 1, 0, 0, 0, 0]

    return [
        (0x98, 0, 0, bytes(header)), (0x9F, 0, 0, bytes(options)),
        (0x0D, 0, 0, strings("water", "CO2")), (0x23, 0, 0, strings("ppm", "")),
        (0x0E, 0, 0, array(3, 2, code, range(6))), (0x0F, 0, 0, array(1, 13, code, region)),
        (0xBD, 0, 0, array(1, 1, code, [10.0])), (0xBD, 1, 0, array(1, 1, code, [0.5])),
        (0x7F, 0, 0, array(3, 1, "H", [1, 0, 2], slack=6)), (0xA0, 2, 0, array(1, 1, "I", [7])),
        (0x99, 0, 0, struct.pack("<5H", 2, 25, 24, 32, 31)),
        (0x22, 0, 0, struct.pack("<HH13f3f", 0, 3, *region, 1.0, 2.0, 3.0)),
        (0x83, 0, 0, bytes(4) + b"a method\x00\x00\x00\x00"),
        (0x01, 0, 0, b"freed"),
    ]


@pytest.mark.parametrize("single", [True, False])
def test_quant_method(tmp_path, single):
    with SPAFile(container(tmp_path, quant_blocks(single), FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        spa.check_sizes()
        method = spa.quant_method

        assert (method.header.MethodType, method.header.NumStandards, method.header.NumPoints) == (31, 3, 4)
        assert method.options.PCRSpecial == 12 and method.is_single is single
        assert (method.components, method.units, method.description) == (["water", "CO2"], ["ppm", ""], "a method")
        assert method.composites == []

        concentrations = method["concentrations"].to_numpy()
        assert concentrations.tolist() == [[0, 1], [2, 3], [4, 5]]
        assert concentrations.dtype == (np.float32 if single else np.float64)

        region, = method.regions
        assert (region.start, region.end, region.component, region.measurement) == (408.0, 586.0, 1, 109)

        # The same key, told apart by the index number.
        assert method["uncertainty_limits"].values == (10.0,) and method["critical_rmse"].values == (0.5,)
        assert method["standard_usage"].values == (1, 0, 2)
        assert method["deleted_standard_index"].values == (7,)
        assert (method.factors.used, method.factors.maximum) == ((25, 24), (32, 31))

        if single:
            assert method.pathlength.values == (1.0, 2.0, 3.0)

        assert "loadings" not in method and "regions" in method
        with pytest.raises(KeyError):
            method["loadings"]


def test_quant_sizes_are_checked(tmp_path):
    blocks = quant_blocks()
    blocks[4] = (0x0E, 0, 0, array(3, 2, "f", range(6), slack=0)[:-4])

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()


def test_other_files_have_no_quant_method(tmp_path):
    with SPAFile(native_file(tmp_path, []), mode="rb") as spa:
        assert spa.quant_method is None
        assert (spa.menu_items, spa.toolbar_buttons, spa.wheels, spa.report_fields) == ([], [], {}, [])


def test_configuration(tmp_path):
    def item(size, *fields):
        data = bytearray(size)
        for offset, value in fields:
            data[offset:offset + len(value)] = value
        return bytes(data)

    def head(*numbers):
        return 0, struct.pack(f"<{len(numbers)}H", *numbers)

    blocks = [
        (0xA1, 1, 0, item(8, head(0, 2001, 1))),
        (0xA1, 2, 0, item(0x158, head(4, 2501, 1), (6, b"View Library"), (0x56, b"[invoke ViewLibrary]"))),
        (0xA2, 1, 0, item(0x158, head(0, 2204, 0), (6, b"Collback"), (0x106, b"Collect Background..."))),
        (0xA2, 2, 0, item(0x258, head(4, 2766, 0, 3), (8, b"Mine"), (0x108, b"Tip"), (0x158, b"[AdvancedATR]"))),
        (0xAD, 1, 0, item(16, head(0, 0, 0, 24, 24, 2, 1))),
    ]

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.CONFIGURATION), mode="rb") as spa:
        spa.check_sizes()
        state, added = spa.menu_items
        assert (state.id, state.flags, state.name, state.command) == (2001, 1, None, None)
        assert (added.name, added.command) == ("View Library", "[invoke ViewLibrary]")

        standard, custom = spa.toolbar_buttons
        assert (standard.name, standard.tooltip, standard.command) == ("Collback", "Collect Background...", None)
        assert (custom.name, custom.tooltip, custom.command, custom.image) == ("Mine", "Tip", "[AdvancedATR]", 3)

        toolbar = spa.active_sections[4].payload
        assert (toolbar.width, toolbar.style, toolbar.toggle) == (24, 2, 1)

    # In another kind of file these keys mean something else.
    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        assert spa.active_sections[0].payload is None and spa.menu_items == []


def test_wheels_and_report_fields(tmp_path):
    def field(field_id, kind):
        data = bytearray(204)
        struct.pack_into("<hH", data, 0, field_id, kind)
        return struct.pack("<HI", INFO_TYPES.REPORT_FIELD_PARAMETERS, 204) + bytes(data) + bytes(2)

    blocks = [
        (0x82, 0, 0x740000, field(0, REPORT_FIELD_TYPES.TEXT)), (0x04, 0, 0, b"Title:\x00\x00"),
        (0x82, 0, 0x740001, field(9, REPORT_FIELD_TYPES.METAFILE)), (0x95, 1, 0, b"\x01\x00\x09\x00"),
        (0x82, 0, 0x740002, field(1, REPORT_FIELD_TYPES.QUANT)),
        (0x82, 0, 0x400000, struct.pack("<I40s", 3, b"ValidationWheel")),
    ]

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.EXPERIMENT), mode="rb") as spa:
        spa.check_sizes()
        assert spa.wheels == {"ValidationWheel": 3}
        assert [(f.FieldType, contents) for f, contents in spa.report_fields] == [
            (REPORT_FIELD_TYPES.TEXT, "Title:"), (REPORT_FIELD_TYPES.METAFILE, b"\x01\x00\x09\x00"),
            (REPORT_FIELD_TYPES.QUANT, None),
        ]
        assert INFO_TYPES.REPORT_FIELD_PARAMETERS in spa.info_types and len(spa.info_types) == 3


def test_signature(tmp_path):
    text = "By: A. Nalyst\r\nReason: Review".encode("utf-16-le")
    blocks = [
        (0xC7, 0, 0, struct.pack("<HHI", 1, 100, 4) + b"sign" + struct.pack("<I", 3) + b"key" + bytes(5)),
        (0xD6, 0, 0, struct.pack("<I", len(text)) + text),
    ]

    with SPAFile(container(tmp_path, blocks, FILE_TYPES.QUANT_METHOD), mode="rb") as spa:
        signature, shown = (section.payload for section in spa.active_sections)
        assert (signature.signature, signature.public_key) == (b"sign", b"key")
        assert shown.text == "By: A. Nalyst\r\nReason: Review"


def test_hdf5_and_plot(tmp_path):
    h5py = pytest.importorskip("h5py")
    from spa_parse.hdf5 import to_hdf5

    path = container(tmp_path, quant_blocks(), FILE_TYPES.QUANT_METHOD)

    with h5py.File(to_hdf5(path, tmp_path / "method.h5")) as h5:
        method = h5["quant_method"]
        assert method["concentrations"][:].tolist() == [[0, 1], [2, 3], [4, 5]]
        assert method["components"][:].tolist() == [b"water", b"CO2"]
        assert method["options"].attrs["PCRSpecial"] == 12

    pytest.importorskip("matplotlib")
    from spa_parse.plot import plot_spa

    assert plot_spa(path)


def test_omnic_installation():
    if not os.environ.get("OMNIC_NATIVE_DIR"):
        pytest.skip("needs OMNIC_NATIVE_DIR, the directories of an OMNIC installation")

    known = {key for key, _ in QUANT_BLOCKS}
    methods = 0

    for path in native_paths():
        with SPAFile(path, mode="rb") as spa:
            method = spa.quant_method

            if spa.kind == FILE_TYPES.CONFIGURATION:
                assert all(item.id for item in spa.menu_items)
                assert all(button.tooltip is not None for button in spa.toolbar_buttons)

            if method is None:
                continue

            methods += 1
            header = method.header
            method.check_sizes()
            assert known & {section.key for section in spa.active_sections}
            assert len(method.components) == header.NumComponents
            assert len(method.regions) == header.NumRegions

            if "concentrations" in method:
                block = method["concentrations"]
                assert (block.rows, block.columns) == (header.NumStandards, header.NumComponents)
            if "standards" in method:
                assert method["standards"].columns == header.NumPoints
            if "loadings" in method:
                loadings, scores = method["loadings"], method["scores"]
                assert (loadings.rows, scores.rows) == (header.NumPoints, header.NumStandards)
                assert loadings.columns == scores.columns == method.factors.maximum[0]

                variance = np.asarray(method["cumulative_variance"].values)
                assert variance[0] == 0 and (np.diff(variance) >= -1e-3).all() and variance[-1] <= 100.001

    assert methods
