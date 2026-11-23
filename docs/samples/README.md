# Test data

Tests that need real data run against the `.SPA` files in `test_files/`, which git ignores; without files they are skipped. `scripts/fetch_test_files.py` downloads the public samples (the full source list, with licences and checksums, is in the script); see the main README for usage. The data is not ours: cite the records when using the files in anything published.

## Sources

| Source | Files | Notes |
|---|---|---|
| `spectrochempy_data` (pinned commit) | 2 SPA, plus SPG/SRS in `test_files/omnic_groups/` | no licence declared |
| `pricebenjamin/SPA-file-reader` | iS10 temperature series | no licence declared; single-sided, 0.5 cm⁻¹ |
| Zenodo records with loose SPA files | 17 records | CC-BY-4.0, CC0, CC-BY-SA-4.0 |
| Zenodo 14170891 | 148 | archaeological-sediment library |
| Zenodo 12626814 | 225 | African ungulate enamel |
| Zenodo 7921117 | 241 unique (RAR) | silk fibroin |
| RepOD UBHXDG | 8 | polystyrene / peracetic acid |
| RepOD IPYGOD, MXFV2V, 0D2C0O, K7WUSF, AN0AV8 | 134 | see below |
| Zenodo 13358746 | 23 new of 24 | step-scan photoluminescence, Deflate64 zip (needs Info-ZIP `unzip`) |
| Zenodo 10839570 | 481 new of 1740 (483 unique) | step-scan photoluminescence; only the SPA members of a 2 GB zip are fetched, with HTTP range requests |
| local `spa_files.zip` | 62 | private, see below |

Not included: Dryad doi:10.5061/dryad.vmcvdnd28 (CC0), which refuses unauthenticated downloads.

**File names and comments are hand-written labels.** They are used to infer meanings through correlation, never as ground truth: `tests/test_file_names.py` checks the acquisition parameters in names and comments only in aggregate, per dataset (at least 90 % agreement per parameter), with OMNIC's own history as the reference where it states the value.

## Local samples (`spa_files.zip`)

Private files go in a zip directly in `test_files/`. `python scripts/fetch_test_files.py --no-download` (and any normal run) unpacks its `.SPA` members to `test_files/<zip name>/`, skipping duplicates of files already present. `spa_files.zip` gives 62 files: step-scan (SST, PEM, DCPEM), format variants (absorbance, Kubelka–Munk, photoacoustic, log(1/R), reflectance, single-sided, bidirectional, phase array) and several detectors. One file duplicated a public one and was skipped.

- **Modified file:** `spa_files/testing omnic/PEM/… - Input B.SPA` is `Input A` with `FF FF FF FF` inserted at offset 708 (in the zero block), without updating the section table. It is listed in `tests/conftest.py` `MODIFIED_FILES`; the layout-invariant tests skip it and the size checks reject it.
- Many were collected while varying one setting and are named after it (`NAMED_AFTER` in `tests/test_file_names.py`, each value checked against the file). Some carry their acquisition parameters in the file name or the comment box.

**Confirmed: setting → field**
- Units: `dataunit` for absorbance, log(1/R), reflectance, Kubelka–Munk, photoacoustic and transmittance.
- `data_type` / `xunit` for IFG and single beam; `points_before_zpd` for single-sided (128).
- `number_of_background_scans` (34); `bad_scans` / `background_bad_scans` (2; 16 and 5).
- `ExperimentAccessoryInfo.Window` (Ge, KBr), `AccessoryName` / `SmartAccessoryID` (ATR, Transmittance, none).
- `BenchOptics.detector` (DTGS, InGaAs, MCT-A).
- Custom info filled to the brim (63 characters + NUL per box).
- Name and comment parameters (`Det`, `BS`, `res`, `x`, `g`, `AP`, `OptVel`, `Spc`, `StT`, `dT`, `StF`, `Srng`) map to detector, beamsplitter, resolution, scans, gain, aperture, optical velocity, sample spacing and the step-scan timings.

**Labels that disagree with the file** (`KNOWN_MISMATCHES`, checked against the file itself):
- Both `PL_H07592B_…`: the name says `res=32`; the file and OMNIC's own history say 16.
- `SampleSpacing2(_box)`: the comment says `Spc=2`; the step-scan block records 1, so the setting was not applied.
- `STAR…10-13-15`: the comment says `AP=50`; the file records 10.

**Settings that are not stored in the file:** bidirectional on/off, "minimize scan length", background before/after the sample, reset bench, Y-limits, and survey scan on/off in rapid scan (step-scan has `StepscanInfo.SurveyScan`). Pairs differing only in these settings differ only in the measured `noise` (+0x18) and `burst_peak_height` (+0x48). Blanking appears only in the history ("Blank on … From 31.0000 to 32.0000").

## RepOD datasets

Added after resolving each dataset with the Dataverse API (`/api/datasets/:persistentId/?persistentId=doi:10.18150/<id>`):

| Dataset | File (datafile id) | Contents |
|---|---|---|
| IPYGOD | `FT_IR.zip` (99920) | 13 SPA (10 unique, 1 also in the test set), absorbance and single beam |
| MXFV2V | `A_2.zip` (67868) | 101 unique SPA, absorbance; `A_1.zip` has no SPA |
| 0D2C0O | `FTIR.zip` (33032) | 4 SPA, %reflectance, Smart Collector DRIFT |
| K7WUSF | `2-FTIR.zip` (102029) | 18 SPA, %T, DTGS with DetectorDC records |
| AN0AV8 | `10min.SPA` (99091), `FTIR_ FeFER` (99097, no extension) | 2 single SPA files, Nexus 870 |

- The archives are saved under dataset-prefixed names, because IPYGOD and UBHXDG both ship a `FT_IR.zip`.
- **Licences:** the Dataverse API reports none for these datasets; the IDs in the script are as given for the datasets.

## What the datasets contributed

Each finding is documented where it belongs; this is the index.

| Data | Findings |
|---|---|
| first public samples | peak tables (0xAB), the 95-byte `Accessory` string, file version 521 |
| sediment library | the 17-record key table ([overview](../format/overview.md#key-table)), `SEARCHTABLE` ([experiment information](../format/experiment-info.md)) |
| enamel set | one string per comment line ([sections](../format/sections.md)) |
| RepOD | accessory ID 24 "Smart Collector", `Status` = 2, the 32-byte DetectorDC, the end-repair ramp in three 6700 sets ([transform](../processing/transform.md)) |
| K7WUSF | DetectorDC: DC level and background fingerprint ([transform](../processing/transform.md)) |
| `zenodo/21396092` (MCT) | no detectable linearization; the gain factor ([transform](../processing/transform.md)) |
| Zenodo 10839570 / 13358746 | [step-scan](../format/step-scan.md) and [measurement time](../format/measurement-time.md) |
| local samples | the named bits of the [processing flags](../format/processing-flags.md), custom info, the rounded `resolution` |

All unmodified files pass `check_sizes()`.
