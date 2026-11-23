# SPG and SRS: what compatibility would take

**Test files** (`scripts/fetch_test_files.py`, kept apart from the SPA files in `test_files/omnic_groups/`; the SPA tests only collect `*.spa`):
- **SpectroChemPy (pinned commit `08bb9b0`, git blob hashes):**
    - SPG: `wodger.spg` (2 spectra), `CO@Mo_Al2O3.SPG` (19, with sample and background interferograms), `nh4y-activation.spg` (55, with sample interferograms);
    - SRS: `GC_Demo`, `TGA_demo`, `rapid_scan`, `rapid_scan_reprocessed`, `high_speed` (50 MB), and `subdir/TGAIR-unreadable.srs` (unreadable for SpectroChemPy too);
    - the default run fetches `wodger.spg`, `CO@Mo_Al2O3.SPG` and `GC_Demo.srs`; `--all` fetches the rest.
- **Detection:** a file is SPG when it has more than one `0x02` key record. The download check now takes a `magic` argument (SPA/SPG "Spectral Data File", SRS "Spectral Exte File").

## SPG: close, the container is the SPA container
`SPAFile` already opens all four SPG files, and every block decodes with the existing structs: data header, bench, flags, history, comment, custom info, annotations, experiment info, data and interferograms. `check_sizes()` passes for the three SpectroChemPy files.

Changes needed:
1. **Per-spectrum access.**
    - Blocks of one spectrum are consecutive runs starting at `0x02`, e.g. `02 6a 6b 69 1b 03 82 82` in the SpectroChemPy files and `02 6a 92 69 1b 04 03 6b` in an older OMNIC demo group.
    - The **interferogram blocks are not in the runs**: all `0x64`–`0x67` records follow the last spectrum (19 of each for 19 spectra in `CO@Mo_Al2O3`). Matching them to spectra by order is a hypothesis (the reference says the same).
    - The demo group also has blocks before the first `0x02` (`0xb5`, `0x82`).
    - Proposal: `SPAFile.spectra`, a list of per-spectrum views, each with its own `payloads_of`, the convenience attributes, and the x axis and point count from **its own** `0x02`. Group-level blocks would go to `SPAFile.group_sections`.
2. **Arrays bind to the first header today.** `Spectrum.x` and `DataArray.check_count` use the first `METADATA_SPECTRUM`. The demo group mixes 8 point counts (460 to 7467) in its 17 spectra, so spectrum 2 onwards would get a wrong axis or a false `SizeMismatchError`. Fix: bind each array to its own spectrum view (item 1).
3. **Key 0x6B, title and timestamp** (264 bytes): a 256-byte title, a `Timestamp32` at +256 and 4 unknown bytes. Present once per spectrum in all four SPG files. It needs a `SECTION_TYPES` member and a small struct.
4. **Header meaning:** offset 296 is the minimum of the per-spectrum `0x6b` timestamps (reference: observed), not an acquisition time. Offset 300 reads 11 or 88, the same range as SPA's `extended_time` (0–99). `SPAFile` should report `kind = "SPG"` and document this.
5. **Older writer (demo group):**
    - blocks start at unaligned offsets;
    - experiment-info sections are still `6 + info_length` rounded up to 4, but the 1–2 padding bytes are leftover data (e.g. `0953`, `436f`) rather than NUL;
    - `ExperimentInfo.check_size` must accept non-NUL padding (keeping the length rule), or the SPG writer variant must be recognised;
    - the group also carries subtypes 0x20 (display), 0x73/0x74 (report), and keys 0x95, 0xb5, 0xc1, 0xc7 and 0xd6, all raw today.
6. **Outdated comment:** `SPAFile._table_capacity` says an SPG "is rejected"; it is not. The capacity is 32–608 slots for these files.
7. **Plot and HDF5:**
    - one overview per spectrum, or a stacked overview;
    - HDF5 `/spectra/<n>/…` with the single-spectrum layout per member, plus `/title_timestamps`;
    - the collection writer already has the per-member model.

## SRS: a separate reader
SRS shares only the 16-byte key-record *format* and the 140-byte data-header *layout*:
- **Signature:** "Spectral Exte File". `SPAFile` rejects it in `_validate_header`, so the SPA/SPG and SRS code paths stay separate.
- **Key table:** only record 0 is meaningful (key 0x02, `block_offset` = series-header base, length 0, tail `8c 00 00 00 01 00`). The other "records" are unrelated data, with offsets beyond the file and lengths like 375128170, so the key-table capacity logic does not apply.
- **Series header** (base = key 0 offset, e.g. 5584 in `GC_Demo`):
    - its first 140 bytes **decode with `SpectrumMeta`**: 1738 points, %T, 3999.7–649.9 cm⁻¹, 4 scans, laser 15798.25, sample spacing 1.0;
    - beyond that (reference): +188 velocity, +208 history, +938 series name, +1002/+1006/+1010 first/last/step time in minutes, +1026 number of spectra, +1036/+1040 TG/GC temperatures, +1044/+1046 Gram-Schmidt offset and points, +1200 initial history.
- **Data:** fixed-stride records of 84 + 4·nx + 16 bytes:
    - the 84-byte prefix starts with the name, and has the minimum y at +76;
    - nx float32 values, in **ascending** x, unlike SPA;
    - a 16-byte trailer with the elapsed time in centiseconds.
  The records are located through byte signatures (`02 00 00 00 18 00 00 00 00 00 …`), not the key table. The background record has its own header, with ascending endpoints.
- **After the series:** a Gram-Schmidt matrix, and SeriesProfile blocks (Area / Chemigram) with ASCII labels.
- **Header byte 292:** 0x27 pristine, 0x0f reprocessed (`GC_Demo`: 0x0f; `TGA_demo` has 0x48). In SPA and SPG the same field is the key-table capacity (`key_table_blocks`); SRS tables are laid out differently, so it can't mean that here.
- Proposal: an `SRSFile` class sharing `BinaryFile`, the descriptors and `SpectrumMeta`, with:
    - a `SeriesHeader(SpectrumMeta)` struct that adds the fields beyond +140;
    - a signature scanner for the series, background and data positions;
    - a `SeriesRecord` struct (prefix, payload, trailer);
    - `x` (ascending, per record) and a time axis (`first + i·step`, with absolute times from offset 296 when its header copies agree);
    - the Gram-Schmidt and profile blocks found dynamically.

  `TGAIR-unreadable.srs` (two `0x02`/`0x38` records in its table) should be the negative or edge case. Rapid-scan series hold interferograms (x unit 2).
