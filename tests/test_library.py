"""User libraries (.lbd/.lbt).  Synthetic pairs; OMNIC's own libraries with OMNIC_NATIVE_DIR."""
import os
import struct
from pathlib import Path

import pytest

from spa_parse import BinaryFormatError, Library, ProtectedLibraryError, SizeMismatchError, UNIT_TYPES

np = pytest.importorskip("numpy")

POINTS = 4


def swapped(value):
    raw = struct.pack("<I", value)
    return bytes([raw[0], raw[2], raw[1], raw[3]])


def header(length, fields, numbers, company="My lab", protected=0):
    data = bytearray(length)

    def put(offset, value, width):
        data[offset:offset + width + 2] = str(value).ljust(width).encode() + b"\r\n"

    put(0, length, 6)
    put(0x08, company, 80), put(0x5A, "", 80), put(0xAC, "Polymers", 80), put(0xFE, "6.0 U", 10)
    put(0x3EC, 1, 10)
    data[0x3FF] = protected

    for offset, value, width in numbers:
        put(offset, value, width)

    position, count_at = (0x1A8, 0x1A2) if length == 2794 else (0x270, 0x26A)
    put(count_at, len(fields), 4)

    for code, name in fields:
        put(position, f"{code:4d}", 4), put(position + 6, name, 20)
        position += 28

    data[position:position + 2] = b"\x1a\x04"
    return bytes(data)


def library(tmp_path, bits=32, texts=True, suffix=".LBT", **kwargs):
    size = bits // 8
    record = POINTS * size + 9 + 3
    rows = [[0.0, 0.25, 0.5, 1.0], [1.0, 0.0, 0.0, 0.0], [0.5] * 4]
    pack = {32: "<4f", 16: "<4H", 8: "<4B"}[bits]
    scale = 1.0 if bits == 32 else 2 ** bits - 1

    text = header(1024, [(101, "Compound name"), (100, "Supplier"), (611, "Spectral Pointer")],
                  [(0x116, 2, 10)], **kwargs)
    body, pointers = b"", []

    for i, name in enumerate(("PE", "PET", "PVC")):
        fields = b"".join(bytes([len(t)]) + t for t in (name.encode(), b"K\xfchn")) + swapped(2794 + i * record)
        pointers.append(1024 + len(body))
        body += struct.pack("<H", len(fields)) + fields

    data = header(2794, [(400, "Spectrum"), (609, "Text Pointer"), (512, "Deleted Flag"), (213, "Pre-calc value"),
                         (100, "Padding")],
                  [(0x116, 2, 10), (0x122, record, 10), (0x13E, 1, 6), (0x146, 17, 6), (0x14E, bits, 6),
                   (0x156, size, 6), (0x15E, POINTS, 6), (0x166, 400.0, 10), (0x172, 4000.0, 10)], **kwargs)

    for i, row in enumerate(rows):
        values = row if bits == 32 else [round(value * scale) for value in row]
        data += struct.pack(pack, *values) + swapped(pointers[i]) + bytes([i == 2]) + struct.pack("<f", i + 0.5) + bytes(3)

    path = tmp_path / "polymers.lbd"
    path.write_bytes(data)
    if texts:
        path.with_suffix(suffix).write_bytes(text + body)
    return path


@pytest.mark.parametrize("bits", [8, 16, 32])
def test_library(tmp_path, bits):
    with Library(library(tmp_path, bits)) as lib:
        assert (lib.title, len(lib), lib.fields) == ("Polymers", 3, ["Compound name", "Supplier"])
        assert lib.x.tolist() == [400.0, 1600.0, 2800.0, 4000.0]
        assert (lib.x_unit, lib.y_unit) == (UNIT_TYPES.WAVENUMBERS_CM1, UNIT_TYPES.ABSORBANCE)
        assert lib.is_normalized is (bits != 32)

        assert [entry.name for entry in lib] == ["PE", "PET", "PVC"]
        assert lib[1].texts == {"Compound name": "PET", "Supplier": "K\xfchn"}
        assert np.allclose(lib[0].y, [0, 0.25, 0.5, 1], atol=1 / 255)
        assert [entry.is_deleted for entry in lib] == [False, False, True]
        assert lib[-1].search_norm == 2.5 and len(lib[:2]) == 2
        assert lib.to_numpy()[1].shape == (3, POINTS)

        with pytest.raises(IndexError):
            lib[3]


def test_finding_the_files(tmp_path):
    path = library(tmp_path)

    with Library(path.with_suffix(".LBT")) as lib:
        assert lib[0].name == "PE"

    path.with_suffix(".LBT").unlink()

    with Library(path) as lib:
        assert lib.fields == [] and lib[0].texts == {} and lib[0].name == ""

    path.rename(tmp_path / "other.lbd")

    with pytest.raises(FileNotFoundError):
        Library(path.with_suffix(".lbt"))


def test_commercial_libraries_are_refused(tmp_path):
    for options in (dict(protected=0x41), dict(company="Thermo Fisher Scientific Inc."), dict(company="NICOLET INSTRUMENT")):
        with pytest.raises(ProtectedLibraryError):
            Library(library(tmp_path, **options))


def test_damaged_files(tmp_path):
    path = library(tmp_path)
    path.write_bytes(path.read_bytes()[:-8])

    with pytest.raises(SizeMismatchError):
        Library(path)

    path.write_bytes(b"something else".ljust(3000))

    with pytest.raises(BinaryFormatError):
        Library(path)


def test_omnic_installation():
    roots = [root for root in os.environ.get("OMNIC_NATIVE_DIR", "").split(os.pathsep) if root]

    if not roots:
        pytest.skip("needs OMNIC_NATIVE_DIR, the directories of an OMNIC installation")

    read = refused = 0

    for root in roots:
        for path in Path(root).rglob("*"):
            if not path.is_file() or path.stat().st_size < 1024:
                continue

            with open(path, "rb") as file:
                start = file.read(0x130)

            if start[:8].strip() not in (b"1024", b"2794") or start[6:8] != b"\r\n" or not start[0x122:0x12C].strip().isdigit():
                continue

            # The files of an unpacked installer have no suffix; the reader takes the path of the .lbd.
            try:
                lib = Library.__new__(Library)
                lib._partner = lambda given, suffix: path if suffix == ".lbd" else None
                Library.__init__(lib, path)
            except ProtectedLibraryError:
                refused += 1
                continue

            with lib:
                read += 1
                last = lib[len(lib) - 1]
                assert np.isfinite(last.y).all() and np.ptp(np.asarray(last.y)) > 0
                assert last.search_norm > 0
                size = lib.header.length + len(lib) * lib.header.record_size
                assert size == lib.file.size

    print(read, "read,", refused, "refused")
    assert read and refused
