"""Group files (.spg) and saved reports: SPAFile.spectra.

Synthetic files, and the samples in test_files/omnic_groups/ (scripts/fetch_test_files.py --all)."""
import struct

import pytest

from conftest import TEST_FILES

from spa_parse import FILE_TYPES, SECTION_TYPES, SPAFile
from spa_parse.binary import BinaryFormatError
from spa_parse._optional import import_optional_dependency

GROUPS = TEST_FILES / "omnic_groups"
GROUP_PATHS = sorted(p for p in GROUPS.rglob("*") if p.suffix.lower() == ".spg")
MEMBERS = {
    "wodger.spg": 2,
    "CO@Mo_Al2O3.SPG": 19,
    "nh4y-activation.spg": 55,
    "omnic_installer_92eae4ca.SPG": 17,
    "d-BAX to 9_1 POPC_TOCL_ATR_FTIR_Data.SPG": 8,
    "h-BAX to 9_1 POPC_TOCL_ATR_FTIR_Data.SPG": 11,
}


@pytest.fixture(params=GROUP_PATHS, ids=lambda path: path.name)
def group_path(request):
    return request.param


def group_file(tmp_path, entries, file_type=FILE_TYPES.GROUP, version=521):
    """entries: (key, key_index, index_long, payload)."""
    header = (
        b"Spectral Data File\r\n".ljust(30, b"\x00") + b"the group".ljust(256, b"\x00") + b"\x1a\x00"
        + struct.pack("<HHHHII", file_type, version, 2, len(entries), 0, 0)
    )
    offset, table, body = 0x130 + 512, b"", b""

    for key, key_index, index_long, payload in entries:
        table += struct.pack("<HIIHI", key, offset + len(body), len(payload), key_index, index_long)
        body += payload

    path = tmp_path / "group.spg"
    path.write_bytes(header + table.ljust(512, b"\x00") + body)
    return path


def meta(points, x_max, x_min):
    data = bytearray(140)
    struct.pack_into("<IIIff", data, 4, points, 1, 17, x_max, x_min)
    return bytes(data)


def title(text, seconds=0, hundredths=0):
    return text.ljust(256, b"\x00") + struct.pack("<II", seconds, hundredths)


def floats(*values):
    return struct.pack(f"<{len(values)}f", *values)


def two_members(tmp_path, **kwargs):
    return group_file(tmp_path, [
        (0x02, 0, 0, meta(3, 4000, 2000)), (0x6B, 0, 0, title(b"first", 86400, 12)), (0x03, 0, 0, floats(1, 2, 3)),
        (0x02, 1, 0, meta(5, 900, 500)), (0x6B, 1, 0, title(b"second")), (0x03, 1, 0, floats(5, 6, 7, 8, 9)),
        # The interferograms follow all members; here in the opposite order.
        (0x66, 1, 0, floats(0, 1)), (0x64, 1, 0, struct.pack("<IIIfIf", 2, 1, 0, 2.0, 1, 15798.0)),
        (0x66, 0, 0, floats(0, 1, 0)), (0x64, 0, 0, struct.pack("<IIIfIf", 3, 1, 0, 2.0, 1, 15798.0)),
        (0xD6, 7, 0, b"text"),
    ], **kwargs)


def test_members_have_their_own_metadata(tmp_path):
    with SPAFile(two_members(tmp_path), mode="rb") as spa:
        spa.check_sizes()
        first, second = spa.spectra

        assert (spa.title, first.title, second.title) == ("the group", "first", "second")
        assert list(first.spectrum.x) == [4000, 3000, 2000]
        assert list(second.spectrum.x) == [900, 800, 700, 600, 500]
        assert list(second.spectrum.values) == [5, 6, 7, 8, 9]
        assert (first.ifg.count, second.ifg.count) == (3, 2)
        assert (first.ifg_meta.ifg_points, second.ifg_meta.ifg_points) == (3, 2)
        assert first.datetime.isoformat() == "1900-01-01T00:00:00+00:00" and first.extended_time == 12
        assert second.datetime is None and second.extended_time is None
        assert first.comment is None

        # On the file itself: the first spectrum.
        assert list(spa.spectrum.x) == [4000, 3000, 2000]
        assert [section.key for section in spa.group_sections] == [0xD6]


def test_times_are_ignored_in_old_files(tmp_path):
    with SPAFile(two_members(tmp_path, version=500), mode="rb") as spa:
        assert spa.spectra[0].datetime is None


