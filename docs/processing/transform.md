# Interferogram to spectrum (`spa_parse.experimental.transform`)

OMNIC's transform, checked by reproducing stored spectra from the stored interferograms. OMNIC's collect pipeline runs: decode scan → scale (and optionally linearize) → validate → co-add / correlate → baseline → apodize → rotate → FFT → phase calculation → phase correction → ratio → save. The scaling stages are described below.

**Scaling stages.** These run per batch of scans, before co-adding:
1. **Dispatch.** Plain scaling is replaced by scaling plus linearization when a collect-parameter flag is set, presumably `TurnOffDetectorLinearize` inverted, or the bench's detector-linearization flag.
   - The registry value `HKLM\SOFTWARE\Nicolet Instrument\Omnic\IgnoreLinearize` (0/1/2) and a bench flag (which forces mode 2) also affect it.
2. **Volts.** `x = sum · 10 / (n · 2²³)`: a ±10 V, 24-bit ADC, averaged over the n scans of the batch (n = 1 when a "single scan" parameter is set).
   - An optional second float array is added with its own factor, `param · 10 / (n · 2²³)`.
   - The value at the peak index is written to the scan header (the source of `InterferogramMeta` peak values).
3. **End repair** (N > 6). The first 6 and last 6 points are replaced by a straight ramp. The ramp joins x[N−7] to x[6], wrapping across the array boundary, in 13 steps. It removes the ADC/filter transients at both ends.
   - In the samples, only the Nicolet 6700 sets MXFV2V, IPYGOD and UBHXDG carry this exact ramp (118 of 118 interferograms).
   - K7WUSF and 0D2C0O (also 6700, same sizes) and every iS5/iS10/iS50 file do not.
   - Their ends are ordinary data, not a bent ramp, so whether the repair runs depends on the software or firmware version, not on the detector.
