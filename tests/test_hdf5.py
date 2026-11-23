"""Tests for spa_parse.hdf5 (skipped without h5py)."""
import struct

import numpy as np
import pytest

h5py = pytest.importorskip("h5py")

from conftest import MODIFIED_FILES, SPA_PATHS, TEST_FILES, spa_id
from test_structs import annotation_record, annotation_section, info_section, section_file, spectrum_meta_bytes

from spa_parse import INFO_TYPES, SECTION_TYPES, SizeMismatchError, SPAFile, UNIT_TYPES
from spa_parse.hdf5 import FORMAT, LAYOUT_VERSION, to_hdf5, to_hdf5_collection


OUTPUT = TEST_FILES / "hdf5"
UNKNOWN_KEY = 0x0B


def enum_name(attrs, name):
    """The enum member name stored with an attribute."""
    mapping = h5py.check_enum_dtype(attrs.get_id(name).dtype)
    return {v: k for k, v in mapping.items()}[attrs[name]]


def synthetic_file(tmp_path, title_points=5, scale=1.0):
    values = [scale * v for v in (0.1, 0.5, 0.9, 0.4, 0.2)][:title_points]
    meta = spectrum_meta_bytes(
        spectrum_points=len(values), xunit=UNIT_TYPES.WAVENUMBERS_CM1,
        dataunit=UNIT_TYPES.ABSORBANCE, wavenumber_max=4000.0, wavenumber_min=400.0,
    )
    peak = annotation_section([annotation_record(0x1008, 1300.0, 1300.0, 0.95, b"1300 peak")])

    return section_file(tmp_path, [
        (SECTION_TYPES.METADATA_SPECTRUM, meta),
        (SECTION_TYPES.SPECTRUM, struct.pack(f"<{len(values)}f", *values)),
        (SECTION_TYPES.PROCESSING_FLAGS, bytes.fromhex("02 00 0c 00 00 10 80 00 00 00 00 00")),
        (SECTION_TYPES.BASIC_ANNOTATIONS, peak),
        (SECTION_TYPES.USER_TEXT_COMMENT_BOX, b"first line\x00second line\x00".ljust(24, b"\x00")),
        (SECTION_TYPES.EXPERIMENT_INFORMATION, info_section(INFO_TYPES.LASERFREQ, struct.pack("<f", 15798.0))),
        (UNKNOWN_KEY, b"\x01\x02\x03\x04"),
    ]), values


