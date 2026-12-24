"""Series files (.srs): a synthetic one, and SpectroChemPy's six demo files (scripts/fetch_test_files.py --all)."""
import struct
from pathlib import Path

import pytest

from spa_parse import (
    DIMENSION_TYPES,
    SECTION_TYPES,
    SERIES_SECTION_TYPES,
    SERIES_TYPES,
    UNIT_TYPES,
    BinaryFormatError,
    SizeMismatchError,
    SPAFile,
    SRSFile,
    is_srs,
)

np = pytest.importorskip("numpy")

SAMPLES = sorted((Path(__file__).parent.parent / "test_files" / "omnic_groups" / "spectrochempy").rglob("*.srs"))
POINTS, SPECTRA = 5, 3


def meta(data_type=3, unit=17, xunit=1):
    data = bytearray(140)
    struct.pack_into("<4I2f", data, 0, data_type, POINTS, xunit, unit, 4000.0, 400.0)
    return bytes(data)


def descriptor(external=0, count=SPECTRA):
    data = bytearray(568)
    struct.pack_into("<12I", data, 0, 568 + 2 * 332, 1, 4, external, 0x12D, 0, 1, 7, 0, 140, 196, 292)
    data[0x30:0x34] = b"far\x00"
    struct.pack_into("<I", data, 0x234, 2)

    for kind, first, last, n, unit in ((0, 4000000, 400000, POINTS, 1), (2, 10, 30, count, 6)):
        dimension = bytearray(332)
        struct.pack_into("<IqqfII", dimension, 0, kind, first, last, 0.001, n, unit)
        data += dimension

    return bytes(data)


def spectra():
    return [[row + column / 10 for column in range(POINTS)] for row in range(SPECTRA)]


def series_file(tmp_path, external=0, count=SPECTRA, drop=(), extra=b""):
    info = bytearray(264)
    struct.pack_into("<H", info, 0, SERIES_TYPES.TGA_IR)
    info[2:5] = b"run"
    struct.pack_into("<I", info, 0x5A, SPECTRA)

    data = meta() + bytes(56)
    for i, values in enumerate(spectra()):
        data += struct.pack("<2I2f64s2fIfI", 4, (i + 1) * 600, 25.0, 760.0, f"spectrum {i}".encode(), 0, 0, 12, 1.5, i % 2)
        data += struct.pack(f"<{POINTS}f", *values)

    header = bytearray(1194)
    header[32:41] = b"Area: all"
    blocks = [
        (0x02, 1, 0, meta()), (0x6A, 1, 0, bytes(56)), (0x145, 1, 0, bytes(info)),
        (0x02, 0, 0, meta(2, 15)), (0x03, 0, 0, struct.pack("<5f", *range(5))), (0x6B, 0, 0, b"background".ljust(264, b"\x00")),
        (0x01, 7, 0, b"freed"),
        (0x12C, 1, 0, descriptor(external, count)), (0x12D, 1, 0, data + extra),
        (0x70, 2, 0, struct.pack("<3f", 1, 2, 3)), (0x82, 0, 0x290002, struct.pack("<HI", 0x29, 1194) + bytes(header)),
    ]
    blocks = [block for block in blocks if block[0] not in drop]

    table, body, start = b"", b"", 304 + 22 * 16
    for key, index, sub, block in blocks:
        table += struct.pack("<HQ3I", key, start + len(body), len(block), index, sub)
        body += block

    head = (b"Spectral Exte File\r\n".ljust(30, b"\x00") + bytes(256) + b"\x1a\x00"
            + struct.pack("<HHHHII", 11, 521, 1, len(blocks), 0, 0))
    path = tmp_path / "series.srs"
    path.write_bytes(head + table.ljust(22 * 16, b"\x00") + body)
    return path


