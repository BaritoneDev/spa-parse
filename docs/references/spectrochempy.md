# SpectroChemPy OMNIC reference

The SpectroChemPy OMNIC format reference (`docs/sources/devguide/file_formats/omnic/`: index, `common.rst`, `spa.rst`, `spg.rst`, `srs.rst`, `reader.rst`) is based on 5937 SPA files, of which 81 hold interferograms and 1 is Raman. Every point below was checked against our samples.

## Agreements

- **Header:** title at 30, `nlines` at 294, the timestamp at 296 (UTC, 1899-12-31 epoch, 2036 rollover) and the key table at 304 with 16-byte records; block position at +2 and length at +6.
- **Block sizes:** `0x02` 140 bytes, `0x6a` 56, `0x69` 12, `0x80` 128.
- **Data header (`0x02`):**
    - x endpoints at +16 ("Last X", sample 0) and +20 ("First X");
    - +28 scan points, +32 and +40 peak position (u32 and f32, the argmax of the interferogram), +44 FFT points, +52 background scans, +56 background gain, +68 duration × 100;
    - +80 reference frequency, +84 sample spacing, +92 aperture, +96 Raman laser frequency;
    - Δx = sample_spacing / (2 · reference frequency); N_hat = 2 · (+48) and FFT = N_hat · 2^zero-fill, which is our `level_of_zeropadding`.
- **`0x6a`:** +16 ADC bits, +20/+24 filters, +44 gain, +48 velocity.
- **Unit codes:** every documented mapping matches `UNIT_TYPES`.
- **`0x79` anchors:** +10, +90, +154 and +413 are our `ParamSetFileName`, `ExperimentTitle`, `ExperimentDesc` and `AccessoryName`.
- **Key roles:** 0x01 grid, 0x03 (which may hold a standalone interferogram), 0x04, 0x1b, 0x66/0x67, 0x80 and 0x92.

## Differences

**Where the reference does not match the samples:**
- **Key records:** the key is one byte, followed by a reserved byte. The 128-byte zero block is key 0x80 with reserved 0x01. `xunit` and `dataunit` are likewise one byte each.
- **Data header +48:** the reference states +48 = N_stored − P. That holds for every standalone interferogram (5 files) and for 347 files with a sample interferogram, but not for 597 others (e.g. `BlackWB1_01`: 12200 stored points, peak at 6100, +48 = 8192). In 942 of 944 files +48 is a power of two: the nominal points after the centreburst, OMNIC's `ResolutionPts` (`resolution_points`).
- **`0x79` anchor +670:** the reference puts the "duplicate or prefixed path-like text" at +670. In all 978 records byte +670 is the high byte of the preceding float (`TotalAbsorbLevel`: 0x3F for 1.0, 0x42 for 50.0), and the text starts at **+671**: our `LongParamSetFileName`, 260 bytes ending at `info_length`. A reader starting at +670 reads a junk first character.
- **Reads beyond 140 bytes:** the reader falls back to "header +188" for the velocity. That is `0x6a` +48 only when `0x6a` follows `0x02`, which is not the case in newer files (0x80 follows). We always use the key table.

**What we decode that the reference leaves UNKNOWN:**

| Block | Reference | spa_parse |
|---|---|---|
| 0x6a +0..+12 | unknown codes | bench, detector, beamsplitter and source enums, with the numbering checked against the samples |
| 0x6a +52 | not mentioned | `accessory_id` (OMNIC `AccessoryID`, identifies the accessory unit) |
| 0x69 (12 bytes) | unknown | `ProcessingFlags`: the number of masks (u16) and two u32 masks, bits 0–41 named after OMNIC's JCAMP-DX labels (FFT, ratio, %T→absorbance, subtraction, baseline correction, truncated, …) |
| 0x64/0x65 (24 bytes) | unknown companions | `InterferogramMeta` (ifg points, scans, ZPD, reference frequency) |
| 0x82 0x9e / 0x9d / 0xa6 | unknown | SYSTEM_STATUS (RTF and text strings, NUL block), DETECTOR_DC (OMNIC "OFFS", 14 or 8 fields), LASERFREQ (INSTSPEC), all recognised as OMNIC class IDs |
| 0x82 0x79 between +413 and +670 | unresolved numbers and padding | every field named from OMNIC's parameter list (warn/abort bitmaps, resolution limits, background and spectrum check levels, test bitmaps) |
| 0x92 | unknown | two 64-byte boxes plus four 150-byte custom axis labels |
| 0xab, 0xbb, 0x68 | not mentioned | peak and search tables, annotations |
| header 288–293 | unknown | `file_type`, `version`, `key_table_blocks` (key-table capacity / 16) |
| data header | "other fields not assigned" | +0 data type, +24 noise, +72 burst peak height, +76 phase correction, +88 max aperture, +100–108 stage x/y/z, +112 flags, +116/+120 old units/type, +124/+128 bad scans, +132/+136 collect error maps |
| transform | not stored | the transform itself, reimplemented (`experimental.transform`) |

**Variant handling in the reader** (`read_omnic.py` at 5e10d34; the standalone `spectrochempy-omnic` package is an older copy with none of it):
- **Library/retrieved:** a 0x53 record plus 0x01 as the byte after the active records. The timestamp and the acquisition fields are then dropped. It matches none of our samples; see [overview](../format/overview.md#header). The check reads the first block instead when the table is full (224 of our files), so it relies on 0x53 alone there.
- **Old layout:** the velocity at header +188 is valid only when 0x6a follows 0x02. The main reader now takes 0x6a; `spectrochempy-omnic` still reads +188, which gives 0 in newer-layout files.
- **Raman:** header +96 is used as the laser frequency only when the x unit is Raman shift.
- **SRS:** families are told apart by searching for marker strings, header 292 (0x27/0x0F) marks reprocessed rapid-scan series, and the timestamp is trusted only when a copy sits at a known offset for that family.
- The header `version` (970/521) is not read, and nothing depends on the OMNIC version.

**In the reference, not decoded here:**
- **0x6b** (SPG; 264 bytes): a 256-byte title, an OMNIC timestamp at +256 and 4 unknown bytes. Not in our SPA samples, but present in OMNIC experiment files and in all SPG files; see [SPG and SRS](../format/spg-srs.md).
- **0x53** (library/retrieved text): `SECTION_TYPES.RETRIEVED_FROM_LIBRARY` exists but stays raw; there are no samples.
- **SPG and SRS containers:** see [SPG and SRS](../format/spg-srs.md).
