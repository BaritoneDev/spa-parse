import struct
from datetime import datetime, timedelta, timezone

import pytest

from spa_parse.binary import (
    BinaryFile,
    BinaryFormatError,
    BinaryStruct,
    BitField,
    ConstBytes,
    ConstString,
    Enum16,
    FieldOverlapError,
    FixedString,
    Float32,
    Float64,
    Int16,
    Int32,
    Int64,
    Int8,
    SizeMismatchError,
    Timestamp32,
    UInt16,
    UInt32,
    UInt64,
    UInt8,
)
from spa_parse.enums import SECTION_TYPES


EPOCH = datetime(1899, 12, 31, tzinfo=timezone.utc)


class Sample(BinaryStruct):
    u8 = UInt8(0x00)
    i8 = Int8(0x01)
    u16 = UInt16(0x02)
    i16 = Int16(0x04)
    u32 = UInt32(0x08)
    i32 = Int32(0x0C)
    u64 = UInt64(0x10)
    i64 = Int64(0x18)
    f32 = Float32(0x20)
    f64 = Float64(0x28)
    kind = Enum16(0x30, SECTION_TYPES)
    stamp = Timestamp32(0x34, EPOCH)
    name = FixedString(0x38, 8)

    SIZE = 0x40


@pytest.fixture
def blank(tmp_path):
    path = tmp_path / "blank.bin"
    path.write_bytes(bytes(0x40))

    with BinaryFile(path) as file:
        yield file


@pytest.mark.parametrize(
    "name, value",
    [
        ("u8", 0xFF),
        ("i8", -128),
        ("u16", 0xFFFF),
        ("i16", -32768),
        ("u32", 0xFFFFFFFF),
        ("i32", -(2 ** 31)),
        ("u64", 2 ** 64 - 1),
        ("i64", -(2 ** 63)),
        ("f32", 1.5),
        ("f64", 1e-300),
        ("kind", SECTION_TYPES.SPECTRUM),
        ("name", "abc"),
    ],
)
def test_field_roundtrip(blank, name, value):
    sample = Sample(blank)
    setattr(sample, name, value)
    assert getattr(sample, name) == value


def test_values_are_little_endian(blank):
    sample = Sample(blank)
    sample.u32 = 0x11223344
    assert blank.read(0x08, 4) == b"\x44\x33\x22\x11"


def test_struct_offset_is_applied(tmp_path):
    path = tmp_path / "offset.bin"
    path.write_bytes(bytes(0x80))

    with BinaryFile(path) as file:
        Sample(file, 0x40).u16 = 0xBEEF
        assert file.read(0x42, 2) == b"\xEF\xBE"


def test_enum_unknown_value_is_preserved(blank):
    blank.write(0x30, (0x7777).to_bytes(2, "little"))
    value = Sample(blank).kind

    assert value == 0x7777
    assert not isinstance(value, SECTION_TYPES)


def test_timestamp_roundtrip(blank):
    sample = Sample(blank)
    when = EPOCH + timedelta(days=45000, seconds=12345)
    sample.stamp = when
    assert sample.stamp == when


def test_timestamp_before_epoch_raises(blank):
    with pytest.raises(ValueError):
        Sample(blank).stamp = EPOCH - timedelta(seconds=1)


def test_fixed_string_too_long_raises(blank):
    with pytest.raises(ValueError):
        Sample(blank).name = "123456789"


def test_const_string_and_bytes(tmp_path):
    class Magic(BinaryStruct):
        text = ConstString(0x00, 4, "AB")
        marker = ConstBytes(0x04, b"\x1A\x00")

    path = tmp_path / "magic.bin"
    path.write_bytes(bytes(6))

    with BinaryFile(path) as file:
        magic = Magic(file)

        with pytest.raises(BinaryFormatError):
            magic.text
        with pytest.raises(BinaryFormatError):
            magic.marker

        # Writing always stores the expected constant.
        magic.text = None
        magic.marker = None

        assert magic.text == "AB"
        assert magic.marker == b"\x1A\x00"


def test_overlapping_fields_raise():
    with pytest.raises(FieldOverlapError):
        class Overlap(BinaryStruct):
            a = UInt32(0x00)
            b = UInt16(0x02)


class Bits(BinaryStruct):
    byte = UInt8(0x00)
    high = BitField(0x00, 4, 4)
    flag = BitField(0x00, 3)
    low = BitField(0x00, 0, 3)

    SIZE = 1


def test_bit_fields_overlay_their_byte(blank):
    bits = Bits(blank)
    bits.byte = 0b1010_1101

    assert (bits.high, bits.flag, bits.low) == (0b1010, True, 0b101)

    bits.flag = False
    bits.high = 0b0011
    assert bits.byte == 0b0011_0101

    with pytest.raises(ValueError):
        bits.low = 8


@pytest.mark.parametrize("shift, width", [(0, 0), (-1, 1), (5, 4), (0, 9)])
def test_bit_field_must_fit_in_a_byte(shift, width):
    with pytest.raises(ValueError):
        BitField(0, shift, width)


def test_size_smaller_than_fields_raises():
    with pytest.raises(FieldOverlapError):
        class TooSmall(BinaryStruct):
            a = UInt32(0x00)
            SIZE = 2