def test_synthetic_round_trip(tmp_path):
    path, values = synthetic_file(tmp_path)
    target = to_hdf5(path, tmp_path / "out.h5")

    with h5py.File(target) as f, SPAFile(path, mode="rb") as spa:
        assert f.attrs["format"].decode() == FORMAT
        assert f.attrs["layout_version"] == LAYOUT_VERSION
        assert f.attrs["title"].decode() == "synthetic"
        assert f.attrs["source_size"] == path.stat().st_size

        # logical order of the top-level groups
        assert list(f.keys()) == ["spectrum", "spectrum_meta", "instrument", "experiment",
                                  "text", "annotations", "raw", "sections"]

        assert np.array_equal(f["spectrum"][()], np.asarray(values, dtype="f4"))
        assert f["spectrum"].attrs["x_first"] == 4000.0
        assert enum_name(f["spectrum"].attrs, "y_unit") == "ABSORBANCE"
        assert enum_name(f["spectrum_meta"].attrs, "xunit") == "WAVENUMBERS_CM1"

        # Every enum attribute is followed by its string form.
        meta_attrs = f["spectrum_meta"].attrs
        names = list(meta_attrs)
        assert names[names.index("xunit") + 1] == "xunit_name"
        assert meta_attrs["xunit_name"].decode() == "WAVENUMBERS_CM1"
        assert meta_attrs["dataunit_name"].decode() == "ABSORBANCE"
        assert f["spectrum"].attrs["y_unit_name"].decode() == "ABSORBANCE"
        # Computed properties are stored after the fields.
        with SPAFile(path, mode="rb") as check:
            for name in ("measurement_time", "resolution", "opd_step", "laser_wavelength_um", "level_of_zeropadding"):
                assert meta_attrs[name] == getattr(check.spectrum_meta, name), name
        assert names.index("measurement_time") > names.index("measurement_time_cs")
        assert f["spectrum"].compression == "gzip"

        flags = f["instrument/processing_flags"].attrs
        assert bool(flags["absorbance_or_log"]) and bytes(flags["raw"]) == spa.processing_flags.raw

        laser = f["experiment/laserfreq"].attrs
        assert enum_name(laser, "info_type") == "LASERFREQ" and laser["laser_frequency"] == 15798.0

        assert f["text/comment"][()].decode() == "first line\r\nsecond line"

        row = f["annotations"][0]
        assert row["text"].decode() == "1300 peak" and row["x"] == 1300.0 and np.isnan(row["area_start"])
        assert row["type_name"].decode() == "CURSOR"
        assert f["sections"][0]["type_name"].decode() == "METADATA_SPECTRUM"
        assert f["sections"][-1]["type_name"].decode() == f"UNKNOWN ({UNKNOWN_KEY})"
        assert f.attrs["source_name"].decode() == path.name

        sections = f["sections"][()]
        assert [r["index"] for r in sections] == list(range(len(spa.active_sections)))
        paths = [r["path"].decode() for r in sections]
        assert paths[0] == "/spectrum_meta" and paths[-1] == f"/raw/06_KEY_{UNKNOWN_KEY:02X}"
        assert bytes(f[paths[-1]][()]) == b"\x01\x02\x03\x04"


def test_existing_target_needs_overwrite(tmp_path):
    path, _ = synthetic_file(tmp_path)
    target = to_hdf5(path, tmp_path / "out.h5")

    with pytest.raises(FileExistsError):
        to_hdf5(path, target)

    to_hdf5(path, target, overwrite=True)


def test_damaged_file_writes_nothing(tmp_path):
    name = next(iter(MODIFIED_FILES))
    path = next((p for p in SPA_PATHS if spa_id(p) == name), None)

    if path is None:
        pytest.skip("modified sample not present")

    target = tmp_path / "damaged.h5"

    with pytest.raises(SizeMismatchError):
        to_hdf5(path, target)

    assert not target.exists() and not list(tmp_path.iterdir())


def test_plugin_compression(tmp_path):
    pytest.importorskip("hdf5plugin")
    path, values = synthetic_file(tmp_path)

    for compression in ("zstd", "blosc2", "lz4"):
        target = to_hdf5(path, tmp_path / f"{compression}.h5", compression=compression)

        with h5py.File(target) as f:
            assert np.array_equal(f["spectrum"][()], np.asarray(values, dtype="f4"))


def test_unknown_compression(tmp_path):
    path, _ = synthetic_file(tmp_path)

    with pytest.raises(ValueError):
        to_hdf5(path, tmp_path / "x.h5", compression="bogus")


