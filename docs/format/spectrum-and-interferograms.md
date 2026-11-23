# Data blocks: spectrum, interferograms and their metadata

## Data header (`SpectrumMeta`, key 0x02, 140 bytes)

All scalars are little-endian. Every offset agrees with the SpectroChemPy reference ([cross-checks](../references/spectrochempy.md)), which leaves several of them unassigned.

| Offset | Field | Notes |
|---|---|---|
| +0 | `data_type` | |
| +4 | `spectrum_points` | equals the SPECTRUM array length in all files |
| +8 / +12 | `xunit` / `dataunit` | **one byte each** (`Enum8`); the 3 bytes after each are zero |
| +16 | `wavenumber_max` | x of array element 0; OMNIC "Last X" ("First X" for interferograms) |
| +20 | `wavenumber_min` | x of the last element; OMNIC "First X" ("Last X" for interferograms) |
| +24 | `noise` | measured; see the step-scan exception below |
| +28 | `scan_points` | step-scan: steps collected (stored points + 32, sometimes 64 or 288) |
| +32 / +40 | `points_before_zpd` / `interpolated_peak` | the peak position, u32 and f32 |
| +36 | `number_of_scans` | |
| +44 | `FFT_points` | |
| +48 | `resolution_points` | OMNIC `ResolutionPts`: the nominal points after the centreburst, see below |
| +52 / +56 | background scans / gain | |
| +60 / +64 | `apodization`, `apodization_data` | |
| +68 | `measurement_time_cs` | duration × 100; `measurement_time` gives seconds; see [measurement time](measurement-time.md) |
| +72 | `burst_peak_height` | measured |
| +76 | `phase` (phase correction) | |
| +80 | `laser_frequency` | the reference frequency (HeNe-equivalent) |
| +84 | `sample_spacing` | |
| +88 / +92 | `max_aperture` / `aperture` | OMNIC `MaxAperture` / `APERTURE` |
| +96 | `raman_frequency` | The laser line in cm⁻¹ (12736.16 = 785.17 nm in the DXR files; 0 elsewhere). OMNIC's conversion to Raman shift sets shift = laser − wavenumber and falls back to the registry `Raman\RamanLaserFrequency`, default 9393.642 (1064.6 nm, FT-Raman) |
| +100–108 | stage x / y / z | |
| +112 | `flags` | `SPECTRUM_FLAGS`, "Application dependent flags" in OMNIC. OMNIC adds 0x8000 on every write (all samples). 0x100 is `REVERSE` (formerly `COLLECT_STATE`), a reverse scan: the OMNIC Series add-on sets it per scan in bidirectional collection, when the centreburst lies in the second half of the scan (two bench types use a direction bit in the data instead). Such an interferogram is stored already reversed, so it reads like a forward one, and may be sign-inverted: Series' normal coadd path inverts reverse scans by default (the collection setting `BidirFlipInvert` = 2 turns it off), its rapid-scan path only reverses the point order and never inverts. The file doesn't record the inversion. Newer OMNIC's split also names the halves Forward/Reverse by it. Plain OMNIC collection only clears it. Not yet seen in a file: clear in all samples |
| +116 / +120 | old y units / old type | "Y axis unit before transform" and "Data type before transform" in OMNIC; always 0 in the samples and not read by OMNIC (nor is +0) |
| +124 / +128 | bad scans / background bad scans | |
| +132 / +136 | collect error maps | one bit per failed scan check (`ERROR_FLAGS`); see [enums](enums.md) |

**Computed properties:**
- `opd_step` = `sample_spacing / (2 * laser_frequency)` in cm.
- `resolution_physical` = `1 / (resolution_points · opd_step)`.
- `resolution` is OMNIC's nominal value: the same formula with 2¹⁴ in place of the reference frequency, giving 4.000 where the physical value is 3.857. `resolution_points` is rounded up to a power of two first (one step-scan sample has 493 points; OMNIC's history says 64.000, the unrounded formula gives 66.47). One 2020 file's history states the physical value (32.012 for 987 points, printed truncated); 22 later files state the nominal one.
- `level_of_zeropadding` follows `FFT_points = 2 · resolution_points · 2**level`. The old `>> 1` formula gave 4 instead of 3 at factor 8.
- `laser_wavelength_um`, `measurement_time` (s).

