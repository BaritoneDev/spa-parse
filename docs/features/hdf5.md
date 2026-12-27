# HDF5 export (`spa_parse.hdf5`)

`to_hdf5(spa_or_path, target, compression="gzip", level=None, axes=False, overwrite=False)` and `to_hdf5_collection(paths, target, …)`.
- **Extras:**
    - `hdf5 = ["h5py"]`;
    - `hdf5-compression` adds hdf5plugin;
    - neither is a core dependency.
- **CLI:** `--hdf5 DIR [--compression gzip|zstd|blosc2|lz4|none]`.

**Layout version 1** (module docstring and README):
- **Ordering:** groups keep insertion order (link creation order tracked and indexed) in the logical order spectrum → spectrum_meta → interferograms → instrument → experiment → text → annotations → raw → sections. Attributes follow struct field order.
- **Field names** are the Python names.
- **`/spectra/<n>/`** (group files and saved reports) holds one spectrum each, with its title and times and the single-spectrum layout; the root then has no `/spectrum`.
- **Child spectra:** `/children/<name>` (`child_2` … `child_11`, `split_second_half`) holds each spectrum that OMNIC keeps with the main one, float32, with its meta fields as attributes; `/ratio_state` is written only when one of its fields is not 0. Both are absent from nearly every file.
- **OMNIC's own files:** `/quant_method` (header, options, `collection`, every named array), `/menu`, `/toolbar`, `/wheels`.
- **Series files** have `/series` (`values` as spectra × points with `time` and `x` as dimension scales, a `records` table, info, metadata, history), `/gram_schmidt`, `/profiles/<k>` and `/background/<n>` instead.
- **`/sections`** lists the key table with the HDF5 path of each section.
- **`/raw`** keeps every section without a decoder, so no information is dropped.
- **Parameter sets** (experiments, configurations, reports) are groups below `/experiment`. Fields an older block lacks are left out, arrays are array attributes, and the parts of the series set (`actions`, `gas_settings`) are subgroups.
- **Validation:** `check_sizes()` runs first; the output is written to `<name>.partial` and renamed on success, so a damaged SPA raises and leaves no file.

**Size.** Measured with h5py 3.16 on the plot subset and on all 1004 unmodified samples (gzip 0.79 × the SPA total, zstd 0.78 ×):
- **Metadata** went from 47 KB to 18 KB in `BlackWB1_01`. The changes:
    - **Compact attribute storage:** the attribute phase change is raised to 1000, because the default 8 moved larger sets into a fractal heap plus B-tree per object.
    - **Fixed-length UTF-8 strings:** variable-length strings cost a 4 KiB global-heap collection each.
    - **One-member enum types per attribute**, instead of committed types carrying all members (e.g. 144 bench names).
    - `libver` v110.
- **Floor:** what remains is HDF5's per-attribute cost (name, type and shape, about 60–80 bytes) for about 150 attributes. Small files therefore grow: a 5 KB Raman SPA becomes 15.6 KB, a 14.5 KB single beam 24 KB. Packing each struct into one compound attribute would save perhaps a third, at the cost of browsability; not done.
- **Arrays:** gzip 9 with shuffle reaches about 0.58 × raw for spectra and 0.73 × for interferograms. These are noisy float32 values, so lossless methods hardly do better: xz on the same bytes gains about 5 %. zstd ≈ gzip; blosc2 (bitshuffle) and lz4 are larger here.

| File | SPA | none | gzip | zstd | blosc2 | lz4 |
|---|---|---|---|---|---|---|
| `ATR.SPA` | 14520 | 26694 | 24371 | 24418 | 24186 | 25453 |
| `BlackWB1_01` | 133628 | 149431 | 111376 | 107986 | 120399 | 123747 |
| `Input Ba` | 21840 | 35959 | 25101 | 24913 | 25297 | 26263 |
| `Raman Spectroscopy 1` | 5364 | 15869 | 15583 | 15775 | 15634 | 15774 |
| `interfero.SPA` | 18620 | 26983 | 24589 | 24307 | 24481 | 25597 |
| `SiO2.SPA` | 97360 | 109533 | 86839 | 85486 | 88308 | 92553 |
| `11301_2-16` | 765916 | 778863 | 562578 | 555915 | 576364 | 605894 |
| `pDAP_2h_100C_10min` | 147800 | 160428 | 128160 | 128035 | 134794 | 138559 |

**Trade-offs, documented in the module:**
- Files written with zstd, blosc2 or lz4 need hdf5plugin (or the same filter plugin) to be read back.
- Fixed-length strings come back as `bytes` in h5py.

**Found on the way:** RepOD K7WUSF (Nicolet 6700) stores DetectorDC (0x9D) as 32 bytes: the first 8 of the 14 fields, with DC offsets of about −0.048 and counts of 200. Added as `experimental.DetectorDCParametersShort`, chosen by length.

**Tests:** `tests/test_hdf5.py` (skipped without h5py; plugin tests without hdf5plugin) covers:
- a synthetic round trip: order, arrays, enum names, flags, text, the annotation table, `/sections` paths and `/raw` bytes;
- overwrite, a damaged file (no output), unknown compression, plugin compressions and collections;
- the real subset, with values against `SPAFile`, the size bound `≤ SPA + 64 KiB`, and output in `test_files/hdf5/`.

**Update:**
- **Enum names:** every enum or flag attribute is followed by `<name>_name`, its string form (the member name, flag names joined with `|`, `NONE` when no flag is set, or `UNKNOWN (n)`). The `/annotations` and `/sections` tables have a `type_name` column. This costs about 2.5 KB in `BlackWB1_01`.
- **Computed properties:** the HDF5 export also writes each struct's computed properties after its fields: `SpectrumMeta.measurement_time` (seconds), `resolution`, `resolution_physical`, `opd_step`, `laser_wavelength_um`, `level_of_zeropadding`; `ExperimentAccessoryInfo.Version`; the experimental `LongParamSetTitle`/`body`. Bookkeeping properties (`offset`, `size`, …) are left out. The plot shows the measurement time.
- **Collections:**
    - each subtree has `source_name` and `source_path` (relative to the inputs' common folder);
    - `/files` (group, source_name, source_path) comes first, in input order;
    - duplicate stems get `_2`, `_3`, …
- **Bulk test:** `test_bulk_collection` writes the 241 files of zenodo 7921117 (many folders reuse names like "C (1).SPA") into one HDF5: 21.8 MB against 26.4 MB of SPA files.
