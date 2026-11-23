# Atmospheric correction from HITRAN (`experimental.atmospheric_model`)

An opt-in alternative to OMNIC's atmospheric suppression that needs no Thermo data. **Not OMNIC:** OMNIC's own path, `atmospheric_suppression()` with a method file from the user's OMNIC installation, stays as it is ([post-processing](post-processing.md#atmospheric-suppression-experimentalatmospheric_suppression)).

## Data and installation

- The extra `pip install "spa-parse[hitran]"` adds hitran-api (HAPI, MIT); scipy is already a dependency.
- `lines(cache_dir)` downloads HITRAN H2O (isotopologues 1–4) and CO2 (7–10), 380–5720 cm⁻¹, once and anonymously into `cache_dir/hitran` (about 75 MB, under a minute). Lines with S > 1e-25 cm/molecule are kept: about 15k H2O, 23k CO2.
- spa_parse ships no line data and no models: HITRAN states no licence or redistribution terms. Everything is built in the user's cache directory.
- **Cite** the HITRAN edition used and HAPI; the text is in `SOURCE` and in each method's `source`:
  - HITRAN2024: I.E. Gordon et al., J. Quant. Spectrosc. Radiat. Transfer 353, 109807 (2026);
  - HAPI: R.V. Kochanov et al., J. Quant. Spectrosc. Radiat. Transfer 177, 15–30 (2016).

## The simulation

**Settings** (`settings_from(spa)`): `points` (sample interferogram length), `zpd` (`points_ZPD_int`), `ssp`, `apod` and `phase` from the spectrum metadata, `zero_fill` (the k with `fft_size(points, zpd, k)` = `FFT_points`), `spacing` (float32 step of the recomputed spectrum).

**`Simulator(settings)`:**
- Laser' = spacing · ssp · size / 2, so the transform's bins fall on the spectrum's grid. The instrument's own wavenumber scale is left to the model.
- Fine grid of M = 2^k points at most 0.008 cm⁻¹ apart; a smooth source (1300 K Planck shape, KBr-like edges).
- Cross-sections (`cross_section`): Voigt lines (`scipy.special.wofz`), air-broadened at T and p, intensities scaled with HAPI's TIPS partition sums, ±20 cm⁻¹ wings.
- A single beam: irfft of source · exp(−τ), cut to the target's record (points, ZPD), `dc_correct`, then `transform_interferogram()` with the target's apodization, phase correction and zero fill. Absorbance = −log10(sample / background).
- `simulator(settings, cache_dir)` keeps the cross-sections in `cache_dir/sigma_<hash>.npz` (about 25 s and 100 MB per settings) and the last one in memory.

## `build_method(settings, cache_dir, factors=48, ...)`: a PCR method

A method dict for `atmospheric_suppression()`, simulated for the spectrum's settings, as OMNIC builds its methods from real air interferograms:
- **Standards** (`standards_plan`): water changes 1e17 … 1e19 and CO2 changes 1e16 … 1e18 molecules/cm² of both signs, on backgrounds up to 1.5e19 / 3e18, at 288, 296 and 306 K, plus random mixed pairs; each at 0.85 and 1.0 atm and at instrument scales −1.5e-4, −7.5e-5, 0, +7.5e-5 (a line at ν₀ appears at ν₀ / (1 + e)).
- Each standard in OMNIC's region layout (`region_vector`: first difference, each region high to low); OMNIC's eight GL regions 408–5602 cm⁻¹.
- Loadings: the first 48 right singular vectors of the uncentred standards; `cumulative_variance` from the singular values; region test and weighting on, as OMNIC's GL methods.
- Kept in `cache_dir/method_<hash>.npz`; the first build takes 1–3 min.

## `physical_correction(values, wavenumbers, unit, settings, cache_dir, per_region=True, return_info=False)`

A fit of HITRAN water and CO2 to each spectrum instead of factors:
- A_gas(ν) = −log10(SB(sample columns) / SB(background columns)), through the record and transform as above.
- Parameters: background H2O and CO2 columns, their changes, T (cross-sections linear between 288, 296 and 306 K) and the instrument scale e.
- Fit: soft-L1 least squares (`scipy.optimize.least_squares`) on the sharp part of the absorbance, A minus its 25-point moving average, so broad sample bands hardly pull it. The Jacobian is exact: all interferograms in one batched FFT; the transform is linear for the symmetric simulated interferograms.
- `per_region=True` (default): 587–760, 1184–2098, 2230–2400 and 3410–4310 cm⁻¹ each fitted alone; A_gas, tilted to 0 at the region's ends, is subtracted there. The 3410–4310 fit also corrects 2933–3410 (weak water, often the sample's C–H bands). `False`: one fit, A_gas subtracted everywhere.
- %T, T or absorbance in and out, either axis order. `return_info` lists per fit: region, applied span, background and change columns (molecules/cm²), temperature, scale, loss, iterations, status.
- 11–27 s per spectrum at 4 cm⁻¹. Pass `sim=simulator(settings, cache_dir)` to reuse the cross-sections.

## Scores

Longan.SPA and repod K7WUSF pDAP_2h_{100C_10min, 100C_1h, 25C_2min}, from their interferograms; the 12 region cases where OMNIC corrected:

| method | median gas left | worst | sharp rms, ours / OMNIC |
|---|---|---|---|
| OMNIC (its own method) | 0.029 | 0.548 | 1 |
| `build_method` + `atmospheric_suppression` | 0.031 | 0.183 | 1.047 |
| `physical_correction` | **0.007** | 0.365 | **0.943** |

- "Gas left": the regression of sharp(A) on simulated gas patterns, relative to the uncorrected spectrum. "Sharp": the rms of A minus its 25-point moving average. No ground truth.
- pDAP_100C_1h, where OMNIC made no correction: CO2 2.34 → 0.09–0.11 mA.

## Limits

- The fit's parameters are shape parameters, not measured columns; the water background can reach its bound.
- CO2 and water need different wavenumber scales (Longan: +0.8e-4 against −0.6e-4); the cause is open (perhaps a band-dependent line-position effect). Hence the per-region fit.
- Tested on four files, all 4 cm⁻¹, Norton-Beer strong or Happ-Genzel, Mertz. Forman and the phased fill would give the simulator a nonzero phase path: untested. The Jacobian relies on the transform being linear for a symmetric interferogram.
- The cache keys hash the settings and options, not the line data: delete the cache after a new HITRAN download.

## Tests (`tests/test_atmospheric_model.py`)

- Synthetic Lorentz cross-sections, no HITRAN: the Jacobian against central differences; a per-region fit of gas on broad bands (CO2 change within 5 %, the gas removed to within 5 % of its peak); the region layout; a clear ImportError without the extra.
- `build_method` on Longan's settings (regions 11111111, CO2 sharp < 0.1 mA) only with hitran-api and `HITRAN_CACHE` holding `hitran/H2O.data` and `CO2.data`: tests never download.
