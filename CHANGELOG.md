# Changelog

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
