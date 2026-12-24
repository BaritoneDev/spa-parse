import pytest

from conftest import SPA_PATHS, skip_if_modified

from spa_parse import SPAFile, SpectrumMeta, inspect_spa
from spa_parse.__main__ import main
from spa_parse.constants import OMNIC_EPOCH, PHYSICAL_SECTION_COUNT, SPA_MAGIC
from spa_parse.enums import ANNOTATION_TYPES, DATA_TYPES, ERROR_FLAGS, SECTION_TYPES, UNIT_TYPES


def find_section(spa, section_type):
    for section in spa.active_sections:
        if section.type == section_type:
            return section

    pytest.fail(f"{section_type!r} not found in {spa.filepath}")


def test_header(spa_path):
    with SPAFile(spa_path, mode="rb") as spa:
        assert spa.header.magic == SPA_MAGIC
        assert spa.header.marker == b"\x1A\x00"
        assert 0 < spa.number_of_sections <= len(spa.sections)
        # The table runs up to the first block (16 slots in nearly all files).
        first_block = min(s.offset for s in spa.active_sections)
        assert first_block == 0x130 + 16 * len(spa.sections)
        assert len(spa.sections) == 16 * spa.header.key_table_blocks
        assert spa.header.datetime > OMNIC_EPOCH


def test_active_sections_fit_in_file(spa_path):
    with SPAFile(spa_path, mode="rb") as spa:
        for section in spa.active_sections:
            assert section.end <= spa.file.size, section
            assert len(section.raw) == section.length


def test_spectrum_sections(spa_path):
    with SPAFile(spa_path, mode="rb") as spa:
        meta_section = find_section(spa, SECTION_TYPES.METADATA_SPECTRUM)
        spectrum_section = find_section(spa, SECTION_TYPES.SPECTRUM)

        meta = SpectrumMeta(spa.file, meta_section.offset, meta_section.length)

        assert meta.spectrum_points > 0
        # Spectrum payload holds one float32 per point.
        assert spectrum_section.length >= 4 * meta.spectrum_points


def test_inspect_spa(spa_path, capsys):
    inspect_spa(spa_path)

    out = capsys.readouterr().out
    assert "Header" in out
    assert "Sections" in out

    with SPAFile(spa_path, mode="rb") as spa:
        assert out.count("type=") == len(spa.sections)


def test_main(spa_copy, capsys):
    assert main([str(spa_copy)]) == 0
    assert "Sections" in capsys.readouterr().out


def test_main_without_arguments(capsys):
    assert main([]) == 2
    assert "usage" in capsys.readouterr().out


def test_write_title(spa_copy):
    original = spa_copy.read_bytes()

    with SPAFile(spa_copy) as spa:
        spa.title = "Modified title"
        spa.flush()

    with SPAFile(spa_copy, mode="rb") as spa:
        assert spa.title == "Modified title"

    modified = spa_copy.read_bytes()
    title_start, title_end = 0x01E, 0x11E

    assert len(modified) == len(original)
    assert modified[:title_start] == original[:title_start]
    assert modified[title_end:] == original[title_end:]


def test_read_only_mode_rejects_writes(spa_copy):
    with SPAFile(spa_copy, mode="rb") as spa:
        with pytest.raises(TypeError):
            spa.title = "nope"


def test_rejects_more_sections_than_the_table_holds(spa_copy):
    from spa_parse import BinaryFormatError

    with open(spa_copy, "r+b") as f:
        f.seek(0x126)
        f.write((PHYSICAL_SECTION_COUNT + 1).to_bytes(2, "little"))

    with pytest.raises(BinaryFormatError):
        SPAFile(spa_copy, mode="rb")


def test_rejects_wrong_magic(spa_copy):
    from spa_parse import BinaryFormatError

    with open(spa_copy, "r+b") as f:
        f.write(b"Not a Data File")

    with pytest.raises(BinaryFormatError):
        SPAFile(spa_copy, mode="rb")


@pytest.mark.parametrize("version, raw, expected", [
    (400, 70, None),   # OMNIC ignores it before version 521
    (400, 0, 0),
    (521, 70, 70),
])
def test_extended_time_by_version(spa_copy, version, raw, expected):
    import struct

    with open(spa_copy, "r+b") as f:
        f.seek(0x122)
        f.write(struct.pack("<H", version))
        f.seek(0x12C)
        f.write(struct.pack("<I", raw))

    with SPAFile(spa_copy, mode="rb") as spa:
        assert spa.header.extended_time_raw == raw
        assert spa.header.extended_time == expected


