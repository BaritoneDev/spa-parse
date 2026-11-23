# Post-processing: Kramers-Kronig, H2O/CO2 correction, atmospheric suppression

Three OMNIC processing steps, reimplemented in `spa_parse.experimental` as opt-in functions: `kramers_kronig`, `gas_correction` and `atmospheric_suppression`. Each follows OMNIC's method, with OMNIC's bugs fixed where noted; none is a transform option.

## Newer OMNIC versions

Between older and newer OMNIC versions the processing formulas and constants are unchanged apart from last-bit float rounding: ATR (older OMNIC already had the full advanced ATR; newer OMNIC's AdvancedATR method only adds a status flag), absorbance/%T (log10, clipped at 6, or 8 for a non-integer gain), Kubelka-Munk (1 − r)²/(2r) clipped at 5000, the polynomial autobaseline (points deviating more than 0.5·max blanked, up to 20 passes), derivatives, the classic Savitzky-Golay tables, autosmooth, the subtraction factor Σ(s − s̄)(r − r̄)/Σ(r − r̄)², the legacy Kramers-Kronig and signal-to-noise. New: converting a Raman-intensity spectrum (unit 0x1F) is an identity in newer OMNIC; older OMNIC failed.

**The Norris derivative gap** is the one change that alters values. Newer OMNIC moved the gap conversion (make the gap odd, then (gap − segment)/2) into the Savitzky-Golay/Norris coefficient method, for first derivatives. The Derivative command no longer converts, so its output equals older OMNIC's; the series path still converts first, so a series Norris first derivative is converted twice: with segment 5 and gap 5, an 11-tap kernel at ±1/30 instead of 15 taps at ±1/50. TQ's new setting QuantSetup/LegacyNorris1D changes this again. spa_parse has no Norris derivative. From OMNIC's code; not yet confirmed on a file.

## Kramers-Kronig (`experimental.kramers_kronig`)

OMNIC has two paths: the default direct integration, reimplemented here, and a legacy FFT path (macro switch `-u`), left out. The legacy path Hilbert-transforms log₁₀ A without the ½ ln 10 factor, so its phase is 1/ln 10 of the true one with the opposite sign: its output is only a band shape, normalised to 0 … 1 and up to 0.41 off the true absorption shape on a synthetic Lorentz band. OMNIC sets bit 24 `kramers_kronig` on it and refuses a spectrum that already has it.

**`kramers_kronig(percent_r, wavenumbers, outputs=("n", "k", "a"))`**, OMNIC's default path:
- Input in %R. NaN, zero and negative %R raise `KramersKronigError` with OMNIC's codes 2, 3, 4.
- The axis is rebuilt ascending from its ends: ν_i = first + (last − first)·i/(n − 1), spacing h.
- φ = ½ ln(%R/100). For j = 1 … n − 2, with trapezoid half weights at i = 0, j ± 1 and n − 1:
  - S = Σ_{i≠j} (φ_i − φ_j) ν_j / (ν_i² − ν_j²);
  - L = ½[(φ_{j−1} − φ_j)/(ν_{j−1} + ν_j) + (φ_{j+1} − φ_j)/(ν_{j+1} + ν_j)];
  - θ_j = [−2hS + hL + (φ_{j−1} − φ_{j+1}) + (φ_{n−1} − φ_j) ln((ν_{n−1} − ν_j)/(ν_{n−1} + ν_j)) − (φ_0 − φ_j) ln((ν_j − ν_0)/(ν_0 + ν_j))] / π; θ_0 = θ_1, θ_{n−1} = θ_{n−2}.
  - The log terms extrapolate φ as a constant beyond each end. No padding, no FFT.
- With r = √(%R/100) and D = (r² + 1) − 2r cos θ: n = (1 − r²)/D, k = 2r sin θ / D, A = 4πνk/23030 (absorbance of a 1 µm layer). `outputs` can also ask for `"theta"`.
- **No processing bit is set.**
- Double precision throughout. OMNIC computes the axis, φ, S and L in float32 (dividing %R by 100 in double) and divides by the literal 3.1415926535898; the difference stays at the float32 level.

**Checks.** No Kramers-Kronig output is among the samples; `PEM/KramersKronig.SPA` is a plain single-beam collect (history "Collect Sample"). Synthetic (`tests/test_post_processing.py`): a Lorentz oscillator, 400–4000 cm⁻¹, gives max |Δn| 0.040 and |Δk| 0.023 within ±300 cm⁻¹ of the band; either axis order gives the same result.

## H2O and CO2 correction (`experimental.gas_correction`)

OMNIC's collect-time correction or Process > Other corrections, with a user reference spectrum (OMNIC defaults to H2O.ref / CO2.ref and ships none). History "H2O correction on" / "CO2 correction on", processing bits 45 / 44.

**Interface.** Spectra are `Spectrum` objects, as OMNIC holds them: float32 values on an ascending axis first + i·h. Build them with `Spectrum.from_arrays(values, wavenumbers, unit, laser=, gain=)` or `Spectrum.from_spa(spa)` (stored spectrum, `dataunit`, `SpectrumMeta.laser_frequency`, `BenchOptics.gain`). `h2o_correction`, `co2_correction` return `(Spectrum, k)`; `h2o_co2_correction` returns `(Spectrum, (k_h2o, k_co2))`; `(None, None)` when OMNIC makes no result. `sequential_correction(sample, h2o_reference, co2_reference)` (separate references) returns a Spectrum in absorbance.

**Algorithm:**
1. **Reference.** OMNIC re-transforms a reference that still has its interferogram with the sample's resolution, zero fill, apodization and phase, to absorbance over 380–4020 cm⁻¹; pass `retransform=` for that (not applied by default). Otherwise: absorbance, and if the spacing differs, resampled onto the sample's spacing (linear interpolation here; OMNIC's resampling is not reproduced).
2. **Mask.** Outside the gas bands the reference becomes straight lines between 9-point means (of the points that are not NaN; OMNIC divides by 9 regardless). spa_parse then removes the reference's baseline: the flattened parts become 0 and the line across each band is subtracted, so only the gas is scaled and subtracted. OMNIC keeps the baseline, so an offset in the reference is subtracted along with the gas, k times. H2O keeps 1250–2090 and 3300–4000 cm⁻¹ (needs 1260 … 3990 covered); CO2 keeps 600–800 and 2200–2450 (needs 610 … 2440).
3. **Fit.** In absorbance over 3400–4000 (H2O) or 2250–2400 cm⁻¹ (CO2): the reference axis snapped to laser/128/2^k, resampled to the sample's laser if it differs (Catmull-Rom on the laser ratio; where a point falls exactly on the grid OMNIC takes the previous point's value, spa_parse the point's own), then k = Σ dS dR / Σ dR², centred differences, float32 sums, NaN skipped. No offset, no iteration. A fit range that misses the sample returns its absorbance copy unchanged.
4. **Subtract** k·R paired by index over the overlap; the result is cut to the overlap and returned in the sample's unit. The units convert as in OMNIC (absorbance capped at 6, or 8 for a non-integer gain), except that OMNIC turns absorbance below −12 into 100 %T.
5. **Both:** one reference masked twice, H2O then CO2 on that result, so in OMNIC a flat reference offset is subtracted twice: with an offset of 0.01 A and k = 0.7 the whole result is 0.014 A low (MEASURED, synthetic). With the baseline removed (step 2) nothing of it is subtracted.

**Checks.** No sample has a real "H2O/CO2 correction on". Synthetic: with a true scale 0.7, k = 0.6996 (H2O) and 0.7000 (CO2). With an offset of 0.05 A in the reference the result's baseline is off by less than 1e-4 A (OMNIC's way: −0.070 A).

## Atmospheric suppression (`experimental.atmospheric_suppression`)

**What it is.** A principal component regression (TQ Analyst PCR, not PLS) with a stored method, applied at collection to the sample or the ratio, or afterwards.

**Method file.** OMNIC picks a method named `{prefix}{res}{Z}{apod}{phase}.qnt` after the spectrum's settings, e.g. GL_4P0Z2NSMZ (4 cm⁻¹, zero fill 2, Norton-Beer strong, Mertz; prefix GL_ by default, AV_ or NX_ in other modes). A missing method is built by OMNIC from its atmospheric interferogram library; that calibration is **not reproduced**. The method files are Thermo's: spa_parse ships none. `load_method(path)` reads one from the user's OMNIC installation; the tests take them from `OMNIC_ATMOS_METHODS`.

**`atmospheric_suppression(values, wavenumbers, unit, method, return_info=False)`** (%T, T or absorbance):
1. absorbance;
2. first difference over the method's range;
3. the region vector, each region high to low;
4. weights (T + 1)²;
5. weighted PCR on the method's loadings (blockwise modified Gram-Schmidt), residual;
6. per region, the correction is kept only if Σ√w|res| ≤ Σ√w|x|;
7. back to absorbance: cumulative sum from each region's first value, tilted to end on its last; then the input unit.

**Check.** `zenodo/17528768/Longan.SPA` (collected with suppression; 4 cm⁻¹, Norton-Beer strong, Mertz): `recompute_spectrum()` of its interferograms, suppressed with GL_4P0Z2NSMZ, reproduces the stored spectrum to ≤ 5.6e-5 of the absorbance range in every region (up to 0.12 before correction). The regions used match OMNIC's: 408–587 cm⁻¹ fails the region test.

**Not covered.** Single-beam and emittance input; the cut and interpolation when the sample grid is not the method's; building a method, so settings without a shipped method (e.g. the 1 cm⁻¹ `hac*` files) are untested. For those, [the HITRAN model](atmospheric-model.md) builds a method from public line data (not OMNIC).
