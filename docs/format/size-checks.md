# Size checks

Every size a header states is checked against what it points to (`SizeMismatchError`, `BinaryFormatError`). The checks run lazily on payload access; `SPAFile.check_sizes()` runs them all. OMNIC's own files (`strict_sizes` False) get looser rules, see [native files](native-files.md#in-spa_parse). All 870 unmodified samples pass. The modified `Input B` (4 bytes inserted at 708) is rejected; `test_stated_sizes_match` checks both.

| Stated by | Checked against | Rule |
|---|---|---|
| key record `block_offset` + `block_length` | the file | the block lies inside the file (`Section.check_bounds`, also for `raw`/`raw_view`) |
| key record `block_length` | the payload struct | exact (`BinaryStruct.check_size` via `build_payload`), except `TRAILING = "zero"`: annotation lists (sections preallocated about 3× the records) and system status (94 reserved bytes); those bytes must be NUL |
| `info_length` | the section | 6 + `info_length` fits; then NUL padding to a multiple of 4. For PEAK_TABLE, the length-prefixed text block ends the section (padded to 4) |
| `info_length` − 2 | the subtype struct | exact, as above |
| system status `rtflength`, `textlength` | the payload | both strings fit; the rest is the NUL block |
| annotation `count`, record `length` | the section, the record layout | records fit; `length` equals the computed size |
| `SpectrumMeta.spectrum_points`, `InterferogramMeta.ifg_points` | the SPECTRUM / interferogram sections | equal counts; section length a multiple of 4 (`DataArray.check_count`, on `values`, `view`, `x`, …) |
| `number_of_sections` | the key table | records fit before the first block (`_table_capacity`, existing) |

The survey behind these rules found no other deviation in the samples. Custom info is 728 bytes in all files: the 600 bytes after the two 64-byte boxes are four 150-byte axis labels, `custom_x_axis`, `custom_y_axis`, `custom_x_axis_abbrev` and `custom_y_axis_abbrev`, in OMNIC's order. "Raman Intensity" sits at +278 = `custom_y_axis` in the Raman files. `CustomInfoBoxes` is now 728 bytes, so the check is exact there too.

## Accepted sizes

Every version of a block that is known, from a file or from OMNIC's own reader, is accepted. Newer versions only add at the end, so a shorter block is the start of the same layout: fields it lacks are `None`, and setting them raises `ValueError`.

| Block | Bytes | Seen in |
|---|---|---|
| parameter sets (`ParameterSet`), quant header and options | any; OMNIC ends them at a field | [parameter sets](parameter-sets.md); quant header 374, 890/892; options 228 to 2540, 2650, 2940, 2982 |
| `StepscanInfo` | 78, 84, **86** | 78 and 84 in three experiment files; 84 is 6 bytes more than 78, all 0 there, and ends inside `Resolution` |
| experiment and accessory | 663 (`ExperimentAccessoryInfoShort`), **923** | both in files |
| `DetectorDCParameters` | 32, **56** | both in files |
| `MemberTitle` | 256 (`MemberTitleShort`), **264** | both in files |
| `CustomInfoBoxes` | 128 (the two boxes), **728** | 128 only in OMNIC's reader |
| `ProcessingFlags` | 2 + 4 per mask, padded to 4: 6/8, 10/**12**, 14/16 | 12; OMNIC reads the number of masks from the block and uses at most two |
| `InterferogramMeta` | 4 to 20 in steps of 4, **24** | 24; OMNIC accepts anything shorter |
| series records | header of 96 or **100** | 100 |

Another size than these raises `SizeMismatchError`: in spectra that has always meant a damaged file. `SpectrumMeta` (140) and `BenchOptics` (56) have had one size in every file since header version 200. Tests: `tests/test_sizes.py`.