def test_accepts_zero_marker(spa_copy):
    with open(spa_copy, "r+b") as f:
        f.seek(0x11E)
        f.write(b"\x00\x00")

    with SPAFile(spa_copy, mode="rb") as spa:
        assert spa.header.marker == b"\x00\x00"


def test_rejects_other_marker(spa_copy):
    from spa_parse import BinaryFormatError

    with open(spa_copy, "r+b") as f:
        f.seek(0x11E)
        f.write(b"\x1A\x01")

    with pytest.raises(BinaryFormatError):
        SPAFile(spa_copy, mode="rb")


def test_encoding_applies_to_title(spa_copy):
    with SPAFile(spa_copy, encoding="cp1250") as spa:
        spa.title = "Rozdzielczość"

    with open(spa_copy, "rb") as f:
        f.seek(0x1E)
        assert f.read(13) == b"Rozdzielczo\x9c\xe6"

    with SPAFile(spa_copy, mode="rb", encoding="cp1250") as spa:
        assert spa.title == "Rozdzielczość"


def test_polish_history_decodes_with_cp1250():
    from pathlib import Path

    from spa_parse.binary import decode_text

    path = (
        Path(__file__).resolve().parent.parent
        / "test_files" / "zenodo" / "16108826" / "sample 30 (1).SPA"
    )
    if not path.exists():
        pytest.skip("run scripts/fetch_test_files.py for the cp1250 sample")

    with SPAFile(path, mode="rb", encoding="cp1250") as spa:
        history = next(
            s for s in spa.active_sections
            if s.type == SECTION_TYPES.DESCRIPTION_AND_HISTORY
        )

        assert "Rozdzielczość" in decode_text(history.raw, spa.file.encoding)


def test_payloads_resolve(spa_path):
    skip_if_modified(spa_path)  # strict size checks reject the modified file

    from spa_parse import INFO_PAYLOADS, PARAMETER_SETS, SECTION_PAYLOADS, ExperimentInfo

    with SPAFile(spa_path, mode="rb") as spa:
        for section in spa.active_sections:
            payload = section.payload
            expected = SECTION_PAYLOADS.get(section.type)

            if expected is None:
                assert payload is None
                continue

            assert type(payload) is expected

            if isinstance(payload, ExperimentInfo):
                assert payload.info_type is not None
                inner = payload.payload
                inner_expected = {**INFO_PAYLOADS, **PARAMETER_SETS}.get(payload.info_type)
                assert (inner is None) if inner_expected is None else (type(inner) in (inner_expected if isinstance(inner_expected, tuple) else (inner_expected,)))


def test_lookup_helpers(spa_path):
    skip_if_modified(spa_path)  # strict size checks reject the modified file

    with SPAFile(spa_path, mode="rb") as spa:
        info = [
            s for s in spa.active_sections
            if s.type == SECTION_TYPES.EXPERIMENT_INFORMATION
        ]

        assert spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION) == info
        assert [s.payload.info_type for s in info] == [
            p.info_type for p in spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
        ]

        for info_type in {s.payload.info_type for s in info}:
            matching = spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, info_type)
            assert matching == [s for s in info if s.payload.info_type == info_type]


