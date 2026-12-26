# Other sections: bench, text, custom info, raw blocks

## Bench settings and optics (`BenchOptics`, key 0x6A, 56 bytes)

Fixed layout: bench, detector, beamsplitter and source enums at +0…+12 (stored codes, which OMNIC translates to its own IDs; see [enums](enums.md)), ADC bits at +16, high-pass/low-pass filters at +20/+24, OMNIC's `SGH`, `SGL`, `SGP1` and `SGP2` at +28…+40 (`sgh` … `sgp2`: reserved, 0 in all samples), gain at +44, optical velocity at +48 and `accessory_id` at +52.
- **`accessory_id`** (OMNIC `AccessoryID`) is copied at collection from the bench parameter `Accessories`, and identifies the accessory unit:
    - it is constant per accessory unit across years and datasets (Smart iTR 37249 throughout a 2017 series; iD5 ATR 28463 in 2019–2023);
    - it differs between units of one type (three iD7 ATRs: 92149, 93648, 95802; Smart Orbits 1008002 in 2009 and 1102007 in 2024), and several values read like YYMMnnn serials (1008002, 1102007, 906003);
    - it is 0 in all 520 step-scan files, the Raman files and one iS10 file, and 1 for the E.S.P. transmission holder (ID 1), which is not a step-scan indicator;
    - 10000, 0x3F0027 (4128807) and 0x7F0023 occur without a smart accessory; 0x3F0027 is also a value of `Accessories` in OMNIC's bench parameter sets. These are the bench driver's feature bitmap (`BENCH_FEATURES`, decoded by `BenchOptics.bench_features`), shown by Thermo's bench status tool as "Accessories Bitmap". The driver builds it from fixed bits, so OMNIC's smart-accessory experiment files have only 0x3F0021/23/27 and 0x350023/0x370021/23, whatever their accessory. The low words' resemblance to accessory types (39 Smart OMNI Transmission, 35 Smart Orbit) is a coincidence. 0x3F0027, for example, reads as auto-tune, variable aperture, validation wheel, bench ready and both filter lists selectable; 0x7F0023 adds a manually set low-pass filter. Variable aperture is set on every bench except a Nicolet 4700, or one that reports none; all iS-series files have it.
- `max_aperture` (OMNIC `MaxAperture`, data header +88) likewise comes from the bench parameter `MaxAptDia` (id 28).
- `gain` scales the single beam: OMNIC divides the transform by it ([transform](../processing/transform.md)).

## Comment (`USER_TEXT_COMMENT_BOX`, key 0x04) and history (`DESCRIPTION_AND_HISTORY`, key 0x1B)

Both are `TextSection`s: strings in the file's code page the size of the whole section. `.text` is the string decoded with the file's encoding, with NULs at both ends treated as padding (one local history section starts with 4 NUL bytes). Writing `.text` keeps the section length and refuses text that leaves no room for the NUL.
- **History:** one NUL-terminated string in all files, padded with 1–4 NULs to a multiple of 4 (`test_text_sections_are_one_padded_string`). It is localised free text and not parsed further.
- **Comment:** one NUL-terminated string per line. All 225 enamel files have two-line comments stored as `line1\0line2\0`, while the history quotes the same comment with CR LF between the lines. `Comment.lines` returns the strings, and `Comment.text` joins them with CR LF (writing splits them again). The local step-scan samples use the comment for their acquisition parameter string.

## Custom info (`CUSTOM_INFO_1_2`, key 0x92, 728 bytes)

`CustomInfoBoxes`: two 64-byte boxes, `custom_info_1` and `custom_info_2`, each holding up to 63 characters + NUL (confirmed by a local sample filled to the brim). The 600 bytes after them are four 150-byte axis labels, `custom_x_axis`, `custom_y_axis`, `custom_x_axis_abbrev` and `custom_y_axis_abbrev`, in OMNIC's order. "Raman Intensity" sits at +278 = `custom_y_axis` in the Raman files. OMNIC also reads a 128-byte version with the two boxes only. Adding a box also adds a "Custom info 1 added on …" history line.

## Raw blocks

A section type without a registered struct has `payload is None`; its bytes stay available through `Section.raw` / `raw_view` (and `ExperimentInfo.raw` for unregistered info subtypes). This covers unknown keys.
