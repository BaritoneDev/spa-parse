"""OMNIC's own files in the SPA container (experiments, configurations, quant methods, saved reports).

Synthetic files, plus every such file below the directories in OMNIC_NATIVE_DIR (separated by os.pathsep): the user's
own OMNIC installation.  Those files are Thermo's and never part of the repository."""
import collections
import hashlib
import os
import struct
from pathlib import Path

import pytest

from spa_parse import FILE_TYPES, INFO_TYPES, SECTION_TYPES, ExperimentInfo, SPAFile, section_key, section_type_of
from spa_parse.binary import BinaryFormatError, SizeMismatchError

SIGNATURE = b"Spectral Data File\r\n"


def native_file(tmp_path, entries, file_type=FILE_TYPES.EXPERIMENT, signature_tail=b"", title=b"synthetic", cut=0):
    """entries: (key, index_long, payload); cut drops bytes from the end of the file."""
    header = (
        (SIGNATURE + signature_tail).ljust(30, b"\x00") + title.ljust(256, b"\x00") + b"\x1a\x00"
        + struct.pack("<HHHHII", file_type, 521, 1, len(entries), 0, 0)
    )
    offset, table, body = 0x130 + 256, b"", b""

    for key, index_long, payload in entries:
        table += struct.pack("<HIIHI", key, offset + len(body), len(payload), 0, index_long)
        body += payload

    data = header + table.ljust(256, b"\x00") + body
    path = tmp_path / "native.exp"
    path.write_bytes(data[:len(data) - cut])
    return path


def info_block(info_type, payload, tail=b""):
    return struct.pack("<HIH", info_type, 2 + len(payload), 0) + payload + tail


def test_signature_and_title_stop_at_their_nul(tmp_path):
    path = native_file(tmp_path, [], signature_tail=b"\x00EXP\x00@", title=b"Default\x00leftover")

    with SPAFile(path, mode="rb") as spa:
        assert spa.header.magic == SIGNATURE.decode()
        assert spa.title == "Default"

    path = native_file(tmp_path, [], signature_tail=b"EXP")

    with pytest.raises(BinaryFormatError):
        SPAFile(path, mode="rb")


@pytest.mark.parametrize("file_type, kind, strict", [
    (1, FILE_TYPES.SPECTRUM, True), (4, FILE_TYPES.QUANT_METHOD, False), (10, FILE_TYPES.GROUP, True),
    (13, FILE_TYPES.EXPERIMENT, False), (15, FILE_TYPES.CONFIGURATION, False), (16, FILE_TYPES.REPORT, False),
    (99, 99, True),
])
def test_kind(tmp_path, file_type, kind, strict):
    with SPAFile(native_file(tmp_path, [], file_type=file_type), mode="rb") as spa:
        assert spa.kind == kind
        assert spa.strict_sizes is strict


def test_section_types_match_the_full_key(tmp_path):
    for section_type in SECTION_TYPES:
        assert section_type_of(section_key(section_type)) is section_type

    keys = [0x07B, 0x17B, 0x180, 0x080, 0x182, 0x083, 0x183]
    path = native_file(tmp_path, [(key, 0, bytes(4)) for key in keys], file_type=FILE_TYPES.QUANT_METHOD)

    with SPAFile(path) as spa:
        assert [section.key for section in spa.active_sections] == keys
        assert spa.section_types == [
            0x7B, SECTION_TYPES.METADATA_CHILD_2, SECTION_TYPES.NEWER_LAYOUT_ZEROS, 0x80, 0x182, 0x83, 0x183,
        ]
        # 0x182 is a quant key, not experiment information (0x82).
        assert spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION) == []
        assert spa.active_sections[4].payload is None

        section = spa.active_sections[0]
        section.type = SECTION_TYPES.NEWER_LAYOUT_ZEROS
        assert (section.key, section.reserved) == (0x180, 1)
        section.type = SECTION_TYPES.SPECTRUM
        assert (section.key, section.reserved) == (0x03, 0)