def test_experiment_info_layout(spa_path):
    skip_if_modified(spa_path)

    from spa_parse import INFO_TYPES, ParameterSet

    with SPAFile(spa_path, mode="rb") as spa:
        for section in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION):
            info = section.payload
            padded = -(-(6 + info.info_length) // 4) * 4

            if info.info_type == INFO_TYPES.PEAK_TABLE:
                block = int.from_bytes(info.tail_raw[:4], "little")
                assert section.length == 8 + info.payload_size + -(-block // 4) * 4
                assert info.tail_text
            else:
                assert section.length == padded

            payload = info.payload
            if payload is not None and payload.size is not None:
                # A parameter set includes aux.
                expected = info.info_length if isinstance(payload, ParameterSet) else info.payload_size
                assert payload.size + payload.trailing_size == expected


def test_key_index_counts_records_per_key(spa_path):
    from collections import Counter

    with SPAFile(spa_path, mode="rb") as spa:
        seen = Counter()

        for section in spa.active_sections:
            assert section.key_index == seen[section.type]
            seen[section.type] += 1


def test_peak_tables_match_rtf_and_spectrum(spa_path):
    skip_if_modified(spa_path)  # strict size checks reject the modified file

    import re

    from spa_parse import INFO_TYPES

    with SPAFile(spa_path, mode="rb") as spa:
        infos = [
            s.payload for s in
            spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.PEAK_TABLE)
            if s.payload.payload.name == "PEAKTABLE"
        ]
        if not infos:
            pytest.skip("no peak table")

        plain = next(i.peak_table for i in infos if i.aux == 1)
        rtf = next(i.tail_text for i in infos if i.aux == 2)

        assert plain.peaks
        assert len(plain.header) == 2

        # The RTF copy lists the same numbers in a two-column table.
        number = r"-?\d+(?:[.,]\d+)?"
        cells = re.findall(
            rf"\\pard\\intbl {{\s*({number})}}\\cell\\pard\\intbl {{\s*({number})}}", rtf
        )
        assert [tuple(float(v.replace(",", ".")) for v in c) for c in cells] == list(plain.peaks)

        # Intensities are the spectrum values at the listed positions.
        spectrum = spa.payloads_of(SECTION_TYPES.SPECTRUM)[0]
        x, y = spectrum.x, spectrum.values

        for position, intensity in plain.peaks:
            i = min(range(len(x)), key=lambda k: abs(x[k] - position))
            assert abs(y[i] - intensity) < 0.2


def test_info_string_padding_is_empty(spa_path):
    # Fixed string regions hold one NUL-terminated string; data after the
    # NUL would mean the region is not just padding.
    skip_if_modified(spa_path)  # strict size checks reject the modified file

    from spa_parse import PeakTableInfo
    from spa_parse.binary import FixedString

    with SPAFile(spa_path, mode="rb") as spa:
        for info in spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION):
            payload = info.payload
            if payload is None:
                continue

            for name, field in type(payload).fields():
                if not isinstance(field, FixedString):
                    continue

                raw = spa.file.read(payload.offset + field.offset, field.size)
                end = raw.find(b"\x00")
                assert end >= 0, f"{type(payload).__name__}.{name} is not NUL-terminated"
                assert not raw[end:].strip(b"\x00"), f"data in padding of {type(payload).__name__}.{name}"



def test_results_are_text_with_saved_pointers(spa_path):
    # Every sample result is text: the metafile fields are 0 and the text
    # pointer is a non-zero, 8-aligned heap address.
    skip_if_modified(spa_path)  # strict size checks reject the modified file

    from spa_parse import INFO_TYPES, RESULT_FORMATS

    with SPAFile(spa_path, mode="rb") as spa:
        infos = [
            s.payload for s in
            spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.PEAK_TABLE)
        ]
        if not infos:
            pytest.skip("no result")

        for info in infos:
            result = info.payload
            assert info.result_format in (RESULT_FORMATS.TEXT, RESULT_FORMATS.RTF)
            assert (result.metafile_handle, result.width, result.height) == (0, 0, 0)
            assert result.text_pointer and result.text_pointer % 8 == 0
            assert info.tail_block.endswith(b"\x00")


def test_text_sections_are_one_padded_string(spa_path):
    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for section_type in (
            SECTION_TYPES.DESCRIPTION_AND_HISTORY,
            SECTION_TYPES.USER_TEXT_COMMENT_BOX,
        ):
            for section in spa.sections_of(section_type):
                raw = section.raw.lstrip(b"\x00")  # leading NULs: seen once
                end = raw.find(b"\x00")

                assert end >= 0, "not NUL-terminated"
                assert "\x00" not in section.payload.text

                if section_type == SECTION_TYPES.USER_TEXT_COMMENT_BOX:
                    # One NUL-terminated string per line, no empty ones.
                    assert all(section.payload.lines)
                else:
                    assert not raw[end:].strip(b"\x00"), "data after the NUL"



def test_data_arrays_and_x_axes(spa_path):
    import math

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        meta = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)[0]

        for spectrum in spa.payloads_of(SECTION_TYPES.SPECTRUM):
            x = spectrum.x

            assert spectrum.count == meta.spectrum_points == len(x)
            assert x[0] == meta.wavenumber_max
            assert x[-1] == pytest.approx(meta.wavenumber_min, rel=1e-6, abs=1e-6)
            assert len(spectrum.values) == spectrum.count

        for data_type, meta_type in (
            (SECTION_TYPES.SAMPLE_INTERFEROGRAM, SECTION_TYPES.METADATA_SAMPLE_INTERFEROGRAM),
            (SECTION_TYPES.BACKGROUND_INTERFEROGRAM, SECTION_TYPES.METADATA_BACKGROUND_INTERFEROGRAM),
        ):
            for interferogram in spa.payloads_of(data_type):
                x = interferogram.x
                ifg_meta = spa.payloads_of(meta_type)[0]

                assert interferogram.count == ifg_meta.ifg_points == len(x)
                assert x[interferogram.peak_index] == 0.0
                assert x[1] - x[0] == pytest.approx(meta.opd_step)
                assert all(math.isfinite(v) for v in interferogram.values)


