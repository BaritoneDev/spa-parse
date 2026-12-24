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
