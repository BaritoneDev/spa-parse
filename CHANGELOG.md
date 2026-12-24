# Changelog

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
