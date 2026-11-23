# Experiment information (key 0x82)

## Container

Each 0x82 section is an `ExperimentInfo`: a header `info_type:uint16`, `info_length:uint32`, `aux:uint16`, then the subtype payload. A file can contain several 0x82 sections, and `key_index` numbers them.
- `info_length` counts the bytes after itself (aux included), so the subtype payload is `[+8, +6 + info_length)`. The section is padded to 4 bytes with NULs. This holds for all subtypes in the samples.
- **Subtypes are OMNIC object class IDs**, and the field names of subtype N are OMNIC's own parameter names. Keep one layout per subtype; the SpectroChemPy reference warns against a universal record layout.
- **`aux`:** for the parameter-set subtypes it is the first struct field (OMNIC's `Version`); for EXPERIMENT_AND_ACCESSORY it is `Version` too (1 in all 919 records). The other registered subtypes give it their own meaning: STEPSCAN step mode, PEAK_TABLE result format (`RESULT_FORMATS`: 1 text, 2 RTF, 3 WMF, 4 EMF), SYSTEM_STATUS (always 2) and LASERFREQ (0 or 1, meaning unknown). They have no OMNIC name list to say otherwise.
- **Python:** `ExperimentInfo.payload` (the subtype struct, via `INFO_PAYLOADS`), `.raw`, `.tail_raw`, `.tail_block` and `.tail_text`, plus `.result_format` for PEAK_TABLE. Unregistered subtypes have `payload is None`.

| Subtype | Name | Struct | Size |
|---|---|---|---|
| 0x64 | `STEPSCAN` | `StepscanInfo` | 86 (`info_length` 88) |
| 0x79 | `EXPERIMENT_AND_ACCESSORY` | `ExperimentAccessoryInfo`, or `ExperimentAccessoryInfoShort` in older files | 923, or 663 |
| 0x9D | `DETECTOR_DC` (was `UNKNOWN_157`) | experimental: `DetectorDCParameters` / `DetectorDCParametersShort` | 56 or 32 |
| 0x9E | `SYSTEM_STATUS` | `SystemStatusInfo` | variable + 94 zero bytes |
| 0xA6 | `LASERFREQ` | a single `Float32` | 4 |
| 0xAB | `PEAK_TABLE` | `PeakTableInfo` + result block | 524 + block |

- **Older 663-byte layout:** the same fields without the trailing 260-byte `LongParamSetFileName` (`ExperimentAccessoryInfoShort`), in older (header version 400) spectra. `Version` (aux) is 1 there too. `INFO_PAYLOADS` lists both layouts, and `build_payload` takes the one whose size matches.

OMNIC's own files use many more subtypes (parameter sets).

Subtypes whose OMNIC parameter set has no name list (set id = 1000 + subtype), from newer OMNIC's code:

| Set | Subtype | Content |
|---|---|---|
| 1156 | 0x9C | spectral quality check; uses list 1120, 69 fields |
| 1158 | 0x9E | verification status text, 5 fields |
| 1166 | 0xA6 | instrument spectrum info, 2 fields |
| 1171 | 0xAB | result object, list 10171 |
| 1178 | 0xB2 | extra info, list 10178, 3 fields |
| 1188 | 0xBC | NIR dark correction: enable, mode flags, four dark spectra |

The TQ quantification result (subtype 0xB0 inside the 0xAF container) isn't spectral data.

**What newer OMNIC's TQ and Series write.** In the TQ result record field 22 is the number of decimal digits per component (u16, default 4) and field 23 a measurement-type code. Newer OMNIC's new TQ tools write an info record 0xA9 holding a serial-number string (not in `INFO_TYPES`; no samples), and can save SPA files with a corrected laser frequency, a changed point count or an interpolated axis. TQ attaches the method's reference spectrum as child kind 10 with 0x80 offset 0 = 100 ([overview](overview.md)). Spectra extracted from a series no longer get the series' temperature, pressure and pathlength metadata. From OMNIC's code; not yet confirmed on a file.

## Step-scan (`StepscanInfo`, 0x64)

86 bytes, sequentially packed: mixed `UInt16`/`Float32`, `Int16` enums (`TRSDCCOLLECT`, `TRSADDACDC`, `SURVEYSCAN`) and `OBCFILTERS` (`OBCFiltersField`: four 2-bit fields, `OBC_LPF_TYPES`/`OBC_HPF_TYPES`).
- `info_length` is 88 (aux + 86) in all 520 step-scan files, so the u16 at 0x56 is alignment padding (zero everywhere).
- The step mode is in the info header: `ExperimentInfo.stepmode_flags` / `stepmode_type` decode `aux` as `STEPMODE_FLAGS` and `STEPMODE_TYPES`. Modes seen: AMSST, AMSSTextA, DCPEM.
- `SampleSpacing` follows the sample-spacing setting (2.0 in the `SettingsSST/16-45-07` files), while `SpectrumMeta.sample_spacing` stays 1.0.
- Field meanings found in the data (settling window, `Resolution`, phases, …): [step-scan](step-scan.md).
- **Names and widths from newer OMNIC's step-scan parameter set** (31 fields: `aux` = ScanControl, then the 86 bytes). Checked on the 520 step-scan samples.
  - `TRSNPtsAvg` is a u32 at 0x18 (points averaged; 0 counts as 1), and `PMAmplitude` a u32 at 0x46. Legacy split each into a u16 and an unknown; the upper halves are 0 in all 520 step-scan files.
  - 0x3A is `ACDCFactor` (default 1.0; 1.0 everywhere), and 0x4A is `MiscFlags` (u16; bit 0x10: the 16-bit spectrometer digitizer, clear: a Gage board; 0 everywhere).
  - Units: `TRSDelay` is the post-trigger delay in ns plus 50, `TRSIDwell` the initial point spacing in ns. `PMAmplitude` code n means 0.5 + ⌊n/2⌋ wavelengths (n < 10, else 0.5); the samples hold 1, 5 and 7. In TRS mode OMNIC's report also multiplies it into the sample time, so it may be a time-slice index there; no TRS sample exists to check this.
  - ScanControl (`aux & 0x9F`): 0x05 dual-channel AM (`AMSSTDC`) and 0x07 dual-channel PM with external demodulation (`PMSSTDCextDemod`), 0x17 PM with DC collect (A) + external modulation (B) (`PMAASYNCdemodB`); 9 counts as 0x81 (TRS). The samples hold 0x01, 0x21 and 0x404 only.

## Experiment and accessory (`ExperimentAccessoryInfo`, 0x79)

A fixed 923-byte layout that matches `info_length − 2` in all records. The structure is packed (no alignment): offsets after byte 1 are odd (2 + 80 + 64 + 255…).
- **Strings:** `ParamSetFileName` (+10), `ExperimentTitle` (+90), `ExperimentDesc` (+154), `AccessoryName` (+413, 100 bytes) and `LongParamSetFileName` (payload 0x297 = section +671, **260** bytes = MAX_PATH, ending at `info_length`). `LongParamSetFileName` duplicates or prefixes `ParamSetFileName`.
- **Padded strings are clean:** `test_info_string_padding_is_empty` fails if any padded string in an experiment-info struct ever holds data after its NUL.
- **Enums:** `Window` (`WINDOW_TYPES`) and `SmartAccessoryID` (`ACCESSORY_TYPE`; new IDs in [enums](enums.md)).

### Field names

Names follow OMNIC's "SpecQualResults" parameter list, which has the struct's order. Types are inferred from 908 records (844 samples, 64 OMNIC experiment files): integers where the values are small whole numbers that would read as denormal floats (ranges, bitmaps), float32 elsewhere.

| Field | Evidence and values |
|---|---|
| `Version`, `Status` | OMNIC lists Version, Status, ParamSetFileName. `Version` (a property) is the info header's `aux`: 1 in all 919 records (844 samples, 75 OMNIC files). `Status` (`QUALITY_STATUS`) is the first payload u16, the outcome of the checks: 0 passed, 1 warning (the 5 samples from a newer OMNIC), 2 failed (two RepOD 0D2C0O samples, both `IFG_AMPLITUDE_LOW` aborts) |
| `ParamSetFileName`, `ExperimentTitle`, `ExperimentDesc` | |
| `AccessoryName` (100 bytes) | the 100-byte reading is the only split that fills the gap up to `HiResolution` exactly |
| `WarnBitmap`, `AbortBitmap`, `WarnBitmap2`, `AbortBitmap2` (u32), `Bench` (u16) | the checks that warned and that failed (`QUALITY_TESTS`, `QUALITY_TESTS_2`; see [below](#spectral-quality-checks)). Always a subset of `TestBitmap`, and `Status` follows from them (`test_check_bitmaps_are_subsets_of_the_tests`) |
| `HiResolution`, `LoResolution` | the allowed range of the resolution check, see below |
| `SpecResolution` | equals `SpectrumMeta.resolution` |
| `LowCutOff` / `HighCutOff` | |
| `LowBenchCutOff` / `HighBenchCutOff` | |
| `BkgResolution`, `BkgLowCutOff`, `BkgHighCutOff` | measured by the background checks: the cut-offs are non-zero exactly when `BKG_SPECTRAL_RANGE` ran (836 of 985 records; `test_background_checks_store_what_they_measured`), 1.0 / 0 / 0 otherwise. Values such as 32.0 / 3999 / 7401 in the local `BG_file` and `BG_after_73` samples |
| `BkgCO2Level`, `BkgCO2Actual`, `BkgH2OLevel`, `BkgH2OActual` | Level/Actual pairs: the check's threshold and measured value. `BkgCO2Actual` ≠ 1.0 exactly when `BKG_CO2` ran (4 records); in the OMNIC experiment files the Actual fields hold measured values (75–117) |
| `Contamination`, `LPMMContamination` | always 0. OMNIC's Icing check has no stored field |
| `PeakValue` | non-zero with the collect checks enabled |
| `TargetIfgMin` / `TargetIfgMax` | |
| `FringesFreq` … `SpecBaseSlope` | 1.0 in the public samples; `SpecCO2Level` / `SpecCO2Actual` 27 / ~100 in the local samples with checks enabled |
| `TestBitmap`, `TestBitmap2` | the checks that ran (`QUALITY_TESTS`, `QUALITY_TESTS_2`); see [below](#spectral-quality-checks) |
| `ContamLevel` … `TotalAbsorbLevel` | always 1.0 |
| `LongParamSetFileName` | |

## Spectral-quality checks

OMNIC runs the experiment's checks through two classes:
- **SQ** (0x78): the settings, stored as `SPECTRAL_QUALITY_PARAMETERS`.
- **SQR** (0x79): the results, stored as this record.

Each check method of SQ first adds its bit to `TestBitmap`, then adds it to `WarnBitmap` or `AbortBitmap` if the check fails, and raises `Status` (warning 1, failed 2, and failed stays). Bit 31 of a check number selects the `…2` bitmaps.

Bit *n* of `TestBitmap` is OMNIC's check message *n* + 2, and bit *n* of `TestBitmap2` is message *n* + 33. Every bit below is listed with the SQ setting that enables it.

| Bit | `QUALITY_TESTS` | Enabled by (SQ setting) | Message |
|---|---|---|---|
| 0x01 | `RESOLUTION` | ParameterCheck, Resolution | There is a resolution error |
| 0x02 | `SPECTRAL_RANGE` | ParameterCheck, SpectralRange | The spectral range does not match |
| 0x04 | `APODIZATION` | ParameterCheck, Apodization | The apodization is not correct |
| 0x08 | `BKG_RESOLUTION` | BackgroundCheck | The background resolution does not match |
| 0x10 | `BKG_SPECTRAL_RANGE` | BackgroundCheck | The background spectral range is not good |
| 0x20 | `BKG_ACCESSORY` | BackgroundCheck | The background accessory does not match |
| 0x40 | `IFG_AMPLITUDE_LOW` | InterferogramCheck, PeakAmplitude (below `InterferogramMin`) | The interferogram amplitude (normalized for gain of 1) is below the specified range |
| 0x80 | `IFG_SATURATED` | set during collection | The interferogram peak is saturated |
| 0x100 | `IFG_TOO_SMALL` | IfgSigmaCheck, InterferogramSigma | The interferogram is too small |
| 0x10000 | `NO_PEAKS` | SpecCheck, NoPeaks | The spectrum does not contain any peaks |
| 0x20000 / 0x40000 | `TOTALLY_ABSORBING_PEAKS` / `PARTIALLY_ABSORBING_PEAKS` | TotalAbsorbPeaks | … totally / partially absorbing peaks |
| 0x80000 | `FRINGES` | Fringes | The spectrum contains fringes |
| 0x100000 / 0x200000 | `CO2` / `H2O` | CheckSpecCO2 / CheckSpecH2O | The carbon dioxide / water vapor level is outside the specified range |
| 0x400000 | `DERIVATIVE_PEAKS` | Derivative | The spectrum has derivative peaks |
| 0x800000 / 0x1000000 | `BASELINE_SLOPE` / `BASELINE_OFFSET` | Baseline | The slope / offset of the spectrum's baseline is greater than the specified range |
| 0x2000000 / 0x4000000 | `BKG_CO2` / `BKG_H2O` | BackgroundCheck, CheckBkgCO2 / CheckBkgH2O | the same, for the background |
| 0x8000000 | `BKG_ROLL_OFF` | Contamination, against `RefBackground` (3300–3400 vs 2500–2600 cm⁻¹) | The background spectrum has bad roll-off |
| 0x20000000 / 0x40000000 | `BKG_POLYSTYRENE_PEAKS` / `BKG_UNEXPECTED_PEAKS` | Contamination (peaks below 80 %T in the ratio against the reference) | The background spectrum has polystyrene / unexpected peaks |

| Bit | `QUALITY_TESTS_2` | Enabled by | Message |
|---|---|---|---|
| 0x01 / 0x02 | `SAMPLE_HEATING` / `FLUORESCENCE` | RamanCheck, SampleHeating / Fluorescence | The spectrum shows signs of sample heating / fluorescence |
| 0x04 | `IFG_AMPLITUDE_HIGH` | PeakAmplitude (above `InterferogramMax`) | The interferogram amplitude is above the specified range |
| 0x08 | `BELOW_REFERENCE_LEVEL` | warning only: signal below the bench setting `ReferenceLevel` | (no text) |
| 0x10 | `REFERENCE_PEAKS` | warning only: peaks in the ratio against the reference | (no text) |

- **Bits no check sets:** TestBitmap bits 9–15 (messages 11–17, collection set-up errors such as "There is not enough memory for the data collection") and bit 28 (message 30, "The purge shutters may be blocking the beam") are named from their messages, but no check method sets them.
- **Samples:**
    - 24 = `BKG_RESOLUTION | BKG_SPECTRAL_RANGE` with `TestBitmap2` 4 is the default; 0 / 0 means the checks are off.
    - 0x01FF007F (newer OMNIC) runs `RESOLUTION` … `IFG_AMPLITUDE_LOW` and `NO_PEAKS` … `BASELINE_OFFSET`; its `WarnBitmap` is `NO_PEAKS`.
    - 263 = `RESOLUTION | SPECTRAL_RANGE | APODIZATION | IFG_TOO_SMALL` in the local "Allchecks enabled" sample.
    - 589952 (Raman) = `IFG_SATURATED | NO_PEAKS | FRINGES`.

**`LoResolution` is not the scan count.** It is 32.0 for 1, 10, 16, 30, 50, 100, 128 and 256 scans, and 8.0 for 1 or 64 scans (OMNIC experiment files) and for Raman; the local `PL_…_x100` (100 scans), `extA_badscans` (4) and `34BGScans` (34 background scans) all have 32.0. A constant "default scans" (OMNIC's default is 32) would not explain the 8.0 values or the ordering: in all ~970 records `HiResolution` ≤ `SpecResolution` ≤ `LoResolution` (`test_resolution_lies_within_the_checked_range`), and OMNIC's SQ settings place HiResolution and LoResolution inside the resolution parameter check (`ParameterCheck, Resolution, HiResolution, LoResolution, …`). So they are the allowed range of that check, not bench limits: `HiResolution` is 0.125 or 1.0 on the same iS50.

## System status (`SystemStatusInfo`, 0x9E)

Both strings are prefixed with their length: `rtflength` + `rtfstring`, then `textlength` + `string`, decoded with the file's encoding. Its size is computed from the two lengths; a 94-byte remainder follows in all samples, all zero (`TRAILING = "zero"`). The RTF is kept raw: `string` already holds OMNIC's plain-text version, so `striprtf` is not needed. OMNIC's class for 0x9E is SPV (system performance verification), which suggests what this really is; not renamed.

## Peak tables and other results (`PeakTableInfo`, 0xAB)

0xAB is OMNIC's `ResultObj`: a named analysis result attached to the spectrum. It has six fields, 2 + 512 + 4 + 4 + 2 + 2 = 526 bytes, which is `info_length`:

| Id | OMNIC type, size | Stored at | spa_parse | Meaning |
|---|---|---|---|---|
| 0 | short, 2 | header `aux` | `ExperimentInfo.result_format` | `RESULT_FORMATS`: 1 `TEXT`, 2 `RTF`, 3 `WMF`, 4 `EMF` |
| 1 | string, 512 | +0x000 | `name` | e.g. "PEAKTABLE", NUL-padded |
| 2 | text pointer, 4 | +0x200 | `text_pointer` | OMNIC's in-memory pointer to the text, saved as-is |
| 3 | handle, 4 | +0x204 | `metafile_handle` | the metafile's GDI handle, saved as-is |
| 4, 5 | 2 each | +0x208, +0x20A | `width`, `height` | of the bitmap drawn into a metafile |

- **The result block** follows the payload: a uint32 counting itself and the contents, then padding to 4. It holds the text with its NUL (length = strlen + 5) or the metafile bits, and the format field says which (3 or 4). The stored pointer and handle fields (2 and 3) are meaningless; the block is what counts. `ExperimentInfo.tail_block` returns the contents; `tail_text` decodes a text result and returns `None` for a metafile. Section length = 8 + (info_length − 2) + round_up_4(block).
- **The saved pointer:** in the samples `text_pointer` is never 0, always 8-aligned, and lies between 0x00690D38 and 0x0BC88208, where a 32-bit Windows process keeps its heap. Of its 326 distinct values, 286 always go with a single text length, as when the allocator hands the same block to a string of the same size. The metafile fields are 0 in all samples (`test_results_are_text_with_saved_pointers`).
- **Names** OMNIC writes: `PEAKTABLE` (Find Peaks), `SEARCHTABLE` (library search), `EXPERTSEARCHTEXT` (search expert), `QUANTRESULT` (quantification), `QCHECKTABLE` and `QCCOMPARETABLE` (QC check and compare), and the images `SEARCHEXPERTBITMAP` and `COMPAREBITMAP` (a bitmap drawn into a WMF) and `MICROVIEWENHMETAFILE` (a microscope image). OMNIC looks a result up by format and name, so the plain and RTF copies of one table are two objects with the same name. Its spectrum comparison lists these six text names as the result kinds ("PeakTableResultMismatch", …).
- **In the samples** there are only text results: `PEAKTABLE` (378 sections) and, in one file, a `SEARCHTABLE` with settings and tab-separated columns (Index, Match, Compound name, Library), each as a plain/RTF pair. Both copies are in the writer's language and locale (e.g. French decimal commas).
- **Parsed structurally** by `ExperimentInfo.peak_table` / `parse_peak_table(text)` → `PeakTable(header, settings, peaks)`, for a `PEAKTABLE` in `TEXT` format only: lines without a tab are `header` (timestamp, title), single-tab lines are `settings` (label, value) kept as verbatim text, and double-tab lines are `peaks` (position, intensity) as floats, with `.` or `,` decimals. No keyword or date parsing, since the wording is localised (English and French in the samples). The RTF copy holds the same numbers, as checked in all 11 files; the other results stay text.
- Intensities match the spectrum at the listed position to within 0.11, and positions are local minima of the %T data (312/314; OMNIC appears to interpolate the position between data points).
- `PeakTableInfo` keeps its name, as the samples hold peak tables, although the struct is OMNIC's general result object.

## Laser frequency (0xA6)

A single `Float32`. Present in few files. OMNIC class INSTSPEC. Newer OMNIC no longer attaches it to collected spectra.

## Detector DC (0x9D)

OMNIC class OFFS, "DetectorDC": `DCOffsetSample`, `DCCountSample`, `DCOffsetBackground`, `DCCountBackground`, `Parameter0`–`5`, `Float1`–`3`, `UnApplied` (14 × 4 = 56 bytes). RepOD K7WUSF (Nicolet 6700) stores only the first 8 fields (32 bytes). Both forms are parsed by the experimental structs (chosen by length), not by `INFO_PAYLOADS`.
- −`DCOffsetSample` / `DCCountSample` is the mean DC level of a scan, and `DCOffsetBackground` identifies the background used; `UnApplied` records whether the detector linearization ran. Details and the evidence: [transform, linearization](../processing/transform.md).
