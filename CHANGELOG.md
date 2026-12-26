# Changelog

## 0.2.1 (2026-12-26)

- **Every known size of a block is accepted**; fields that an older, shorter block lacks are `None` ([size checks](docs/format/size-checks.md)). New are two older step-scan layouts, custom info without axis labels, processing flags with another number of masks, and shorter interferogram headers.
- **Quant methods** of newer OMNIC versions: the 29 fields they add to `method.options`, `method.collection` (how the standards were collected) and more arrays, such as `component_types` and `standard_laser_frequency`.
- `spa.ratio_state`, and the child spectra that OMNIC keeps with a spectrum (`spa.child_2` … `spa.child_11`, `spa.split_second_half`).
- Series settings in experiment files whose block does not state its type.

Fixed:

- The quant arrays called `component_types` and `composite_types` were the numbers of digits of the results: they are now `significant_digits` and `composite_significant_digits`, and the old names give the real types.
- `sections_of` and `payloads_of` compare the full 16-bit key, so a block of a quant method is not taken for a section of a spectrum.
- `SECTION_NAMES` and `HDF_GROUP_NAMES` call `NEWER_LAYOUT_ZEROS` `ratio_state` instead of `newer_layout_zeros`.

## 0.2.0 (2026-12-24)

Reads OMNIC's other file types.

- **Groups** (`.spg`) and saved reports: `SPAFile.spectra` gives each spectrum with its own title, time, metadata and interferograms.
- **Series** (`.srs`): `SRSFile` with the spectra, their times, the background, OMNIC's profiles and the Gram-Schmidt data.
- **Experiments, configurations and report templates** (`.exp`, `.con`, `.rpt`): 15 parameter sets field by field, menus, toolbars, wheel positions and report fields.
- **Quant methods** (`.qnt`): `SPAFile.quant_method`.
- **User libraries** (`.lbd`/`.lbt`): `Library`. Commercial libraries are refused.
- HDF5 export, plots and the `spa-parse` command work for all of these but libraries.
- `SPAFile.kind`, `Section.key`; section types are matched on the full 16-bit key.

Changed:

- `ExperimentInfo.payload` returns the parameter sets, so `spa.detector_dc` is no longer `None`. `spa_parse.experimental.parameter_set` still works, but `SpectralQualityParameters.body` is replaced by the decoded fields.
- `Contamination` and `Icing` read as `bool`.

## 0.1.1 (2026-12-24)

Corrected layouts. No decoded value of a spectrum changes in the samples: the affected fields are 0 there.

- `ExperimentAccessoryInfo`: `Contamination` is a 16-bit flag, not a float, and is followed by a second flag, `Icing`. `LPMMContamination` is gone: it was read across a memory pointer and that flag.
- Experimental parameter sets of OMNIC's experiment and configuration files:
    - `DisplayParameters`: wrong from `SIConfig` on;
    - `BenchAccessoryParameters`: wrong from `GCTLTemp` on; `ValWheelPos` is gone, it is not stored in these files;
    - `DetectorDCParameters`: `Parameter0`–`5` and `UnApplied` are floats;
    - `BenchParameters.Beamsplitter` is a slot number, not a beamsplitter code.

## 0.1.0 (2026-12-19)

First public release.

- Reads OMNIC `.SPA` files with all their sections: spectrum and interferograms, spectrum metadata, bench and optics, processing flags, comment, history, custom info, annotations, experiment information (step-scan, experiment and accessory, system status, peak tables, laser frequency, detector DC). Sections without a decoder are kept raw.
- Size checks for every stated size (`check_sizes()`).
- HDF5 export of single files and collections (`hdf5` extra), overview plots (`plot` extra), the `spa-parse` command.
- Experimental (`spa_parse.experimental`): reimplementations of OMNIC's interferogram transform, Kramers-Kronig, H2O/CO2 correction and atmospheric suppression; atmospheric correction from HITRAN line data (`hitran` extra).
- Format documentation in `docs/`.
