# Step-scan

What the step-scan files show about the format. The struct itself is described under [experiment information](experiment-info.md#step-scan-stepscaninfo-0x64).

**Data:** 520 step-scan files: 23 local (AMSST, AMSSTextA, DCPEM; 2025) and 497 from Zenodo 10839570 and 13358746 ([test data](../samples/README.md)).
- **Set-up of the Zenodo files.** All are step-scan photoluminescence spectra on a Nicolet iS50: MCT-A detector, external source, gain 8 (4 files gain 1), single beam, Happ-Genzel with Mertz phase correction, 1 scan.
- **Mode.** All Zenodo files use `AMSSTextA` (aux 0x21: `stepcollect | externalOBCA`), i.e. an external lock-in amplifier.
- **Dates.** 2019–2023, which shows several version-dependent differences.
- **Structure.** No new section types, info types or sizes: `StepscanInfo` is 88 bytes in all of them, and no struct changes were needed.
- **Fields that are constant here.** The PEM, MCI and TRS fields (`PMModFreq`, `SynchFreq`, `MCIGain*`, `TRS*`, `PEChannels` = 1, `ACDCFactor` = 1.0, `MiscFlags` = 0). They belong to other modes.

**Findings** (from correlations; file names were used only as hints, see the label check in `tests/test_file_names.py`):

1. **Noise placeholder.** In step-scan files, `SpectrumMeta.noise` is often not measured but exactly **0.6 / resolution** (0.01875 at 32 cm⁻¹, 0.0375 at 16, 0.009375 at 64).
   - This happens in 376 of 520 step-scan files and in none of 977 rapid-scan files.
   - It goes with a centreburst ≤ 0 (`burst_peak_height`) in 515 of the 520.
   - So OMNIC's noise measurement seems to fail on a negative centreburst and fall back to this value. Within one temperature series the sign, and with it the noise field, flips from file to file.
   - So `noise` is only a measured value when it is not 0.6 / resolution.
2. **ZPD shift and truncation.** OMNIC places the ZPD at the measured centreburst, not at the requested position.
   - In 24 files `points_before_zpd` is 246–257 (or 510) where 256 (512) was requested, and `interpolated_peak` follows it.
   - Exactly these 24 files, and no others, have `resolution_points` = ⌊2·laser_frequency / (sample_spacing · resolution)⌋: 987 at 32 cm⁻¹, 1974 at 16, 493 at 64. The physical resolution then equals the nominal one.
   - The interferogram keeps its full length, so 14–81 points at the end are stored but not used.
   - This explains the non-power-of-two counts noted under `SpectrumMeta.resolution`. It also explains the one 2020 file whose history says "Resolution: 32.012": that OMNIC printed the physical value, truncated to three decimals.
3. **Scan points.** `scan_points` = number of interferogram points + 32 (467 files), + 64 (16) or + 288 (13): extra steps that are collected but not stored.
4. **Settling** (semantics from the user, confirmed by the measurement times): the effective settling time per step is `SettlingTime` · `SettlingFactor` within ± `SettlingFactorRange` steps of the expected ZPD, and `SettlingTime` elsewhere. Both times are ms per step. The OMNIC UI defaults the range to 32; other values are set through DDE.
   - `SettlingFactorRange` is 32 (the UI default) in the 2019/2020 files (StF 2 or 5), and 128, 192 or 256 (set through DDE) with StF 10 from 2022 on.
   - **dT and StT.** In 2022 and later files `IntegrationTime` ≈ `SettlingFactor` · `SettlingTime`: `SettlingTime` = round-half-up(dT / StF) in 413 of 438 files (dT 204 → 20, 305 → 31). This is a choice of the collection set-up (probably the DDE script), not an OMNIC rule; the 2019/2020 files set them independently.
   - **Lock-in settings.** The hand-written `LIT` (lock-in time constant) equals `SettlingTime` in 364 of 501 named files. The lock-in settings themselves (`LIT`, `LIS`, `LIF`, `LIO`) are not stored in the file.
5. **Measurement time:** see [measurement time](measurement-time.md).
6. **`StepscanInfo.Resolution`** depends on the software version and is not spectral:
   - 0 in every 2019/2020 file;
   - 128 / `SampleSpacing` in 2022 and later (128, or 64 with sample spacing 2), except one 2025 DCPEM file with 0.
7. **`PMPhase` / `SMMExtPhase`** are 345 / 136 in all 55 files from 2019 and 0 / 0 later, although the mode uses neither. These fields keep the last PEM/SMM setting regardless of mode.
8. **End repair** (ScaleIFG): absent in all step-scan files.
9. **Transform.** `recompute_spectrum` (with the gain) reproduces the step-scan single beams in scale (median factor 0.9999) and band shape. The difference is about 0.9 % of the peak (median; 3 % at the 90th percentile). It is noise-like and spread evenly over the whole range, not concentrated at the bands.
    - A 128-point phase segment does slightly better (0.7 %); a magnitude spectrum does worse.
    - Step-scan phase handling therefore differs in a way that is not yet found.

## Multi-channel (DCPEM)

The 14 local DCPEM files (`STEPMODE_TYPES.DCPEM`, aux 0x404, `PEChannels` = 2; 2025) are the only multi-channel data. What the two channels carry physically is not known; only the layout below is.
- **One file per channel.** Each file holds one sample interferogram and one single-beam spectrum. The two files of one collection have the same `datetime` and are labelled "Input A" and "Input B".
- **The other channel in the background slot.** The "Input B" files also have a background interferogram, which is an exact copy of the A file's sample interferogram (`test_dcpem_background_slot_holds_the_other_channel`, both pairs). Its history says "Background collected on" the sample time, and `background_gain` is 0. The A files have no background. So this slot does not hold a background for a ratio; the spectrum is B's own single beam.
- **Transform.** Each channel is transformed alone, with its own phase. B reproduces at 0.3–2 %; A, which carries a large drifting DC level, at 2.9–6.5 %. See [transform](../processing/transform.md).
- `PMModFreq` (33 or 0; 200 in the unpaired `PEM/…Input A`) and `PMPhase` (69 or 0) vary; `measurement_time` is 0 in all of them.
- `Input Ba`–`Bd` are byte-identical copies of `Input B` in their spectra and interferograms.