**`resolution_points` (+48)** is a power of two in 942 of 944 rapid-scan files: the nominal points after the centreburst. It equals N_stored − P only for standalone interferograms and part of the files (e.g. `BlackWB1_01`: 12200 stored points, peak at 6100, +48 = 8192). In step-scan files with a shifted ZPD it is ⌊2·laser_frequency / (sample_spacing · resolution)⌋, e.g. 987; see [step-scan](step-scan.md).

**`noise` and `burst_peak_height`** are the only metadata that differ between repeated measurements whose differing settings are not stored (bidirectional, background order, …; see [local samples](../samples/README.md#local-samples-spa_fileszip)). Exception: step-scan files with a centreburst ≤ 0 store exactly 0.6 / resolution instead of a measured noise ([step-scan](step-scan.md)).

## Interferogram metadata (`InterferogramMeta`, keys 0x64 / 0x65, 24 bytes)

`ifg_points`, number of scans, `points_ZPD_int` / `points_ZPD_float` and the interferogram's reference `laser_frequency`.
- `points_ZPD_int` equals the index of the largest |value| in about 96 % of interferograms.
- **Reference frequency.** `InterferogramMeta.laser_frequency` equals the data header's `laser_frequency` (+80, e.g. 15798.26) on all benches except the **Nicolet iS5**. There it is about 11718–11765 while the header shows 15798.0: the iS5's own ≈ 853 nm reference laser, with the header holding the HeNe-equivalent value that the wavenumber scale uses. The transform confirms this: OMNIC transforms on the interferogram's own grid and resamples onto the header-based axis ([transform](../processing/transform.md)).
- The background `unknown` is always 0; the sample `unknown` nearly always (one file differs).

## Float arrays (keys 0x03, 0x66, 0x67)

`length // 4` little-endian float32 values. `SPECTRUM` (0x03) can also hold a standalone interferogram (as in `interfero.SPA`); `data_type`/`xunit` tell which.

- **X axis of a spectrum:** element 0 is at +16 (`wavenumber_max`, OMNIC "Last X") and the last element at +20 (`wavenumber_min`). Build the axis linearly from +16 to +20, not from min/max: descending wavenumbers, or data-point indices for a standalone interferogram. The stored axis lies exactly on FFT bins computed with the header laser frequency.
- **X axis of an interferogram:** the OPD in cm, `(i − points_ZPD_int) × opd_step` (the header value, as in the SpectroChemPy reference).
- **Counts:** the array length equals `spectrum_points` / `ifg_points` in all files except the hand-modified one; checked by `DataArray.check_count`.

**Python API** (`Spectrum`, `Interferogram`, both `DataArray`s):
- `values`: an `array('f')` copy, byte-swapped on big-endian machines.
- `view`: a zero-copy memoryview (`raw_view.cast("f")`) on little-endian machines. It keeps the mmap alive, so release it before closing the file.
- `x` (an `array('d')` axis), `x_unit` and `to_numpy()` (numpy is optional and imported lazily).
- The axis needs the file's metadata sections, so payloads carry a reference to their `SPAFile` through `Section.spa`.
- Interferograms (and a standalone interferogram in 0x03) have `points` (the sample index relative to the peak) and `retardation` (OPD, cm), with `to_points()` / `to_retardation()`.

**Axis conversions** (`spa_parse.units`): spectra have `axis(unit)` and `convert(unit, jacobian=False)` for cm⁻¹, eV, meV, THz, nm and µm. h, c and e come from `scipy.constants`, with the exact SI values as fallback.
- `jacobian=True` rescales y as a spectral density by |dx_old/dx_new| (∝ ν̃² to and from wavelength, a constant between wavenumber, energy and frequency), which preserves the integral. Use it for emission/PL, not for absorbance or %T.
- Checked against Mooney & Kambhampati, J. Phys. Chem. Lett. 2013, 4, 3316: eq. 3, f(E) = f(λ)·hc/E², and the Figure 1 example (a constant signal over 400–800 nm keeps area 400 on the eV axis, ≈ 1.55 without the Jacobian).
- A Raman shift converts to energies and frequencies as a shift. For a wavelength, or with `absolute=True` (`axis(unit, absolute=True)`, `convert(…, absolute=True)`), it is first made absolute as `raman_frequency` − shift (`units.raman_to_absolute`), as OMNIC computes it; a file without a laser line raises `ValueError` there. The Jacobian then follows the absolute wavenumber. The DXR samples give 788.60–823.94 nm.
