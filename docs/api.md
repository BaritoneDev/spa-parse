# Python API overview

How the parser is organised. Usage examples are in the main README.

## Building blocks

- **`binary/`:** a fixed-offset field framework. `BinaryStruct` subclasses declare descriptors (`UInt16`, `Float32`, `Enum8/16/32`, `FixedString`, `CString`, `Bytes`, `BitField`, `Timestamp32`, …) at byte offsets; reads and writes go straight to the memory-mapped file. Structs inherit fields and `SIZE` from base structs.
    - `BitField(offset, shift, width)` fields are *overlay* fields: they may share bytes with each other and with a byte field.
    - `CString` reads up to the first NUL (OMNIC leaves stale text after the NUL in some buffers); `FixedString` strips NUL padding.
    - `TRAILING` (None / `"zero"` / `"any"`) and `check_size()` decide what a section longer than its struct may contain; `OLDER_SIZES` lists the shorter versions that older OMNIC versions write, whose missing fields read `None` ([size checks](format/size-checks.md#accepted-sizes)).
    - `decode_text`/`encode_text` round-trip text losslessly in the file's code page ([overview](format/overview.md#text-encoding)).
- **`enums.py`:** every section key, info subtype and enum or flag type. Values outside an enum stay plain ints; `test_enum_values_are_known` checks the samples.
- **`names.py`:** `SECTION_NAMES` / `INFO_NAMES`, the attribute names.

## `SPAFile`

`SPAFile(path, mode="r+b", encoding="cp1252")` maps the file, validates the header and reads the key table.
- **Typed payloads.** `section.payload` builds the struct registered in `structs/payloads.py` (`SECTION_PAYLOADS`, `INFO_PAYLOADS`), or returns `None`; `section.raw` / `raw_view` always give the bytes. Section 0x82 gives an `ExperimentInfo` with its own `.payload`, `.raw` and `.tail_raw`.
- **Lookup:** `spa.sections_of(type, info_type=None)` and `spa.payloads_of(...)` return all matches in file order.
- **Convenience attributes:** `spa.<name>` returns the first payload of that kind, or `None`. They are read lazily through `__getattr__`/`__dir__`; `spa_file.ATTRIBUTES` lists them: `spectrum_meta`, `spectrum`, `ifg_meta`, `ifg`, `ifg_bg_meta`, `ifg_bg`, `comment`, `description_history`, `processing_flags`, `bench_optics`, `custom_info`, `annotations` (either annotation type), and for the experiment-information subtypes `experiment_accessory`, `system`, `laserfreq`, `stepscan_meta`, `peak_table`, `detector_dc`, …. `ratio_state` is the block `NEWER_LAYOUT_ZEROS`; `child_2` … `child_11` and `split_second_half` (each with a `_meta`) are the spectra OMNIC keeps with the main one. Experiment information as a whole has no attribute. Tests: `test_convenience_attributes` (real data: every attribute equals the first `payloads_of` result) and `test_convenience_attributes_synthetic`.
- **Groups:** `spa.spectra` gives the spectra of a `.spg` file, each with the same attributes as a file (`spa.spectra[3].spectrum`); `[spa]` for a single spectrum, so a loop works for both. `spa.group_sections` holds blocks of no spectrum. They are counted from 0, in the order of the file, not by time (SpectroChemPy sorts by time unless told otherwise); `spa.spectrum` and the other attributes of the file itself give the first one.
- **Child spectra:** extra spectra or interferograms that OMNIC stores with a spectrum, so that it can repeat a calculation later. `ifg` and `ifg_bg` are the common ones. `child_2` and `child_3` hold the dark measurements of an NIR correction, `split_second_half` the second half of a bidirectional scan or the reference of a quantification, `child_11` the spectrum that something was subtracted from; nothing is known to write `child_4`, `child_5` and `child_11`. No sample has any of these, so they are `None` in nearly every file. The main spectrum is the final result either way. In a group they belong to one spectrum: `spa.spectra[2].child_2`.
- **Series:** `SRSFile` opens `.srs` files (GC-IR, TGA-IR, rapid scan); `x, times, values = srs.to_numpy()` ([SPG and SRS](format/spg-srs.md)).
- **Libraries:** `Library` reads user libraries (`.lbd`/`.lbt`); commercial ones are refused ([libraries](format/libraries.md)).
- **Kind:** `spa.kind` (`FILE_TYPES`): spectrum, group, experiment, configuration, quant method or saved report. `section.key` is the u16 key, `section.type` its `SECTION_TYPES` member or the key itself.
- **Quant methods and configurations:** `spa.quant_method` ([native files](format/native-files.md#quant-methods-type-4)), with `header`, `options`, `collection` (the collection settings of the standards, newer methods only) and the arrays per component, class or composite, `spa.menu_items`, `spa.toolbar_buttons`; `spa.wheels` of an experiment, `spa.report_fields` of a report template.
- **Parameter sets:** `spa.data_collection_parameters`, `spa.bench_parameters`, `spa.search_parameters`, … of an experiment or configuration ([parameter sets](format/parameter-sets.md)).
- **Lists and shortcuts:** `spa.section_types`, `spa.info_types` (file order), `spa.datetime`, `spa.title`, `spa.number_of_sections`.
- **Validation:** sizes are checked lazily on payload access, and `spa.check_sizes()` runs every check at once ([size checks](format/size-checks.md)).
- **Errors:** `SizeMismatchError` (a stated size disagrees) and `BinaryFormatError` (a structure runs past its bounds).

## Optional modules

| Module | Extra | Page |
|---|---|---|
| `spa_parse.plot` | `plot` (matplotlib) | [overview plot](features/plot.md) |
| `spa_parse.hdf5` | `hdf5` (h5py), `hdf5-compression` (hdf5plugin) | [HDF5 export](features/hdf5.md) |
| `spa_parse.experimental` | none | the transform: OMNIC's in `transform` ([transform](processing/transform.md)), the options beyond it in `transform_extensions` ([extensions](processing/transform-extensions.md)); OMNIC's post-processing in `kramers_kronig`, `gas_correction`, `atmospheric_suppression` ([post-processing](processing/post-processing.md)); beyond OMNIC, `atmospheric_model` ([HITRAN](processing/atmospheric-model.md); needs the `hitran` extra) |
| `spa_parse.units` | none (scipy for constants) | [axis conversions](format/spectrum-and-interferograms.md) |