def test_synthetic_series(tmp_path):
    path = series_file(tmp_path)
    assert is_srs(path)

    with SRSFile(path) as srs:
        srs.check_sizes()
        assert (srs.title, len(srs), srs.info.series_type) == ("run", 3, SERIES_TYPES.TGA_IR)
        assert srs.y_unit is UNIT_TYPES.ABSORBANCE

        x, times, values = srs.to_numpy()
        assert x.tolist() == [400.0, 1300.0, 2200.0, 3100.0, 4000.0]      # ascending
        assert np.allclose(times, [0.1, 0.2, 0.3])
        assert np.allclose(values, spectra()) and values.dtype == np.float32

        record = srs.records[1]
        assert (record.title, record.number_of_scans, record.detector_id, record.direction) == ("spectrum 1", 4, 12, 1)
        assert (record.temperature, record.pressure, record.time) == (25.0, 760.0, 0.2)
        assert np.allclose(record.values, spectra()[1]) and record.x == srs.x

        z = srs.descriptor.dimension(DIMENSION_TYPES.Z)
        assert (z.count, z.unit) == (3, UNIT_TYPES.TIME_MINUTES) and z.last == pytest.approx(0.03)

        background, = srs.backgrounds
        assert background.title == "background"
        assert background.spectrum.x[0] == 400.0 and background.spectrum.values[0] == 0.0

        profile, = srs.profiles
        assert (profile.index, profile.title, profile.values.tolist()) == (2, "Area: all", [1.0, 2.0, 3.0])
        assert srs.gram_schmidt is None and srs.basis_vectors == []

        assert srs.sections[6].is_free and len(srs.active_sections) == 10


def test_what_is_rejected(tmp_path):
    with pytest.raises(BinaryFormatError, match="older series"):
        SRSFile(series_file(tmp_path, drop=(0x12D,)))
    with pytest.raises(BinaryFormatError, match="another file: 'far'"):
        SRSFile(series_file(tmp_path, external=1))
    with pytest.raises(BinaryFormatError, match="SRSFile"):
        SPAFile(series_file(tmp_path), mode="rb")

    for options in (dict(count=4), dict(extra=bytes(8))):
        with SRSFile(series_file(tmp_path, **options)) as srs, pytest.raises(SizeMismatchError):
            srs.check_sizes()


def test_hdf5(tmp_path):
    h5py = pytest.importorskip("h5py")
    from spa_parse.hdf5 import to_hdf5, to_hdf5_collection

    path = series_file(tmp_path)

    with h5py.File(to_hdf5(path, tmp_path / "series.h5")) as h5:
        assert np.allclose(h5["series/values"], spectra())
        assert h5["series/x"][0] == 400.0 and np.allclose(h5["series/time"], [0.1, 0.2, 0.3])
        assert h5["series/records"]["title"][2] == b"spectrum 2"
        assert h5["background/0/spectrum"].attrs["x_first"] == 400.0
        assert h5["profiles/2/values"][:].tolist() == [1.0, 2.0, 3.0]
        assert len(h5["sections"]) == 11 and all(row["path"].decode() in h5 for row in h5["sections"])

    with h5py.File(to_hdf5_collection([path], tmp_path / "all.h5")) as h5:
        assert np.allclose(h5["series/series/values"], spectra())


def test_plot_and_command_line(tmp_path, capsys):
    pytest.importorskip("matplotlib")
    from spa_parse.__main__ import main
    from spa_parse.plot import plot_spa

    path = series_file(tmp_path)
    assert len(plot_spa(path, save=tmp_path / "series.png")) == 2
    assert main([str(path)]) == 0

    out = capsys.readouterr().out
    assert "TGA_IR" in out and "profile 2: 'Area: all'" in out


# -- SpectroChemPy's demo files ------------------------------------------------

@pytest.fixture(params=SAMPLES, ids=lambda path: path.stem)
def srs(request):
    with SRSFile(request.param) as srs:
        yield srs


def test_samples(srs):
    srs.check_sizes()
    info = srs.info

    assert len(srs) == info.max_spectra
    assert isinstance(info.series_type, SERIES_TYPES)
    assert info.dimensions == 1

    # The record times are the range of the series, to its 1/100 s.
    assert srs.times[0] == pytest.approx(info.min_range, abs=3e-4)
    assert srs.times[-1] == pytest.approx(info.max_range, abs=3e-4)

    # The metadata is stored twice; only the fields OMNIC does not copy differ.
    first, second = srs._header.spectrum_meta, srs.spectrum_meta
    differ = {name for name, _ in type(first).fields() if getattr(first, name) != getattr(second, name)}
    assert differ <= {"old_y_units", "old_type"}

    assert srs.backgrounds and srs.profiles
    for profile in srs.profiles:
        assert profile.title
        assert profile.header.NumDataPts == len(srs)