def test_layout_metadata():
    assert Sample.minimum_size() == 0x40
    assert Sample.declared_size() == 0x40
    assert [name for name, _ in Sample.fields()][:3] == ["u8", "i8", "u16"]


def test_validate_size(blank):
    Sample(blank, 0, 0x40).validate_size()

    with pytest.raises(SizeMismatchError):
        Sample(blank, 0, 0x3F).validate_size()


def test_negative_offset_raises():
    with pytest.raises(ValueError):
        UInt8(-1)


class Text(BinaryStruct):
    default = FixedString(0x00, 16)
    latin = FixedString(0x10, 16, encoding="latin1")

    SIZE = 0x20


def text_file(tmp_path, data, encoding):
    path = tmp_path / "text.bin"
    path.write_bytes(data.ljust(0x20, b"\x00"))
    return BinaryFile(path, encoding=encoding)


def test_string_uses_file_encoding(tmp_path):
    with text_file(tmp_path, b"Rozdzielczo\x9c\xe6", "cp1250") as file:
        assert Text(file).default == "Rozdzielczość"

    with text_file(tmp_path, b"Rozdzielczo\x9c\xe6", "cp1252") as file:
        assert Text(file).default == "Rozdzielczoœæ"


def test_field_encoding_overrides_file_encoding(tmp_path):
    with text_file(tmp_path, bytes(0x10) + b"\x9c", "cp1250") as file:
        assert Text(file).latin == "\x9c"


def test_undefined_bytes_round_trip(tmp_path):
    undefined = b"\x81\x8d\x8f\x90\x9d"  # not assigned in cp1252

    with text_file(tmp_path, undefined, "cp1252") as file:
        text = Text(file)
        value = text.default

        assert value == "\x81\x8d\x8f\x90\x9d"

        text.default = value
        assert file.read(0, 5) == undefined


def test_unencodable_characters_are_refused(tmp_path):
    with text_file(tmp_path, b"", "cp1252") as file:
        text = Text(file)

        # Not in cp1252 at all.
        with pytest.raises(UnicodeEncodeError):
            text.default = "ś"

        # U+0083 must not be written as byte 0x83, which is "ƒ" in cp1252.
        with pytest.raises(UnicodeEncodeError):
            text.default = "\x83"


def test_subclass_inherits_fields_and_size(tmp_path):
    class Same(Sample):
        pass

    class Longer(Sample):
        extra = UInt8(0x40)

        SIZE = 0x44

    assert Same.declared_size() == Sample.declared_size() == 0x40
    assert Same.fields() == Sample.fields()
    assert Longer.declared_size() == 0x44
    assert Longer.fields()[-1][0] == "extra"
    assert len(Longer.fields()) == len(Sample.fields()) + 1

    path = tmp_path / "longer.bin"
    path.write_bytes(bytes(0x44))

    with BinaryFile(path) as file:
        longer = Longer(file)
        longer.u16 = 0xBEEF
        longer.extra = 7
        assert (longer.u16, longer.extra) == (0xBEEF, 7)


def test_subclass_field_overlap_is_detected():
    with pytest.raises(FieldOverlapError):
        class Clash(Sample):
            extra = UInt8(0x3F)  # inside Sample.name


def view_file(tmp_path):
    path = tmp_path / "view.bin"
    path.write_bytes(struct.pack("<4f", 1.0, 2.0, 3.0, 4.0))
    return BinaryFile(path)


def test_close_releases_views(tmp_path):
    file = view_file(tmp_path)
    floats = file.view(0, 16, "f")
    sliced = file.view(4, 8)

    assert list(floats) == [1.0, 2.0, 3.0, 4.0]

    file.close()  # no BufferError although the views are still referenced

    assert file.mm is None
    with pytest.raises(ValueError):
        floats[0]
    with pytest.raises(ValueError):
        sliced[0]


def test_view_as_context_manager(tmp_path):
    with view_file(tmp_path) as file:
        with file.view(0, 16, "f") as floats:
            assert floats[2] == 3.0


def test_dropped_views_do_not_accumulate(tmp_path):
    with view_file(tmp_path) as file:
        for _ in range(100):
            file.view(0, 16, "f")[0]

        kept = file.view(0, 4)
        assert len(file._views) <= 2
        assert kept[0] == file.read(0, 1)[0]


def test_close_with_exported_buffer_warns(tmp_path):
    numpy = pytest.importorskip("numpy")

    file = view_file(tmp_path)
    array = numpy.frombuffer(file.view(0, 16, "f"), dtype="<f4")

    with pytest.warns(ResourceWarning):
        file.close()

    # The mapping stays valid for as long as the array uses it.
    assert list(array) == [1.0, 2.0, 3.0, 4.0]


def test_cstring_stops_at_the_first_nul(tmp_path):
    from spa_parse.binary import CString

    class Text(BinaryStruct):
        text = CString(0x00, 8)

    path = tmp_path / "text.bin"
    path.write_bytes(b"AB\x00stale")

    with BinaryFile(path) as file:
        record = Text(file)
        assert record.text == "AB"

        record.text = "ABC"
        assert file.read(0, 8) == b"ABC" + bytes(5)
