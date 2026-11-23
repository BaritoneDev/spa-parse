# Python API overview

How the parser is organised. Usage examples are in the main README.

## Building blocks

- **`binary/`:** a fixed-offset field framework. `BinaryStruct` subclasses declare descriptors (`UInt16`, `Float32`, `Enum8/16/32`, `FixedString`, `CString`, `Bytes`, `BitField`, `Timestamp32`, …) at byte offsets; reads and writes go straight to the memory-mapped file. Structs inherit fields and `SIZE` from base structs.
    - `BitField(offset, shift, width)` fields are *overlay* fields: they may share bytes with each other and with a byte field.
    - `CString` reads up to the first NUL (OMNIC leaves stale text after the NUL in some buffers); `FixedString` strips NUL padding.
    - `TRAILING` (None / `"zero"` / `"any"`) and `check_size()` decide what a section longer than its struct may contain ([size checks](format/size-checks.md)).
    - `decode_text`/`encode_text` round-trip text losslessly in the file's code page ([overview](format/overview.md#text-encoding)).
- **`enums.py`:** every section key, info subtype and enum or flag type. Values outside an enum stay plain ints; `test_enum_values_are_known` checks the samples.
- **`names.py`:** `SECTION_NAMES` / `INFO_NAMES`, the attribute names.

## `SPAFile`

`SPAFile(path, mode="r+b", encoding="cp1252")` maps the file, validates the header and reads the key table.
- **Typed payloads.** `section.payload` builds the struct registered in `structs/payloads.py` (`SECTION_PAYLOADS`, `INFO_PAYLOADS`), or returns `None`; `section.raw` / `raw_view` always give the bytes. Section 0x82 gives an `ExperimentInfo` with its own `.payload`, `.raw` and `.tail_raw`.
- **Lookup:** `spa.sections_of(type, info_type=None)` and `spa.payloads_of(...)` return all matches in file order.
- **Convenience attributes:** `spa.<name>` returns the first payload of that kind, or `None`. They are read lazily through `__getattr__`/`__dir__`; `spa_file.ATTRIBUTES` lists them: `spectrum_meta`, `spectrum`, `ifg_meta`, `ifg`, `ifg_bg_meta`, `ifg_bg`, `comment`, `description_history`, `processing_flags`, `bench_optics`, `custom_info`, `annotations` (either annotation type), and for the experiment-information subtypes `experiment_accessory`, `system`, `laserfreq`, `stepscan_meta`, `peak_table`, `detector_dc`, …. Experiment information as a whole and `NEWER_LAYOUT_ZEROS` have no attribute. Tests: `test_convenience_attributes` (real data: every attribute equals the first `payloads_of` result) and `test_convenience_attributes_synthetic`.
- **Lists and shortcuts:** `spa.section_types`, `spa.info_types` (file order), `spa.datetime`, `spa.title`, `spa.number_of_sections`.
- **Validation:** sizes are checked lazily on payload access, and `spa.check_sizes()` runs every check at once ([size checks](format/size-checks.md)).
- **Errors:** `SizeMismatchError` (a stated size disagrees) and `BinaryFormatError` (a structure runs past its bounds).

## Optional modules

| Module | Extra | Page |
|---|---|---|
| `spa_parse.plot` | `plot` (matplotlib) | [overview plot](features/plot.md) |
| `spa_parse.hdf5` | `hdf5` (h5py), `hdf5-compression` (hdf5plugin) | [HDF5 export](features/hdf5.md) |
| `spa_parse.experimental` | none | parameter-set structs and the transform: OMNIC's in `transform` ([transform](processing/transform.md)), the options beyond it in `transform_extensions` ([extensions](processing/transform-extensions.md)); OMNIC's post-processing in `kramers_kronig`, `gas_correction`, `atmospheric_suppression` ([post-processing](processing/post-processing.md)); beyond OMNIC, `atmospheric_model` ([HITRAN](processing/atmospheric-model.md); needs the `hitran` extra) |
| `spa_parse.units` | none (scipy for constants) | [axis conversions](format/spectrum-and-interferograms.md) |