def test_numbers_must_be_unique(tmp_path):
    path = group_file(tmp_path, [(0x02, 0, 0, meta(0, 1, 0)), (0x02, 0, 0, meta(0, 1, 0))])

    with pytest.raises(BinaryFormatError):
        SPAFile(path, mode="rb")


def test_report_members_share_pane_and_position(tmp_path):
    entries = [
        (0x02, 2, 0, meta(1, 9, 9)), (0x04, 2, 0x740001, b"report text"), (0x03, 2, 0, floats(1)),
        (0x02, 2, 1, meta(2, 9, 8)), (0x03, 2, 1, floats(1, 2)),
        (0x02, 2, 0x10000, meta(3, 9, 7)), (0x03, 2, 0x10000, floats(1, 2, 3)),
    ]

    with SPAFile(group_file(tmp_path, entries, file_type=FILE_TYPES.REPORT), mode="rb") as spa:
        spa.check_sizes()
        assert [member.spectrum.count for member in spa.spectra] == [1, 2, 3]
        assert [section.key for section in spa.group_sections] == [0x04]


def test_single_spectrum_is_its_own_member(spa_copy):
    with SPAFile(spa_copy, mode="rb") as spa:
        assert spa.spectra == [spa]
        assert spa.group_sections == []


def test_samples(group_path):
    with SPAFile(group_path, mode="rb") as spa:
        spa.check_sizes()
        members = spa.spectra
        assert len(members) == MEMBERS[group_path.name]
        assert spa.kind == (FILE_TYPES.REPORT if "installer" in group_path.name else FILE_TYPES.GROUP)

        for member in members:
            assert member.spectrum.count == member.spectrum_meta.spectrum_points == len(member.spectrum.x)
            assert member.title

        # The header repeats the times of the last member.
        last = members[-1].member_title
        assert (spa.header.datetime, spa.header.extended_time_raw) == (last.datetime, last.extended_time_raw)

        if spa.kind == FILE_TYPES.GROUP:
            assert spa.group_sections == []
            assert all(member.ifg is not None and member.datetime for member in members)


def test_interferograms_belong_to_their_spectrum(group_path):
    """Each unprocessed spectrum follows from its own interferograms, and from no other member's."""
    np = import_optional_dependency("numpy", "")
    from spa_parse.experimental.transform import recompute_spectrum

    with SPAFile(group_path, mode="rb") as spa:
        if any(member.ifg is None or member.ifg_bg is None for member in spa.spectra):
            pytest.skip("needs sample and background interferograms")

        members = [m for m in spa.spectra if not m.processing_flags.subtracted_or_added]

        if not members:
            pytest.skip("subtraction results only")

        recomputed = [recompute_spectrum(member)[1] for member in members]

        for i, member in enumerate(members):
            stored = np.asarray(member.spectrum.values)
            errors = [np.std(y - stored) / np.std(stored) for y in recomputed]
            assert errors.pop(i) < 5e-5
            assert min(errors) > 1e-2


def test_hdf5(group_path, tmp_path):
    h5py = pytest.importorskip("h5py")
    from spa_parse.hdf5 import to_hdf5

    target = to_hdf5(group_path, tmp_path / "group.h5")

    with SPAFile(group_path, mode="rb") as spa, h5py.File(target) as h5:
        assert "spectrum" not in h5
        assert len(h5["sections"]) == spa.number_of_sections

        for member, name in zip(spa.spectra, h5["spectra"], strict=True):
            group = h5["spectra"][name]
            assert int(name) == member.index
            assert group.attrs["title"].decode("utf-8") == member.title
            assert list(group["spectrum"][:]) == list(member.spectrum.values)
            assert ("interferograms" in group) == (member.ifg is not None)


def test_plot(tmp_path):
    pytest.importorskip("matplotlib")
    from spa_parse.plot import plot_spa

    entries = [(0x02, 0, 0, meta(3, 4000, 2000)), (0x03, 0, 0, floats(1, 2, 3)),
               (0x02, 1, 0, meta(2, 900, 500)), (0x03, 1, 0, floats(5, 6))]
    target = tmp_path / "group.pdf"
    figures = plot_spa(group_file(tmp_path, entries), save=target)

    assert len(figures) == 3 and target.stat().st_size
    assert len(figures[0].axes[0].lines) == 2
