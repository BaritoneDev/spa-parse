# spa_parse documentation

Reference notes on OMNIC's file formats (.SPA spectra, .SPG groups, .SRS series, .EXP experiments, .CON configurations, .QNT quant methods, .RPT reports, .LBD/.LBT libraries) and on how `spa_parse` reads them. Most of it was established from sample files; claims carry their evidence (file counts, tests) and hypotheses are marked as such.

## File format

| Page | Contents |
|---|---|
| [Overview](format/overview.md) | header, key table, section types, text encoding |
| [Data blocks](format/spectrum-and-interferograms.md) | `SpectrumMeta`, interferogram metadata, float arrays, x axes, unit conversions |
| [Other sections](format/sections.md) | bench and optics, comment, history, custom info, raw blocks |
| [Processing flags](format/processing-flags.md) | the bit field block (6 or 12 bytes) |
| [Annotations](format/annotations.md) | both annotation section types |
| [Experiment information](format/experiment-info.md) | the 0x82 container and its subtypes: step-scan, experiment and accessory, system status, peak tables, laser frequency, detector DC |
| [Parameter sets](format/parameter-sets.md) | collect, bench, search, quality, series and report settings in experiments and configurations |
| [Step-scan](format/step-scan.md) | what the 520 step-scan files show |
| [Measurement time](format/measurement-time.md) | how the duration follows from the settings (step-scan and rapid scan) |
| [Enum values](format/enums.md) | values found in the samples and in OMNIC's value lists |
| [Unknown fields](format/unknown-fields.md) | what is still unknown, and open hypotheses |
| [Size checks](format/size-checks.md) | every stated size and what it is checked against |
| [SPG and SRS](format/spg-srs.md) | group and series files |
| [Native files](format/native-files.md) | OMNIC's experiment, configuration, quant and report files in the SPA container |
| [Libraries](format/libraries.md) | OMNIC spectral libraries (.lbd/.lbt) |

## Processing

| Page | Contents |
|---|---|
| [Interferogram to spectrum](processing/transform.md) | OMNIC's collect pipeline (scaling, end repair, detector linearization) and the reimplemented transform (OMNIC's only) |
| [Transform extensions](processing/transform-extensions.md) | options beyond OMNIC: Mertz ramp shapes, detrending, Forman, the phased fill, sub-sample ZPD corrections |
| [Post-processing](processing/post-processing.md) | OMNIC's Kramers-Kronig, H2O/CO2 correction and atmospheric suppression |
| [Atmospheric correction from HITRAN](processing/atmospheric-model.md) | beyond OMNIC, optional `hitran` extra: a PCR method built from HITRAN lines, and a per-spectrum fit |

## Features

| Page | Contents |
|---|---|
| [Python API](api.md) | how the parser is organised |
| [Overview plot](features/plot.md) | `spa_parse.plot` |
| [HDF5 export](features/hdf5.md) | `spa_parse.hdf5`, layout and size |

## Background

| Page | Contents |
|---|---|
| [Test data](samples/README.md) | sample sources, local files, what each dataset contributed |
| [SpectroChemPy cross-checks](references/spectrochempy.md) | agreement and differences with the SpectroChemPy OMNIC reference |
