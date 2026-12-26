# SPG and SRS: groups and series

Checked on the sample files below and against how OMNIC reads and writes these files.

**Test files** (`scripts/fetch_test_files.py`, kept apart from the SPA files in `test_files/omnic_groups/`; the SPA tests only collect `*.spa`):
- **SpectroChemPy (pinned commit `08bb9b0`, git blob hashes):**
    - SPG: `wodger.spg` (2 spectra), `CO@Mo_Al2O3.SPG` (19, with sample and background interferograms), `nh4y-activation.spg` (55, with sample interferograms);
    - SRS: `GC_Demo`, `TGA_demo`, `rapid_scan`, `rapid_scan_reprocessed`, `high_speed` (50 MB), and `subdir/TGAIR-unreadable.srs` (its name is SpectroChemPy's; both SpectroChemPy 1.5.0 and `SRSFile` read it);
    - the default run fetches `wodger.spg`, `CO@Mo_Al2O3.SPG` and `GC_Demo.srs`; `--all` fetches the rest.
- **Zenodo 7777291 (CC-BY 4.0), with `--all`:** `d-BAX …SPG` (8 spectra) and `h-BAX …SPG` (11), ATR, 2021, with sample and background interferograms, written by a newer OMNIC (0x180 per member).
- **An OMNIC demo file** with 17 spectra and the `.SPG` extension, which is **not an ordinary SPG** (file type 16, see below).
- **Detection:** SPG has file type 10 in the header (u16 at 0x120); SRS has its own signature, "Spectral Exte File". The download check takes a `magic` argument.

## SPG: the SPA container, one block run per member

**Header.** File type 10, version 0x209 in older OMNIC versions. `key_table_blocks` (292) is the table capacity in steps of 16 records, as in SPA: 2/17/38/33 here, i.e. 32/272/608/528 slots. Offsets 296 and 300 hold the **last member's** collect time and ExtendedTime (OMNIC updates the header once per member written, so the last one stays); in all six files they equal the last member's 0x6B values, not the minimum.

**Member runs.** OMNIC writes, per member i, with `key_index = i`: 0x02, 0x6A, [0x92], **0x6B**, 0x69, 0x1B, 0x04, annotations, 0x03, then one 0x82 per info child. SpectroChemPy files: `02 6a 6b 69 1b 03 82 82[ 82]`. Newer OMNIC versions also write key 0x180 after 0x02; the two Zenodo files have it: `02 180 6a 6b 69 1b 03 82 82 82`. The info blocks of a member (0x82) all have `key_index` = i and are counted by `index_long` (0, 1, 2), where a single spectrum counts them in `key_index`.

**Member count and lookup.** OMNIC counts the key-0x02 records and reads member i by searching for (key, `key_index` = i, `index_long` = 0), first match. The **interferograms are matched the same way, by `key_index`**, not by position: they follow all members (per member `67 65 66 64` in CO@Mo, `66 64` in the others), written for child kinds 2, 3, 0, 1, data before meta. Check: each member's recomputed single beam S_i with its stored absorbance A_i must imply one background (log10 S_i + A_i constant). Pairing by `key_index` gives a spread < 1e-5 in wodger and nh4y; reversed or random pairings 0.10 and 0.53–0.69. CO@Mo holds subtraction results and cannot discriminate (0.0049 against 0.0051). In all files file order equals `key_index` order. **Direct check** on the Zenodo files, which have both interferograms: all 13 unprocessed spectra follow from their own interferograms to a relative rms of 6e-6 to 1.6e-5, and from another member's no better than 3.5e-2. The other 6 are subtraction results (flag `subtracted_or_added`, and in the history).

**Key 0x6B, member title (264 bytes):** title (256, NUL-filled), CollectTime u32 at +256, **ExtendedTime u32 at +260**. ExtendedTime 10/11 (wodger), 9–11 (nh4y), 82–86 (CO@Mo), 0 or 41 in the demo file (41 = the pre-521 junk value on `SPAHeader`). OMNIC applies the time fields only when the header version is above 0x208. Other OMNIC files have a 256-byte 0x6B (title only), so a struct must check the size.

**Newer OMNIC versions** add key 0x196 (0x96, reserved 1), 264 bytes, written after the members: a string at +0 and an integer at +0x104, `key_index` = list index. Probably references to external member files; no sample has one. They also store more child spectra per member.

**The demo file is a saved window or report, not an SPG:**
- file type 16 (the SpectroChemPy files have 10);
- `key_index` numbers display panes (0–7), not members; `index_long` tells the spectra of a pane apart (0, 1, 0x10000, …: probably window << 16 | trace), and all blocks of a spectrum share both numbers. Members 2–4 all have `key_index` 2, members 8–15 all have 6. A display block (0x82, info 0x20) opens each pane; 0xB5 and a 0x82 sit before the first 0x02, and 0xC1, 0xD6, 0xC7 close the file;
- 80 blocks overlap the next by 2 bytes (one by 1), all after a 0x82: the next block starts at `offset + 6 + info_length` while the table length is rounded up to 4. 196 of 278 offsets are unaligned for this reason;
- OMNIC's SPG reader, which asks for `index_long` 0, would not find most of them.
See [native files](native-files.md#saved-windows-and-reports-file-type-16).

### In spa_parse
- `SPAFile.spectra`: one `GroupMember` per spectrum, with the convenience attributes, lookups and x axis of its own sections, and `title`, `datetime`, `extended_time` from its 0x6B (`MemberTitle`). On the file itself the attributes give the first spectrum. `[spa]` for a file with one spectrum.
- Members are found by number, as in OMNIC: `key_index` in groups, (`key_index`, `index_long`) in saved reports. Blocks of no spectrum are in `SPAFile.group_sections`.
- `check_sizes()` checks every array against its own member's metadata; all six files pass.
- HDF5: `/spectra/<n>/` per member. Plot: `group_figure` (all spectra, one panel per unit), then an overview per member.
- Tests: `tests/test_groups.py`.

## SRS: a key table with 22-byte entries

Field names are OMNIC's.

**Header.** Signature "Spectral Exte File"; 0x11E = 0x1A, file type 0x0B at 0x120, version (521, 970 or 960) at 0x122, `key_table_blocks` at 0x124, entry count at 0x126 (24–33). Byte 292 is the table capacity, as in SPA, **not a "reprocessed" flag**: the first block always sits at 304 + 22·16·blocks (GC and reprocessed 15 → 5584; TGA 72 → 25648; high speed, rapid scan and TGAIR 39 → 14032). The writer computes it as entries/16 + 1.

**Key table.** From 304, 22 bytes per entry: u16 key, u64 offset, u32 length, u32 `key_index`, u32 `index_long` (for 0x82: info class << 16 | instance, e.g. 0x00290002). Blocks are back to back and the last ends at EOF, apart from freed gaps; key 1 is a freed slot, as in OMNIC's other own files (GC has one). All six files, TGAIR included, are fully described by their tables: **no byte-signature search is needed.**

**Whose block is it?** `key_index` 1 is the series, 0 the background (`index_long` 0 and 1 for a forward and a reverse one), k ≥ 2 a profile.

| Key / `key_index` | Content | Struct |
|---|---|---|
| 0x02, 0x6A, 0x69, 0x92, 0x1B / 1 | metadata, bench, flags, custom info, history of the series | as in SPA |
| 0x145 / 1 (264 B) | series info | `SeriesInfo` |
| 0x02, 0x6A, 0x69, 0x03, 0x6B / 0 | the background (single beam; an interferogram in rapid scan) | as in SPG, but **ascending** |
| 0x12C / 1 (1896 B) | data descriptor | `SeriesDescriptor` |
| 0x12D / 1 | the series | `SeriesRecord` |
| 0x6E / 0…9 | Gram-Schmidt basis: u32 time, float32 values (absent in high speed) | `BasisVector` |
| 0x6F / 0 | Gram-Schmidt interferograms: u32 ny, u32 points, ny × points float32 (high speed: 10 × 100 of 0xFF) | `GramSchmidtInterferograms` |
| 0x82 class 0x6E (676 B) | display settings | `SeriesDisplayParameters` |
| 0x82 class 0x29, instance k (1200 B) | OMNIC's spectrum header of profile k: title ("Gram-Schmidt", "Area: 1750 - 1150 cm-1"), time axis | `SpectrumHeaderParameters` |
| 0x70 / k | profile k, float32[ny] | `ProfileValues` |
| 0x1B / k, 0x69 / k | profile k's history and flags | as in SPA |

**Data descriptor (0x12C).** Size = 900 + 332·(dimensions − 1).

| Offset | Content |
|---|---|
| +0, +4, +8 | size, version 1, bytes per value (4) |
| +12, +48 | 1 if the data is in another file, and its name (260) |
| +16, +20 | the data's key 0x12D, 0 |
| +24 | record header: 1 = 100 bytes, else 96 |
| +28 | contents, bits: 1 record headers, 2 `SpectrumMeta`, 4 `BenchOptics` |
| +32, +36, +40, +44 | offsets of `SpectrumMeta` (0), `BenchOptics` (140), the records (196); 292 = 196 + 96, which does not count the longer record header |
| +308 | title (256): "Blob Title" |
| +564 | number of dimensions (4) |
| +568 | the dimensions, 332 bytes each: u32 type (`DIMENSION_TYPES`: X 0, Y 1, Z 2, index 8), i64 first, i64 last, f32 scale (0.001), u32 count, u32 unit, two labels of 150 bytes (short, long) |

**Series (0x12D):** `SpectrumMeta` (140) + `BenchOptics` (56) + ny records. ny = (length − 196)/(100 + 4·nx) is whole in every file and equals the counts in 0x145 and 0x12C. A record:

| Offset | Field | Values |
|---|---|---|
| +0 | u32 NumScans | 4, 5, 1, 32, 16 |
| +4 | u32 StartTime | centiseconds (GC record 0: 152 = 0.0253 min, named "0.025 min") |
| +8, +12 | f32 Temperature, Pressure | high speed 191.0 and about 800; newer OMNIC versions convert mmHg to hPa |
| +16 | Title (64) | "Linked spectrum at 0.025 min." |
| +80, +84 | f32 XPosition, YPosition | 0 |
| +88 | u32 DetectorID | OMNIC's own ID: 1 MCT/A, 14 DTGS TEC, 33 MCT high D*, 12 DTGS KBr |
| +92 | f32 PeakHeight | −3.55 in GC, ±5 by turns in high speed |
| +96 | u32 Direction | 0; in high speed 1 for every negative PeakHeight |
| +100 | nx float32 | |

**Everything runs from the low to the high wavenumber**, the background too, although `SpectrumMeta` +0x10 holds the high end as in SPA. The descriptor's X endpoints do not tell: they descend in TGA, high speed and TGAIR. Evidence: NH₃ at 930/966 in TGA, CO₂ at 668 and 2349 in TGAIR, C–H and C=O in GC; OMNIC's own "Area: 1750 - 1150" profile (correlation 0.987 ascending, −0.16 descending); the water lines in the four single-beam backgrounds, which appear mirrored (near 800 and 3000 cm⁻¹) if read in SPA order.

**Series info (0x145, 262 B):** +0 u16 SeriesType (`SERIES_TYPES`: 0 GC/IR, 1 TGA/IR, 2 rapid scan, 9 high speed); +2 title[64]; +66/+70/+74 f32 MinRange, MaxRange, StepSize in minutes, +78…+86 the same for a second dimension; +90 u32 MaxSpectra (= ny); +94 u16 Converted, +96 u32 NumConverted; +100/+104 f32 flow-cell and transfer-line temperatures (GC 220/220); +108 u16 GramSchmidtOffset (10), +110 u16 GramSchmidtIfgPts (100; 49 in rapid scan); +112/+116 u32 phase points and transform points (200, 1024); +120 u16 NumDimensions, +122 u16 ZUnits, +124/+156 short and long z label (32 each); +188…+222 the same for the second dimension; +254/+258 f32 SpectraMin, SpectraMax.

**Gram-Schmidt.** The profile is ‖(I − QQᵀ)gᵢ‖ with Q from 0x6E and gᵢ the 0x6F rows. With Q made orthonormal again it equals the stored profile to 1e-7 in both rapid scans and 4e-8 in TGAIR. In GC and TGA the first three values of every basis vector are leftover memory, so there the profile cannot be recomputed from the basis (correlation 0.59 and 0.99).

**Absolute time.** Header 296 is garbage in GC and high speed and 0 in reprocessed files. Use the background's 0x6B time; the history says "Collect Series on …".

**Older layouts, which OMNIC still reads; not in the samples**: series info under 0x6D (100 B) or 0x97, and a block per spectrum instead of 0x12D: 0x6C (80-byte header: scans, time, temperature, pressure, title), 0x94 (the 96-byte header) or 0xD5 (that header plus the values). `SRSFile` rejects them.

### In spa_parse
```python
with SRSFile("run.srs") as srs:
    x, times, values = srs.to_numpy()     # values: (spectra, points), times in minutes
```
- `SRSFile` (read-only): `info`, `spectrum_meta`, `bench_optics`, `description_history`, `records` (each with `time`, `title`, `values`), `times`, `x` (ascending), `backgrounds` (with the attributes of an `SPAFile`), `profiles`, `basis_vectors`, `gram_schmidt`, `descriptor`, `display`, `check_sizes()`.
- HDF5: `/series`, `/gram_schmidt`, `/profiles/<k>`, `/background/<n>`. Plot: `series_figure`. The command line recognises the signature.
- Tests: `tests/test_series.py`.

**More keys, from the series writer's code only:** 0x06, a float32 matrix (u16 rows, u16 columns, u16 0, values), 0x1F, float32 values without a header, 0x93 and, in newer OMNIC versions, 0x14B: a u32 size and that many bytes. Contents unknown; they stay raw.

**Open:** what the number before a basis vector (its Time, 0 everywhere) counts; data in an external file and the older layouts (no samples).

## SpectroChemPy's SRS reader
Version 1.5.0 (21 Dec 2026) reads all six files, with the same spectra as `SRSFile`, bit for bit, and the first background. It finds the blocks by searching for a byte sequence, of which it needs exactly 3 hits in GC, TGA and high-speed files, and recognises reprocessed rapid scans by byte 292 (the table capacity), so another file could still fail there. Times are evenly spaced between the first and the last and rounded to 0.001 min; the stored times differ by up to 0.0015 min. The second background, the profiles, the Gram-Schmidt data and the values per spectrum (scans, temperature, pressure, peak height, direction) are not returned.
