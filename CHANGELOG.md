# Changelog

## 0.1.0 (2026-12-19)

First public release.

- Reads OMNIC `.SPA` files with all their sections: spectrum and interferograms, spectrum metadata, bench and optics, processing flags, comment, history, custom info, annotations, experiment information (step-scan, experiment and accessory, system status, peak tables, laser frequency, detector DC). Sections without a decoder are kept raw.
- Size checks for every stated size (`check_sizes()`).
- HDF5 export of single files and collections (`hdf5` extra), overview plots (`plot` extra), the `spa-parse` command.
- Experimental (`spa_parse.experimental`): reimplementations of OMNIC's interferogram transform, Kramers-Kronig, H2O/CO2 correction and atmospheric suppression; atmospheric correction from HITRAN line data (`hitran` extra).
- Format documentation in `docs/`.