def test_bands_are_where_they_belong(srs):
    """Ascending wavenumbers, whatever the descriptor's endpoints say."""
    if srs.is_interferogram:
        pytest.skip("interferograms")

    x, _, values = srs.to_numpy()

    def peak(low, high, spectrum):
        inside = (x > low) & (x < high)
        return x[inside][np.argmax(spectrum[inside])]

    change = np.abs(values - np.median(values, axis=0)).max(axis=0)
    name = Path(srs.filepath).stem

    if name == "TGA_demo":                            # ammonia
        assert peak(900, 1000, change) == pytest.approx(966, abs=3)
    elif name == "TGAIR-unreadable":                  # the CO2 bending mode
        assert peak(500, 900, change) == pytest.approx(668, abs=3)
    elif name == "GC_Demo":                           # C-H stretching is the strongest
        assert 2850 < peak(700, 3900, change) < 3000


def test_background_is_ascending_too(srs):
    """Water vapour makes the single beam rough around 1600 and 3750 cm-1, not at the mirrored positions."""
    background = srs.backgrounds[0]

    if background.spectrum_meta.xunit != UNIT_TYPES.WAVENUMBERS_CM1:
        pytest.skip("an interferogram")

    x, y = background.spectrum.to_numpy()

    def roughness(low, high):
        inside = (x > low) & (x < high)
        return np.std(np.diff(y[inside], 2)) / y[inside].mean()

    low, high = x[0], x[-1]
    assert low < high
    assert roughness(1450, 1800) > 2 * roughness(low + high - 1800, low + high - 1450) or \
        roughness(3600, 3900) > 2 * roughness(low + high - 3900, low + high - 3600)


def test_area_profile(srs):
    """OMNIC's own band area follows from the spectra."""
    areas = [profile for profile in srs.profiles if profile.title.startswith("Area: 1750 - 1150")]

    if not areas:
        pytest.skip("no area profile")

    x, _, values = srs.to_numpy()
    inside = (x >= 1150) & (x <= 1750)
    area = values[:, inside].astype(float).sum(axis=1) * (x[1] - x[0])

    assert np.corrcoef(area, areas[0].values)[0, 1] > 0.98
    assert np.corrcoef(values[:, ::-1][:, inside].sum(axis=1), areas[0].values)[0, 1] < 0.5


def test_gram_schmidt_profile(srs):
    """What is left of each interferogram outside the basis is the profile."""
    profiles = [profile for profile in srs.profiles if profile.title.startswith("Gram-Schmidt")]

    if not profiles:
        pytest.skip("no Gram-Schmidt profile")

    basis = np.array([vector.values for vector in srs.basis_vectors], dtype=float)

    # Leftover memory instead of the first values: denormal or nearly so.
    if (np.abs(basis[:, :3]) < 1e-30).all():
        pytest.skip("the start of the basis vectors is missing")

    basis = np.linalg.qr(basis.T)[0].T
    rows = srs.gram_schmidt.to_numpy().astype(float)
    rest = np.sqrt(((rows - rows @ basis.T @ basis) ** 2).sum(axis=1))

    assert np.allclose(rest, profiles[0].values, rtol=1e-4)


def test_direction_follows_the_scan(srs):
    """Bidirectional series alternate, with the sign of the centreburst."""
    directions = [record.direction for record in srs.records]

    if not any(directions):
        pytest.skip("one direction")

    assert set(directions) == {0, 1}
    assert all((record.peak_height < 0) == bool(record.direction) for record in srs.records)
    assert len(srs.backgrounds) == 2


def test_every_block_is_known(srs):
    for section in srs.active_sections:
        assert isinstance(section.type, (SECTION_TYPES, SERIES_SECTION_TYPES))
        assert section.payload is not None or section.type == SERIES_SECTION_TYPES.SERIES_DATA