def test_collection_keeps_each_file_separate(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first, values = synthetic_file(tmp_path / "a", scale=1.0)
    second, _ = synthetic_file(tmp_path / "b", title_points=4, scale=2.0)

    target = to_hdf5_collection([first, second], tmp_path / "set.h5")

    with h5py.File(target) as f:
        assert bool(f.attrs["collection"]) and f.attrs["count"] == 2
        assert list(f.keys()) == ["files", "synthetic", "synthetic_2"]
        assert f["synthetic/spectrum"].shape == (5,) and f["synthetic_2/spectrum"].shape == (4,)
        assert f["synthetic_2/spectrum_meta"].attrs["spectrum_points"] == 4
        assert f["synthetic/spectrum"][2] == np.float32(0.9)

        files = f["files"][()]
        assert [r["group"].decode() for r in files] == ["synthetic", "synthetic_2"]
        assert [r["source_path"].decode() for r in files] == ["a/synthetic.SPA", "b/synthetic.SPA"]
        assert f["synthetic_2"].attrs["source_name"].decode() == "synthetic.SPA"
        assert f["synthetic_2"].attrs["source_path"].decode() == "b/synthetic.SPA"


# Real samples (the plot subset, without the damaged file); output kept in
# test_files/hdf5/ for inspection.
SUBSET = [
    "PEM/ATR.SPA",
    "Enamel_African_ungulates/FTIR spectra/BlackWB1_01.SPA",
    "16-45-07 2025 (GMT+01-00) - Input Ba.SPA",
    "Raman Spectroscopy 1.SPA",
    "spectrochempy/interfero.SPA",
    "repod/0D2C0O/FTIR/SiO2.SPA",
    "pricebenjamin/113-degC/11301_2-16.SPA",
    "repod/K7WUSF",   # first file: short DetectorDC record
]


@pytest.mark.parametrize("name", SUBSET)
def test_real_samples(name):
    path = next((p for p in SPA_PATHS if name in spa_id(p)), None)

    if path is None:
        pytest.skip(f"{name} not present")

    target = OUTPUT / spa_id(path)
    target = to_hdf5(path, target.with_name(target.name + ".h5"), overwrite=True)

    # Never much larger than the SPA (fixed HDF5 overhead), usually smaller.
    assert target.stat().st_size <= path.stat().st_size + 64 * 1024

    with h5py.File(target) as f, SPAFile(path, mode="rb") as spa:
        assert np.array_equal(f["spectrum"][()], np.asarray(spa.spectrum.values, dtype="f4"))

        for kind, data in (("sample", spa.ifg), ("background", spa.ifg_bg)):
            if data is not None:
                dataset = f[f"interferograms/{kind}"]
                assert np.array_equal(dataset[()], np.asarray(data.values, dtype="f4"))
                assert dataset.attrs["peak_index"] == data.peak_index

        meta = f["spectrum_meta"].attrs
        for field_name, _ in type(spa.spectrum_meta).fields():
            value = getattr(spa.spectrum_meta, field_name)
            stored = meta[field_name]
            if isinstance(value, float):
                assert stored == np.float32(value) or (np.isnan(stored) and np.isnan(value)), field_name
            else:
                assert int(stored) == int(value), field_name

        bench = f["instrument/bench"].attrs
        assert int(bench["detector"]) == int(spa.bench_optics.detector)

        if spa.description_history is not None:
            assert f["text/history"][()].decode() == spa.description_history.text

        paths = [r["path"].decode() for r in f["sections"][()]]
        assert len(paths) == len(spa.active_sections) and all(p in f for p in paths)


def test_bulk_collection():
    """A real dataset in one HDF5: many folders reuse the same file names."""
    folder = TEST_FILES / "zenodo" / "7921117"
    paths = sorted(p for p in SPA_PATHS if folder in p.parents)

    if len(paths) < 10:
        pytest.skip("zenodo 7921117 not present (fetch_test_files.py --all)")

    target = to_hdf5_collection(paths, OUTPUT / "bulk_zenodo_7921117.h5", overwrite=True)

    with h5py.File(target) as f:
        files = f["files"][()]
        assert f.attrs["count"] == len(paths) == len(files)

        groups = [r["group"].decode() for r in files]
        assert len(set(groups)) == len(groups)          # duplicate stems made unique
        assert list(f.keys()) == ["files"] + groups      # index first, then input order

        for row, path in zip(files, paths):
            group = f[row["group"].decode()]
            relative = path.relative_to(folder).as_posix()

            assert row["source_name"].decode() == path.name == group.attrs["source_name"].decode()
            assert row["source_path"].decode() == relative == group.attrs["source_path"].decode()

            with SPAFile(path, mode="rb") as spa:
                assert np.array_equal(group["spectrum"][()], np.asarray(spa.spectrum.values, dtype="f4"))
                assert group["spectrum_meta"].attrs["measurement_time"] == spa.spectrum_meta.measurement_time

        # Far smaller than the SPA files together.
        assert target.stat().st_size < sum(p.stat().st_size for p in paths)