def test_closing_with_open_data_views(spa_path):
    with SPAFile(spa_path, mode="rb") as spa:
        views = [s.raw_view for s in spa.active_sections]
        arrays = [p.view for p in spa.payloads_of(SECTION_TYPES.SPECTRUM)]

    # Leaving the with block closed the file despite the live views.
    assert spa.file.mm is None
    for view in views + arrays:
        with pytest.raises(ValueError):
            view[0]


def test_axis_conversions(spa_path):
    from spa_parse import UNIT_TYPES

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for spectrum in spa.payloads_of(SECTION_TYPES.SPECTRUM):
            if spectrum.x_unit == UNIT_TYPES.WAVENUMBERS_CM1:
                x = spectrum.x
                ev = spectrum.axis("eV")
                um = spectrum.axis("um")

                assert ev[0] == pytest.approx(x[0] * 1.2398419843e-4)
                assert um[0] * x[0] == pytest.approx(1e4)
                # Wavelengths run opposite to the descending wavenumbers.
                assert (um[-1] - um[0]) * (x[-1] - x[0]) <= 0

            elif spectrum.x_unit == UNIT_TYPES.DATAPOINTS_INTERFEROGRAM:
                meta = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)[0]
                assert spectrum.points[meta.points_before_zpd] == 0
                assert spectrum.retardation[meta.points_before_zpd] == 0.0

        for data_type in (SECTION_TYPES.SAMPLE_INTERFEROGRAM, SECTION_TYPES.BACKGROUND_INTERFEROGRAM):
            for ifg in spa.payloads_of(data_type):
                points = ifg.points

                assert points[ifg.peak_index] == 0
                assert list(ifg.to_points(ifg.retardation)) == pytest.approx(list(points), abs=1e-6)


def test_processing_flag_invariants(spa_path):
    # Observations from the samples (docs/format/processing-flags.md).
    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        metas = spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM)

        for flags in spa.payloads_of(SECTION_TYPES.PROCESSING_FLAGS):
            assert (flags.bitfield_0, flags.bitfield_1, flags.bitfield_7) == (2, 0, 0)
            assert flags.raw[9:] == bytes(3)
            assert flags.bitfield_6u_bg == (8 if flags.has_background else 0)
            assert flags.element_multiplied_or_divided == flags.has_background

            # Bits 42-45 don't occur, and only Raman sets the bits OMNIC
            # doesn't know (49 and 51).
            high_bits = int.from_bytes(flags.raw[2:10], "little") >> 42
            assert high_bits in (0, 1 << (49 - 42) | 1 << (51 - 42))

            if flags.fft:
                assert flags.multiplied_by_scalar

            if flags.baseline_corrected:
                assert flags.subtracted_or_added

            if metas:
                dataunit = metas[0].dataunit
                assert flags.kubelka_munk == (dataunit == UNIT_TYPES.KUBELKA_MUNK)
                assert flags.photoacoustic == (dataunit == UNIT_TYPES.PHOTOACOUSTIC)

                # Clear for interferograms and the phase array (arbitrary units).
                if metas[0].data_type == DATA_TYPES.INTERFEROGRAM:
                    assert not flags.truncated
                elif dataunit != UNIT_TYPES.ARBITRARY_UNITS:
                    assert flags.truncated


def test_annotations(spa_path):
    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for section_type in (SECTION_TYPES.BASIC_ANNOTATIONS, SECTION_TYPES.ANNOTATIONS):
            for section in spa.sections_of(section_type):
                annotations = section.payload
                records = annotations.records

                assert len(records) == annotations.count
                # Records are packed; the rest of the section is NUL padding.
                assert not section.raw[annotations.size:].strip(b"\x00")

                for record in records:
                    assert isinstance(record.type, ANNOTATION_TYPES)
                    record.text  # decodes

                    if section_type == SECTION_TYPES.ANNOTATIONS:
                        assert record.length == record.size