4. **Linearization** (linearizing stage only). It is a detector-saturation inversion, applied only when the bench's linearity object is enabled (two flags set) and a non-zero DC level is available.
   - **DC level.** From the `DETECTOR_DC` object (0x9D): dc = −`DCOffsetSample` / `DCCountSample`.
     - In the 18 DTGS files of K7WUSF (32-byte records; count = 200 = scans), −`DCOffsetSample` / `DCCountSample` is within about 10 % of the stored interferogram's mean (correlation 0.90). One file with a glitch at its tail is the exception.
     - The interferogram's mean comes from the centreburst: the mean over the points more than 32 from the ZPD is ≈ 0.
     - So dc is presumably the mean DC level of a scan, and the record stores the correction, hence the sign.
     - `DCOffsetBackground` is identical in every file measured against the same background. It splits the set into 5 backgrounds, confirmed by the two files that store the same background interferogram (same md5). One background was reused for 24 h across the 25, 50 and 100 °C series.
     - DTGS needs no linearization, but the record is written anyway.
   - **`UnApplied`.** Field 13 of that object is set to 1 before the attempt and to 0 after a successful linearization. So `UnApplied = 0` in a stored record means it was applied, or never attempted.
   - **Constants.** Five detector-linearity constants, read once per OMNIC session: `LinCorDecayConst` (c), `LinCorDecayMult` (M), `LinCorLinExp` (e), `LinCorDcMult` (stored as a log, used as m = exp(·)) and `LinCorDcCor` (d0). The mapping follows from where each enters the formula.
     - **From the bench, only on an iN10.** Only the iN10 and iN10 MX benches report the constants (the five `linCor*` bench parameters, plus `arraySerNum`, which must be present). On every other bench, the iS50 included, they don't come from the bench.
     - **Otherwise from a file.** OMNIC then reads `_DetectorID.det` (52 bytes) in the folder named by `HKLM\SOFTWARE\Nicolet Instrument\Omnic` `Directory` (default `C:\Program files\OMNIC\`). There is one file for all detectors, and a shorter file is rejected. Layout: +0 = 1, +4 name (16 chars), +0x14 time written, +0x18 enable flag (must be 1 for the correction to run), +0x1c…+0x2c the five constants, +0x30 = 0.
     - **Neither.** Without a valid bench record or file, the stage does not linearize.
     - **Who writes the file.** OMNIC's detector-linearity optimization macro command fits the constants and writes `<name>.det`, or `_DetectorID.det` when no name is given. It writes into the `DataDirectory` folder (default `C:\My Documents\Omnic\`), not into `Directory`, so a fitted file is only used if both point to the same folder or the file is copied. This hasn't been checked on a real PC. A second macro command sends a file's contents to the bench, which takes effect only on an iN10.
     - The constants are not stored in SPA files.
   - **Forward model** that is inverted: `x/g = M·(1 − exp(−c·(y/g)^e)) − m·(dc − d0)`, with g the scale factor in the collect parameters (+0x152).
   - **Steps:**
     1. A = M − m·(dc − d0).
     2. x ← mean − x, where the mean is taken over all points more than 32 from the ZPD (collect parameter +0x15A). This removes DC and inverts the sign.
     3. Per point: y = g·((ln M − ln(A − x/g)) / c)^(1/e). Arguments ≤ 0 are clamped (to exp(−1e20)), so saturated points give 0 or ∞.
     4. Subtract the mean again, over the same outer points.
   - Prints `Time to linearize: %ld usec`.

**Method** (rapid scan; `transform_interferogram()`, `single_beam()` resamples it onto the stored axis):
1. **No mean removal.** OMNIC removes a constant from each raw scan before co-adding: the sum over the points more than 32 from the nominal peak, divided by n − 63 (`dc_correct()` subtracts their mean instead; one constant per channel for interleaved data). The transform then takes the interferogram as it is, and so does `transform_interferogram()` (`transform_extensions` offers `remove_mean=True` to subtract it first). Removing the mean cost 3.4e-6 on `spectre.SPA` (64 points before ZPD) and was the 1.8 % error of DCPEM channel A, whose DC level drifts by 8–11 V over the scan.
2. **Apodize** at x = (i − Z)/(N − Z), with Z the ZPD index and N the points: L = N − Z. OMNIC refuses to transform when Z > N/2, and so does `transform_interferogram()`. Windows by value: 0 Happ-Genzel (OMNIC also uses it for unknown values, where `apodization()` raises an error), 1 triangular, 2 boxcar, 3–5 Norton-Beer, 6 cosine cos(π/2·x), 7 4-term Blackman-Harris, 8 3-term Blackman-Harris (newer OMNIC; Harris's coefficients here, see Apodization below).
3. **Mertz ramp:** w × i/Z for i < 2Z, × 2 beyond. It applies whenever Z ≠ N/2.
4. **Rotate and fill:** points N … F−1 are a straight line from x[N−1] back to x[0], `fill[j] = last − j·(last − first)/((F−N)+1)`, not zeros; then rotate left by Z. **spa_parse** subtracts the straight line from x[0] to x[N−1] and pads with zeros instead: on 59 sample files that is within 6e-5 of OMNIC's fill (median 6e-8), where plain zero padding differs by up to 0.14.
5. **FFT size** F = pow2ceil(N − Z) << (zero fill + 1). Across 1450 files `FFT_points` / pow2ceil(N − Z) is 2, 4 or 8; most are zero fill 2. `recompute_spectrum` uses the stored `FFT_points`; `fft_size()` gives it from the zero fill.
6. **Phase:** NPD points from Z − NPD/2 (NPD clipped to 2Z), under the *main* apodization with L = NPD/2 (not triangular), rotated and filled the same way into an NPT-point FFT. Defaults NPD 200 and NPT 1024 (clipped to F), which a bench or the settings may override; `phase_points`, `phase_fft_points`. The angle is atan2(im, re), or atan(im/re) for de Haseth (π/2 at re = 0). It is unwrapped and interpolated linearly onto the spectrum bins: phase bin j sits at spectrum bin j·F/NPT, the last one is held. OMNIC can also use a stored phase of NPT/2 values: `stored_phase`, on the phase-FFT bins.
7. **Correction**, by `SpectrumMeta.phase`: Mertz re·cos φ + im·sin φ; power spectrum √(re² + im²); de Haseth as Mertz with φ mod π; older OMNIC versions first negate re and im when more than half of the real parts are negative, spa_parse does not. Then × 2 except the DC bin (a one-sided spectrum); the Nyquist bin is 0. OMNIC's real-FFT unpack builds the twiddle factors by a recurrence from float32 cos and sin, so their magnitude drifts linearly with the bin (a gain of about 1e-8 per bin); spa_parse uses an exact FFT. In one collect mode OMNIC negates the whole spectrum when 5·max < −min; not implemented. **Newer OMNIC drops the de Haseth sign flip:** re and im are never negated, and a new ratio sign marker (section 0x80 offset 8) is set to 0 instead; this holds for reprocessing too, not only collection. The angle, the unwrap and the interpolation are unchanged.
8. **Axis.** The FFT bins lie at k / (F·Δx), with Δx = sample_spacing / (2·`InterferogramMeta.laser_frequency`).
    - The stored axis (`SpectrumMeta` +16/+20) lies *exactly* on bins computed with the header laser frequency (all files checked; the first and last points are integer bins). It is stored in single precision, up to 1e-3 cm⁻¹ off the bins, so `single_beam()` takes the nearest bin when the axis is within 0.01 bin of the grid; interpolating across that offset cost up to 7e-7 (DTGS).
    - On HeNe benches (`laser_frequency` 15798) the two coincide.
    - On the **iS5**, the interferogram is sampled by its own ≈ 853 nm reference (`InterferogramMeta.laser_frequency` ≈ 11718–11762). OMNIC transforms on that grid and resamples onto the 15798-based axis. This explains the iS5 difference in `InterferogramMeta.laser_frequency` ([data blocks](../format/spectrum-and-interferograms.md#interferogram-metadata-interferogrammeta-keys-0x64--0x65-24-bytes)): correlation 0.07 without the resampling, 0.999999 with it. OMNIC resamples with 4-point Catmull-Rom, `resample()`: ((3t³−5t²+2)y0 + (t³−t²)y2 − (3t³−4t²−t)y1 − (t³−2t²+t)y−1)/2, after which the axis and laser are scaled by reference/laser. It is better than linear interpolation in 590 of the 595 non-HeNe files, median 6.5e-7 against 1.4e-5.
9. **Gain.** The single beam is S / `BenchOptics.gain`. The stored interferogram is in volts after the amplifier.
   - Every gain-8 single-beam file gives 0.1249–0.1251; every gain-1 file gives 1.000. This holds for DTGS, MCT and InGaAs.
   - `SpectrumMeta.background_gain` always equals the gain in the samples, so it cancels in ratios.
10. %T = 100·S_sample / S_background; absorbance = −log10 of the ratio.

**Where spa_parse departs from OMNIC**, by design: an exact FFT instead of OMNIC's drifting one; a linear detrend and zero fill instead of OMNIC's straight-line fill; no de Haseth sign flip; Harris's 3-term Blackman-Harris coefficients; an error for unknown apodization codes; double precision throughout.

**Agreement** with the spectra OMNIC stored (`tests/test_transform.py`, skipped when the local files are absent; rms difference, relative to the rms of the stored spectrum unless in AU):

| File | Class | Difference |
|---|---|---|
| `PEM/ATR.SPA` | double-sided HG, iS50 InGaAs single beam | 2.7e-6 |
| `Beampath/DTGS.SPA` | double-sided HG, DTGS single beam | 6.1e-6 |
| `spectre.SPA` | iS50 MCT-A single beam, gain 8, 64 points before ZPD | 1.7e-5 |
| `background_EPS_SPC_Fe_10h` | 6700 DTGS single beam, gain 8 | 3.5e-6 |
| `BlackWB1_01` | NB strong, iS5 absorbance | 7.5e-7 AU |
| `SF_2%_post-sonication_01` | NB strong, iS5 absorbance | 5.8e-8 AU |
| `sample_a_0e0` | NB strong, iS50 MCT %T | 1.1e-6 |
| `PEM/FORMAT/SingleSided.SPA` | single-sided, 128 points before ZPD | 2.7e-6 |
| `0min-1-97C.SPA`, `11301_2-16` | single-sided %T, 2048 before ZPD | 9.4e-7, 7.8e-7 |
| `15-08-55 … Input B` / `Input A` | DCPEM step-scan, apodization 7 | 2.9e-4 / 4.8e-4 |

With OMNIC's own FFT and fill the single-beam rows reach 6e-8 to 1e-7, near the float32 floor: most of the remaining difference is OMNIC's FFT drift.

- **Whole sample set** (1425 files that can be recomputed; rms relative to the peak): median 3.7e-6; 905 files below 1e-5, 1191 below 1e-4. With OMNIC's own FFT and fill: median 4.8e-7, 1238 and 1245; the difference is OMNIC's FFT drift, which grows with the FFT size (up to about 6e-4 at 65536 points). The rest are mostly spectra processed after collection.
OMNIC's FFT unpack against an exact FFT, files reproduced to better than 1e-5 (better / worse, median error):

| Header, FFT points | Better | Worse | Median, OMNIC unpack | Median, exact FFT |
|---|---|---|---|---|
| 970, 1024 | 32 | 0 | 5.3e-8 | 9.0e-8 |
| 970, 2048 | 36 | 12 | 9.7e-8 | 9.9e-8 |
| 970, 8192 | 310 | 3 | 7.2e-8 | 7.5e-7 |
| 970, 16384 | 128 | 0 | 7.8e-8 | 3.1e-6 |
| 970, 32768 | 9 | 0 | 1.7e-6 | 1.0e-5 |
| 970, 65536 and 131072 | 120 | 291 | 5.5e-7 | 5.5e-7 (other limits) |
| 521, 16384 (Nicolet 6700) | 0 | 4 | 3.1e-6 | 1.2e-6 |
| 521, 65536 and 524288 | 251 | 34 | unchanged | |

So OMNIC transformed the header-version-970 files with the drifting unpack, and the 521 files, presumably from an older OMNIC, with an exact FFT. spa_parse uses an exact FFT for both.

- **Apodizations in the samples:** only 0, 5 and 7 occur, so 1, 3, 4 and 6 are not checked against stored spectra.

**Options beyond OMNIC** are kept apart, in `spa_parse.experimental.transform_extensions`: see [transform extensions](transform-extensions.md). This module and this page cover only OMNIC's own transform.

**Not covered:**
- **Detector linearization** (`ScaleLinearizeIFG`, decoded above) is not applied, and the data give no sign that it is needed. The stored interferogram is the one OMNIC transformed:
  - **MCT single beams.** These reproduce once the gain is applied. The former "MCTA: about half the signal" was a near-empty measurement (0.6 mV peak, noise only); the gain-8 MCT files match to 1e-2.
  - **Polynomial fit.** Fitting `T(c1·x + c2·x² + c3·x³)` to `spectre.SPA` gives c2/c1 = −0.013 and improves the rms only from 1.01 % to 0.94 %, so there is no detectable static nonlinearity left over.
  - **Signal level.** In `zenodo/21396092` (iS50, MCT-A), the error does not grow with the signal: `sample_e` (−6.6 V) reproduces at 0.0013 %T and `sample_a` (−2.0 V) at 0.008 %T. A correction missing from the stored interferogram would grow with level.
  - **Mean signature.** No stored interferogram has the exactly zero mean (points more than 32 from ZPD) that the linearization's last step leaves.
  - **DC record.** None of the MCT files has a `DETECTOR_DC` record. Without one the DC level is 0 and the stage skips the correction.
  - **Constants file.** On benches other than the iN10, OMNIC linearizes only if `_DetectorID.det` exists in the OMNIC directory (see step 4). That file is likely missing on most systems, which fits there being no sign of linearization.
  - **Open.** The 65536-point `hac*` files of that set reproduce only to 0.1–1.2 %T; the worst use the 512-scan background.
- **Spectra processed after collection:** atmospheric suppression (`Longan`, `hac*`), ATR correction (`PS_PAA_*`), and so on. See `ProcessingFlags` and the history.
- **Step-scan:** single-channel AMSSTextA spectra match to about 1 % of the peak (noise-like difference; see [step-scan](../format/step-scan.md)).
- **Two-channel DCPEM** (one file per channel; see [step-scan](../format/step-scan.md#multi-channel-dcpem)): each channel is transformed alone, with its own phase. Phase from the other channel gives about 100 % error.
    - With the OMNIC recipe and no mean removal, channel A reproduces at 6e-5 to 7e-5 and channel B at 1.6e-4 to 3e-4 (rms relative, all 12 files); channel A's earlier error was the mean removal. Both channels are in `REPRODUCED`.
    - With an earlier version of the transform, **channel B** reproduced at 0.3 % rms (the pair from 15:08) and 2 % (the later files), **channel A** at 6.5 % and 2.9 %. A has a large, drifting DC level (means of 3.0 and 1.6 V, drifting by 8–11 V over the scan). The stored A spectrum lies below the magnitude spectrum by a cosine factor equal to a 4–16° phase difference that varies across the band. So OMNIC phase-corrects A with a phase slightly different from the one computed from A. Removing a polynomial baseline instead of the mean (2.9 → 1.8 % for the second file only), the end repair, ZPD shifts and other phase-segment sizes don't explain it. The mean removal, not a different phase, turned out to be the cause.
- **Raman:** the samples are dispersive (DXR Raman microscope, CCD), with no interferogram (`scan_points` and `FFT_points` 0), so there is nothing to transform. Their x spacing (0.9642 cm⁻¹) is half the resolution in the history (1.9285), and the detector and beamsplitter codes (1, 1) don't describe a DXR. FT-Raman (bench feature `RAMAN`, sample spacing 1) has no sample.

**Apodization:** OMNIC computes 6 as a cosine and 7 as the 4-term Blackman-Harris, and its menu names them Cosine and Blackman-Harris. Newer OMNIC keeps them and adds 8, "Blackman-Harris (3 term only)": 0.4243801 + 0.4973406 cos πx + 0.0782793 cos 2πx, not Harris's −67 dB set (0.42323, 0.49755, 0.07922); spa_parse uses Harris's set. `APODIZATION_TYPES` follows this list ([enums](../format/enums.md)). Value 7 occurs only in the 12 local DCPEM files (header version 970, March 2025), and the 4-term window fits them 2–18× better than the 3-term one.

**Older against newer OMNIC versions** (from OMNIC's code; not yet confirmed on a file):
- **Changed:** the de Haseth flip is removed (above). Apodization 8 is the 3-term Blackman-Harris; in older OMNIC, 8 fell through to Happ-Genzel. Resampling hit exactly at t = 0 returns y[idx] in newer OMNIC, where older OMNIC returned the previous point's stale value (0 if none). The laser correction from the [LaserEvaluation] settings adds |Δ| where older OMNIC added the signed Δ; that changes the stored laser frequency, not how a file is read. Newer OMNIC rounds to float at every step (Norton-Beer, cosine window, phase correction, co-add weights, LastX), about 1e-7 relative.
- **spa_parse follows** newer OMNIC for the t = 0 resampling and the de Haseth correction without a flip; it computes 8 with Harris's coefficients and works in double precision.
- **Unchanged:** the other windows, the Mertz ramp, the phase calculation (NPD 200, NPT 1024), rotate, the FFT size and kernels with the twiddle drift, the scaling, the DC correction, the peak search, the %T/absorbance clip, the 0x3F7 negation, the LastX formula and the 1/64 axis snap.
- **Collection only** (spa_parse reads the results from the file): the geometry and ResolutionPts rules (a new laser table 11400–12200, sample-spacing aware), the zero-fill level and the displayed-resolution rounding.

**Also established:** the peak index is the integer argmax |y − mean| of the first scan, equal to the stored ZPD in every file checked. The default phase points (200/1024) fit every class, so no per-bench override is evident. Single-scan collection skips the DC removal and co-adding and trims leading and trailing exact zeros (not implemented). OMNIC's collect transform has no demodulation; the DCPEM channel files may come from its separate offline FFT path or from a stored phase (not verified).