def test_leftover_bytes_only_in_native_files(tmp_path):
    info = INFO_TYPES.NIR_DARK
    entries = [(0x82, info << 16 | 3, info_block(info, bytes(6), tail=b"old library name"))]

    with SPAFile(native_file(tmp_path, entries), mode="rb") as spa:
        spa.check_sizes()
        section = spa.active_sections[0]

        assert (section.owner_class, section.owner_instance) == (info, 3)
        assert isinstance(section.payload, ExperimentInfo)
        assert section.payload.raw == bytes(6)
        assert section.payload.tail_raw == b"old library name"

    with SPAFile(native_file(tmp_path, entries, file_type=FILE_TYPES.SPECTRUM), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()


def test_last_block_may_lack_its_tail(tmp_path):
    entries = [(0x82, 0, info_block(INFO_TYPES.SERIES_COLLECT_PARAMETERS, b"abcdef", tail=bytes(40)))]

    with SPAFile(native_file(tmp_path, entries, cut=40), mode="rb") as spa:
        spa.check_sizes()
        section = spa.active_sections[0]
        assert (section.length, section.available_length) == (54, 14)
        assert len(section.raw) == len(section.raw_view) == 14

    # The info block itself has to be there.
    with SPAFile(native_file(tmp_path, entries, cut=42), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.check_sizes()

    with SPAFile(native_file(tmp_path, entries, file_type=FILE_TYPES.SPECTRUM, cut=40), mode="rb") as spa:
        with pytest.raises(SizeMismatchError):
            spa.active_sections[0].raw


def test_blocks_without_info_header_and_short_layouts_stay_raw(tmp_path):
    entries = [
        (0x82, 0x38 << 16, bytes(44)),
        (0x82, INFO_TYPES.STEPSCAN << 16, info_block(INFO_TYPES.STEPSCAN, bytes(8))),
    ]

    with SPAFile(native_file(tmp_path, entries), mode="rb") as spa:
        spa.check_sizes()
        headless, stepscan = spa.active_sections

        assert headless.payload is None and len(headless.raw) == 44
        assert stepscan.payload.payload is None and stepscan.payload.raw == bytes(8)
        assert spa.info_types == [INFO_TYPES.STEPSCAN]
        assert spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.STEPSCAN)[0].offset == stepscan.offset


def test_freed_slots(tmp_path):
    entries = [(0x01, 0, b"old")]

    with SPAFile(native_file(tmp_path, entries), mode="rb") as spa:
        assert spa.active_sections[0].is_free
        spa.check_sizes()

    with SPAFile(native_file(tmp_path, entries, file_type=FILE_TYPES.SPECTRUM), mode="rb") as spa:
        assert not spa.active_sections[0].is_free


def native_paths():
    """The unique files with the SPA signature below OMNIC_NATIVE_DIR, whatever their extension."""
    seen = set()

    for root in os.environ.get("OMNIC_NATIVE_DIR", "").split(os.pathsep):
        for path in sorted(Path(root).rglob("*")) if root else ():
            if not path.is_file():
                continue

            with open(path, "rb") as file:
                if file.read(len(SIGNATURE)) != SIGNATURE:
                    continue

                file.seek(0)
                digest = hashlib.sha256(file.read()).digest()

            if digest not in seen:
                seen.add(digest)
                yield path


def test_omnic_installation():
    """Everything OMNIC ships in this container opens and passes check_sizes, with one known exception."""
    if not os.environ.get("OMNIC_NATIVE_DIR"):
        pytest.skip("needs OMNIC_NATIVE_DIR, the directories of an OMNIC installation")

    counts, problems = collections.Counter(), collections.Counter()

    for path in native_paths():
        with SPAFile(path, mode="rb") as spa:
            assert isinstance(spa.kind, FILE_TYPES)
            counts[spa.kind.name] += 1
            first = min(section.offset for section in spa.active_sections if section.length)
            assert first == 0x130 + 256 * spa.header.key_table_blocks

            # One shipped spectrum embeds a whole file in a block that is a byte too long.
            if spa.kind == FILE_TYPES.SPECTRUM and 0x14E in spa.section_types:
                continue

            try:
                spa.check_sizes()
            except BinaryFormatError as exc:
                problems[spa.kind.name, str(exc)] += 1

    print(dict(counts))
    assert counts and not problems