# Enum values seen in the samples that are not (yet) members.
UNLISTED_ENUM_VALUES = {}


def _structs(spa):
    for section in spa.active_sections:
        payload = section.payload

        if payload is None:
            continue

        yield payload

        if section.type == SECTION_TYPES.EXPERIMENT_INFORMATION and payload.payload is not None:
            yield payload.payload

        if section.type in (SECTION_TYPES.BASIC_ANNOTATIONS, SECTION_TYPES.ANNOTATIONS):
            yield from payload


def test_enum_values_are_known(spa_path):
    import enum

    from spa_parse.binary import EnumField

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for struct in _structs(spa):
            for name, field in type(struct).fields():
                if not isinstance(field, EnumField):
                    continue

                value = getattr(struct, name)
                label = (type(struct).__name__, name)

                if issubclass(field.enum, enum.Flag):
                    # Flags accept any bits; check that all are named.
                    known = 0

                    for member in field.enum:
                        known |= member.value

                    assert int(value) & ~known == 0 or value == ERROR_FLAGS.NOT_A_MEASUREMENT, label
                else:
                    assert isinstance(value, field.enum) or value in UNLISTED_ENUM_VALUES.get(label, ()), label


def test_error_maps_follow_bad_scan_counts(spa_path):
    # A map holds one bit per failed check, so it is set exactly when scans
    # were rejected; ADC_SATURATION is a warning on a kept scan.
    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for meta in spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM):
            for error_map, bad_scans in (
                (meta.collect_error_map, meta.bad_scans),
                (meta.background_collect_error_map, meta.background_bad_scans),
            ):
                if error_map == ERROR_FLAGS.NOT_A_MEASUREMENT:
                    continue

                assert bool(error_map & ~ERROR_FLAGS.ADC_SATURATION) == (bad_scans > 0)


def test_bench_features_are_driver_bitmaps(spa_path):
    # Whatever accessory_id decodes as a feature bitmap has only the bits
    # the bench driver and OMNIC set: the driver's 0x3C0021 base, the queried
    # features and OMNIC's RAMAN.
    from spa_parse import BENCH_FEATURES

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        bench = spa.bench_optics
        features = bench.bench_features if bench is not None else None

        if features is not None:
            known = 0x3C0021 | 0x07

            for member in BENCH_FEATURES:
                known |= member.value

            assert int(features) & ~known == 0


def test_collection_header_invariants(spa_path):
    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for meta in spa.payloads_of(SECTION_TYPES.METADATA_SPECTRUM):
            assert meta.flags & 0x8000

        meta = spa.spectrum_meta

        # Step-scan collections store the start time and a whole-second duration.
        if meta is not None and spa.stepscan_meta is not None:
            assert spa.header.extended_time == 0
            assert meta.measurement_time_cs % 100 == 0


def test_check_bitmaps_are_subsets_of_the_tests(spa_path):
    # Also supports the 100-byte AccessoryName: WarnBitmap is NO_PEAKS in the
    # samples from a newer OMNIC, a check their TestBitmap (0x01FF007F) has.
    from spa_parse import INFO_TYPES, QUALITY_STATUS

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for info in spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.EXPERIMENT_AND_ACCESSORY):
            assert info.WarnBitmap & ~info.TestBitmap == 0
            assert info.AbortBitmap & ~info.TestBitmap == 0
            assert info.WarnBitmap2 & ~info.TestBitmap2 == 0
            assert info.AbortBitmap2 & ~info.TestBitmap2 == 0

            expected = (
                QUALITY_STATUS.FAILED if info.AbortBitmap or info.AbortBitmap2
                else QUALITY_STATUS.WARNING if info.WarnBitmap or info.WarnBitmap2
                else QUALITY_STATUS.PASSED
            )
            assert info.Status == expected


def test_background_checks_store_what_they_measured(spa_path):
    from spa_parse import INFO_TYPES, QUALITY_TESTS

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for info in spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.EXPERIMENT_AND_ACCESSORY):
            ran = info.TestBitmap

            assert bool(ran & QUALITY_TESTS.BKG_SPECTRAL_RANGE) == bool(info.BkgLowCutOff or info.BkgHighCutOff)
            assert bool(ran & QUALITY_TESTS.BKG_CO2) == (info.BkgCO2Actual != 1.0)


