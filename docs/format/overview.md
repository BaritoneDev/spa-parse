# SPA file layout: header and key table

The OMNIC SPA layout as `spa_parse` reads it. Offsets are in bytes from the start of the file unless stated otherwise. The blocks have their own pages: [data blocks](spectrum-and-interferograms.md), [other sections](sections.md), [processing flags](processing-flags.md), [annotations](annotations.md), [experiment information](experiment-info.md). [Size checks](size-checks.md) lists every stated size and what it is checked against.

## Header

| Offset | Field | Notes |
|---|---|---|
| 0 | magic "Spectral Data File\r\n" | shared by SPA, SPG and OMNIC's experiment, configuration and quant files; SRS uses "Spectral Exte File". OMNIC compares it only up to its NUL: bytes 21–29 are never written and hold leftover memory in some experiment files ([native files](native-files.md#container-rules-from-omnics-code)) |
| 30 | title | |
| 288–291 | `file_type`, `version` | `version` (OMNIC `HeaderVersion`) 970 in most files, 521 (older) in the Raman, silk-fibroin, bone and pentazole files |
| 292 | `key_table_blocks` | key-table capacity in blocks of 16 records; see [key table](#key-table) |
| 294 | `number_of_sections` (nlines) | |
| 296 | `datetime` | OMNIC `CollectTime`: uint32 seconds since 1899-12-31, **UTC** |
| 300 | `extended_time` | OMNIC `ExtendedTime`: hundredths of a second of `datetime`. Stored as `extended_time_raw`; `extended_time` is `None` in files older than header version 521 unless the value is 0, since OMNIC ignores it there |
| 304 | key table | 16-byte records |

- **Timestamp is UTC:** confirmed by one series whose history text shows the same moments 8 hours earlier (US Pacific time in February).
- **Timestamp and `extended_time`.** OMNIC fills them, together with `measurement_time_cs` (`Duration`), in one of three ways:
    - **Multi-scan rapid scan:** `datetime = start + elapsed_ms // 1000` and `extended_time = (elapsed_ms % 1000) // 10`, so the stored time is the end of the collection to 0.01 s. `elapsed_ms` is the difference of two millisecond tick counts and the start is in whole seconds. `extended_time` therefore repeats across collections that take equally long: 62 in a whole 85 s series, 61/62 or 13/14 in others. `Duration` is the same elapsed time scaled to the requested number of scans, so `extended_time` is not `measurement_time_cs % 100`.
    - **Step-scan and single-scan collections:** `datetime` is the start and `extended_time` 0. `Duration` is the collection driver's time, in whole seconds in all step-scan files. Samples: all 520 step-scan and all 30 single-scan rapid files.
    - **A third path** (timing by the PC clock) gives `extended_time = measurement_time_cs % 100`; no sample uses it.
    - 39 of the 488 header-version-521 rapid-scan files have `extended_time` 0; unexplained. OMNIC reads it only for header version ≥ 521. In SPG files 296 and 300 hold the last member's CollectTime and ExtendedTime ([SPG and SRS](spg-srs.md)).
- **Header validation:** `SPAFile` checks the magic and marker on open. The marker at 286 is `1A 00`, or `00 00` in some older (header version 521) demo spectra shipped with OMNIC. Both are accepted; writes store `1A 00`.

**Open:**
- **Timestamp overflow:** the uint32 overflows on 2036-02-06, and library/retrieved files (with `LIBRARY_GRID_SLOT` keys) can store a counter at 296 instead of a date. Not handled; noted on `SPAHeader.datetime`.
- **Library/retrieved files:** SpectroChemPy treats a file as library/retrieved when it has a 0x53 record *and* the byte after the active records is 0x01 (an `0x01` slot grid), and then ignores the timestamp and the acquisition fields. No sample has 0x53 or such a grid; the byte after the records is 0 in 1285 files, and in the 224 files with a full 16-record table it is the first byte of the data header (3). The library samples we have (Zenodo 14170891) carry ordinary acquisition dates.

## Key table

Each 16-byte record (`SectionMeta`, exposed on `Section`):

| Offset in record | Field | Notes |
|---|---|---|
| +0 | key (one byte) | the section type, `SECTION_TYPES` |
| +1 | `reserved` | 0x01 for the 128-byte zero block (key 0x80) |
| +2 | `block_offset` | |
| +6 | `block_length` | |
| | `key_index` | numbers the records sharing a key: 0 for the first, 1 for the second, … (all 2333 records; `test_key_index_counts_records_per_key`). Only experiment information (0x82) ever goes above 0 |
| | `index_long` | 0 everywhere |

- **The key table is not always 16 slots.** One library file (`Limonite_China…` in the sediment library) has 17 records, and its first block is at 0x430, i.e. 48 slots. `SPAFile` takes the table capacity from the first block that an active record points to (16 in all other files), and rejects files whose records would overlap that block. SPG files have capacities of 32–608 slots.
- **The header states the capacity:** `key_table_blocks` (292) × 16 equals the capacity in every sample: 1 in 1508 SPA files, 3 in the Limonite file, and 2, 17, 33 and 38 in the four SPG files (32, 272, 528 and 608 slots). OMNIC apparently grows the table in steps of 16 records. Checked by `test_header`.
- **`NEWER_LAYOUT_ZEROS` (0x80):** a 128-byte block (key 0x80, reserved 0x01), zero in almost all samples. Struct: `RatioState` (`spa.ratio_state`), with the three numbers below.
  - OMNIC writes it from a zeroed buffer: two u32 at offsets 0 and 4, and in newer OMNIC versions a third at offset 8.
    - **Offset 0, the ratio/display mode.** The ratio writes it. While it is 1–999 OMNIC re-ratios from the stored NIR darks (child kinds 2/3) on reprocessing; +1000 switches that off. 100 shows the TQ reference (kind 10), 101 says that kind 11 is there too. Offset 4 is a number that TQ Analyst sets to 1 in some spectra it recalculates; meaning unknown.
    - **Offset 8, a ratio sign marker (newer OMNIC versions).** The newer OMNIC ratio multiplies its result by −1 when the (background, sample) markers are (1, 2), (2, 1) or (0, 1), and the result takes the background's marker; older OMNIC's ratio has no such rule. No newer OMNIC code writes 1 or 2: the phase correction writes 0 and everything else copies. It looks like the planned replacement for the de Haseth sign flip newer OMNIC removed ([transform](../processing/transform.md)), but as shipped it does nothing. A reader should report it, not apply it. From OMNIC's code only.
  - In the samples offset 8 is 0 except in one DCPEM file (`PEM/Sat Mar 29 09-48-18 2025 … - Input B.SPA`), where it is −1 (0xFFFFFFFF); its channel A has 0. Newer OMNIC can't write −1 there (its values fit in 16 bits), so the origin is unknown: a later OMNIC or the dual-channel collection path. Reading is unaffected.
- A file can contain several experiment-information (0x82) sections.

## Section types

| Key | Name | Page |
|---|---|---|
| 0x02 | `METADATA_SPECTRUM` (`SpectrumMeta`, 140 bytes) | [data blocks](spectrum-and-interferograms.md) |
| 0x03 | `SPECTRUM` (float32 array; can hold a standalone interferogram) | [data blocks](spectrum-and-interferograms.md) |
| 0x04 | `USER_TEXT_COMMENT_BOX` | [sections](sections.md) |
| 0x1B | `DESCRIPTION_AND_HISTORY` | [sections](sections.md) |
| 0x64 / 0x65 | interferogram metadata (24 bytes) | [data blocks](spectrum-and-interferograms.md) |
| 0x66 / 0x67 | sample / background interferogram | [data blocks](spectrum-and-interferograms.md) |
| 0x68 / 0xBB | basic annotations / annotations | [annotations](annotations.md) |
| 0x69 | `PROCESSING_FLAGS` (6 or 12 bytes) | [processing flags](processing-flags.md) |
| 0x6A | `BENCH_SETTINGS_AND_OPTICS` (56 bytes) | [sections](sections.md) |
| 0x80 | `NEWER_LAYOUT_ZEROS` (128 bytes) | above |
| 0x82 | `EXPERIMENT_INFORMATION` | [experiment information](experiment-info.md) |
| 0x92 | `CUSTOM_INFO_1_2` (728 bytes) | [sections](sections.md) |
| 0x01 | `LIBRARY_GRID_SLOT` (was `UNKNOWN_LIBRARY_SLOT`) | in OMNIC's experiment and configuration files key 1 marks a **freed slot** (OMNIC sets it when it rewrites a block and reuses the slot later); whether that is its meaning in spectra too is open, no spectrum has one ([native files](native-files.md#container-rules-from-omnics-code)) |
| 0x53 | `RETRIEVED_FROM_LIBRARY` | stays raw; no samples |
| 0x7B–0x7E, 0x86–0x8D | child spectra: `METADATA_CHILD_n` (24 bytes) / `CHILD_n` (float32) for kinds 2, 3, 4, 5, 11, and `METADATA_SPLIT_SECOND_HALF` / `SPLIT_SECOND_HALF` (0x88 / 0x8B; kind 10) | `ChildSpectrum` and `InterferogramMeta`; no samples. Older OMNIC versions have kinds 2 and 3 only. Reserved byte 0x01. When it reads them, OMNIC puts a word in front of the title: "Ratio1" to "Ratio4" for kinds 2 to 5, "SubRef1" for 10 and "Minuend1" for 11; it gives kinds 2 to 5 the axes of an interferogram, and 10 and 11 those of the main spectrum. Kinds: 2/3 NIR dark correction (collection stores the dark interferograms; the ratio stores the dark single beam, or in %R modes 4/13 the reference, as kind 2 and the background dark as kind 3; older OMNIC has the same dark logic but keeps no darks in the result); 4/5 copied, saved and read but created by no newer OMNIC code, probably the other two of the four darks; 10 the OMNIC Series split 2nd half, **or** the TQ reference when 0x80 offset 0 = 100; 11 the minuend of a subtraction, the spectrum that kind 10 was subtracted from (offset 0 = 101; earlier versions of this page called it the TQ difference spectrum). Newer OMNIC's TQ writes the kind 10 reference; nothing writes kind 11 or 101, they are only read. kind 0 and 1 are the background and sample interferograms (0x65/0x67, 0x64/0x66). The meta holds six u32: points, two header words, peak position, physical peak position, laser frequency. A bidirectional (split) collection stores its first half as the sample data (physical peak position 1024) and its second half under 0x88/0x8B (OMNIC keys 0x188/0x18B). With "Split bidirectional interferograms" the OMNIC Series add-on writes that half after its own processing chain, so it is a processed spectrum, not a raw interferogram; the axes that OMNIC gives it agree. Not confirmed on a file |

**Key width.** OMNIC's directory record holds the key as a u16. `Section.type` is the `SECTION_TYPES` member whose full key matches (`section_key`: the member's value, plus 0x100 for `EXTENDED_SECTION_TYPES`), else the u16 itself. So a quant method's 0x7B is not taken for the child spectrum 0x17B, nor 0x182 for experiment information. The member values stay the low bytes, as released in 0.1.0.

OMNIC's experiment, configuration and quant files use many more keys; see [native files](native-files.md). Group files add 0x6B (`MEMBER_TITLE`); see [SPG and SRS](spg-srs.md).

## Text encoding

OMNIC writes text in the Windows code page of the writing PC and doesn't record which one. `SPAFile(path, encoding=...)` sets it; the default is `cp1252`. Zenodo 16108826 is a Polish install and needs `cp1250` ("Rozdzielczość"). latin1 decoded €, curly quotes and dashes wrongly.
- `FixedString(encoding=None)` uses the file's encoding.
- `binary.decode_text`/`encode_text` keep bytes the code page leaves undefined (0x81, 0x8D, 0x8F, 0x90, 0x9D in cp1252) as same-valued code points, so text round-trips losslessly. A character that can't be encoded is refused, never written as a different character.
- Text is localised free text (history, peak tables, settings), so it is not parsed for keywords.