def test_resolution_lies_within_the_checked_range(spa_path):
    # HiResolution / LoResolution bound the collect resolution; LoResolution
    # does not follow the scan count.
    from spa_parse import INFO_TYPES

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for info in spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.EXPERIMENT_AND_ACCESSORY):
            assert info.HiResolution <= info.SpecResolution <= info.LoResolution


def test_experiment_accessory_version_is_aux(spa_path):
    from spa_parse import INFO_TYPES

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        for section in spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION, INFO_TYPES.EXPERIMENT_AND_ACCESSORY):
            info = section.payload
            assert info.payload.Version == info.aux == 1
            assert info.payload.Status in (0, 1, 2)


def test_stated_sizes_match(spa_path):
    from conftest import MODIFIED_FILES, spa_id
    from spa_parse import SizeMismatchError

    with SPAFile(spa_path, mode="rb") as spa:
        if spa_id(spa_path) in MODIFIED_FILES:
            # Bytes inserted at 708 shift the blocks behind the key table.
            with pytest.raises(SizeMismatchError):
                spa.check_sizes()
        else:
            spa.check_sizes()


def test_convenience_attributes(spa_path):
    from spa_parse.spa_file import ATTRIBUTES

    skip_if_modified(spa_path)

    with SPAFile(spa_path, mode="rb") as spa:
        assert set(ATTRIBUTES) <= set(dir(spa))

        for name, lookups in ATTRIBUTES.items():
            value = getattr(spa, name)
            first = next((spa.payloads_of(*lookup) for lookup in lookups if spa.payloads_of(*lookup)), [None])[0]

            if first is None:
                assert value is None, name
            else:
                assert type(value) is type(first) and value.offset == first.offset, name

        assert spa.section_types == [section.type for section in spa.active_sections]
        assert len(spa.info_types) == len(spa.sections_of(SECTION_TYPES.EXPERIMENT_INFORMATION))
        assert spa.spectrum is not None and spa.spectrum_meta is not None


def test_raman_custom_y_axis_label():
    path = next((p for p in SPA_PATHS if "Raman Spectroscopy 1" in str(p)), None)

    if path is None:
        pytest.skip("Raman sample not present")

    with SPAFile(path, mode="rb") as spa:
        assert spa.custom_info.custom_y_axis == "Raman Intensity"
        assert spa.custom_info.custom_x_axis == ""



def test_raman_wavelength_axis_uses_the_laser():
    # The DXR files store the 785 nm laser line as raman_frequency.
    path = next((p for p in SPA_PATHS if "Raman Spectroscopy 1" in str(p)), None)

    if path is None:
        pytest.skip("Raman sample not present")

    with SPAFile(path, mode="rb") as spa:
        laser = spa.spectrum_meta.raman_frequency
        nm = spa.spectrum.axis("nm")

    assert 1e7 / laser == pytest.approx(785.17, abs=0.01)
    assert (min(nm), max(nm)) == pytest.approx((788.60, 823.94), abs=0.01)


def test_dcpem_background_slot_holds_the_other_channel():
    # DCPEM (two channels) writes one file per channel.  A file with a
    # background interferogram stores there the sample interferogram of
    # the file collected at the same time, never its own.
    from spa_parse import INFO_TYPES

    from conftest import MODIFIED_FILES, spa_id

    samples, backgrounds = {}, {}

    for path in SPA_PATHS:
        if spa_id(path) in MODIFIED_FILES:
            continue

        with SPAFile(path, mode="rb") as spa:
            infos = spa.payloads_of(SECTION_TYPES.EXPERIMENT_INFORMATION)
            if not any(i.info_type == INFO_TYPES.STEPSCAN and i.aux == 0x404 for i in infos):
                continue

            time = spa.header.datetime
            sample = spa.payloads_of(SECTION_TYPES.SAMPLE_INTERFEROGRAM)[0].values.tobytes()
            samples.setdefault(time, []).append(sample)

            background = spa.payloads_of(SECTION_TYPES.BACKGROUND_INTERFEROGRAM)
            if background:
                assert spa.spectrum_meta.background_gain == 0
                backgrounds.setdefault(time, []).append((sample, background[0].values.tobytes()))

    pairs = [
        (sample, background, samples[time])
        for time, entries in backgrounds.items()
        for sample, background in entries
        if len(set(samples[time])) > 1
    ]
    if not pairs:
        pytest.skip("no DCPEM channel pair")

    for sample, background, same_time in pairs:
        assert background != sample
        assert background in same_time
