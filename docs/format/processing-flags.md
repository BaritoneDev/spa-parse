# Processing flags (`ProcessingFlags`, key 0x69, 6 or 12 bytes)

**Layout (from OMNIC).** OMNIC writes this block as the number of masks (u16, 2), followed by two u32 bit masks. Bits 0–31 are in bytes 2–5 and bits 32–63 in bytes 6–9: bit *n* is `BitField(2 + n // 8, n % 8)` for *n* < 32, and `BitField(6 + (n − 32) // 8, (n − 32) % 8)` from 32 up. OMNIC writes 10 bytes; our samples have 12, and the last two are always 0. OMNIC's JCAMP-DX export prints a `##DATA PROCESSING` label for every bit from 0 to 41, and those labels name the bits below. Bits 42–45 have no label, so they are named after what sets them. Thermo calls the block "History Bits" and labels most of bits 0–25 the same way, with small differences: bit 7 is "Subtraction", and bit 9 is "%Reflectance→Kubelka Munk".

**Native struct.** `ProcessingFlags` keeps the block's bytes as `raw` (12, or 6 for a block with one mask; a new value must have the same length). A block with one mask has bits 0–31 only; the bits from 32 read `None`. It exposes each OMNIC bit as a `BitField` under a snake_case form of its label; `NAMED` lists them in bit order, and `repr()` shows only the bits that are set. The coarse nibbles and bytes are also available as `bitfield_2_u`, `bitfield_4`, …; `bitfield_2_u` is the *high* nibble of byte 2.

## Bits

"Files" counts the 1508 samples (the modified Input B excluded). The data agree with every label for the bits that occur.

| Bit | Byte, mask | Name | OMNIC label | Files | Notes |
|---|---|---|---|---|---|
| 0 | 2, 0x01 | `fft` | FFT | 545 | all 520 step-scan files, and exactly the rapid-scan files collected at ≥ 3.8 cm/s (24 `hac*` at 3.80, `spectre.SPA` at 8.86). Clear in all 963 at ≤ 1.9 cm/s. *Hypothesis:* OMNIC did the transform, not the bench. Was `advanced_acquisition` |
| 1 | 2, 0x02 | `phase_corrected_or_apodized` | Phase Correction and/or Apodization | 0 | |
| 2 | 2, 0x04 | `has_background` | Ratio against background | 946 | |
| 3 | 2, 0x08 | `absorbance_or_log` | %Transmittance→Absorbance | 812 | also set for log(1/R) |
| 4 | 2, 0x10 | `absorbance_to_transmittance` | Absorbance→%Transmittance | 0 | |
| 5 | 2, 0x20 | `deresolved` | Deresolve | 0 | |
| 6 | 2, 0x40 | `retrieved_from_library` | Retrieved from a Library | 0 | |
| 7 | 2, 0x80 | `subtracted_or_added` | Subtraction or Addition | 16 | every file with a baseline correction of any kind (linear, automatic, Raman fluorescence), which subtracts the baseline. Was `baseline_corrected` |
| 8 | 3, 0x01 | `smoothed` | Smooth | 4 | |
| 9 | 3, 0x02 | `kubelka_munk` | %Transmittance→Kubelka Munk | 1 | |
| 10 | 3, 0x04 | `photoacoustic` | %Transmittance→Photoacoustic | 1 | |
| 11 | 3, 0x08 | `atr_corrected` | ATR Correction | 30 | |
| 12 | 3, 0x10 | `multiplied_by_scalar` | Multiplied by a scalar | 549 | wherever `fft` is set, and in the 4 Raman files |
| 13 | 3, 0x20 | `straight_line_generated` | Straight Line generate | 1 | `zenodo/8268790/F23278.SPA` |
| 14 | 3, 0x40 | `derivative` | Derivative | 0 | |
| 15 | 3, 0x80 | `integral` | Integral | 0 | |
| 16 | 4, 0x01 | `raised_to_power` | Square or any other power | 0 | |
| 17 | 4, 0x02 | `baseline_corrected` | Baseline Correction | 10 | OMNIC's (linear) Baseline Correct; not the automatic correction; one single beam with a linear correction in its history (`Input Ba`) has neither bit 7 nor bit 17. Was `linear_baseline_corrected`: **the name `baseline_corrected` used to mean bit 7** |
| 18 | 4, 0x04 | `wavenumber_to_wavelength` | Wavenumber→Wavelength | 0 | |
| 19 | 4, 0x08 | `wavelength_to_wavenumber` | Wavelength→Wavenumber | 4 | the dispersive Raman files |
| 20 | 4, 0x10 | `converted_from_dx` | Converted from DX | 0 | |
| 21 | 4, 0x20 | `converted_from_sx` | Converted from SX | 0 | |
| 22 | 4, 0x40 | `retrieved_from_nicolet_library` | Retrieved from a Nicolet Library | 0 | |
| 23 | 4, 0x80 | `blanked_region` | Blanked Region | 0 | |
| 24 | 5, 0x01 | `kramers_kronig` | Kramers-Kronig (Dispersion Correction) | 0 | set only by OMNIC's legacy FFT Kramers-Kronig (macro switch `-u`), which also refuses a spectrum that has it (the default direct path sets no bit; see [post-processing](../processing/post-processing.md)). No Kramers-Kronig output is among the samples: `PEM/KramersKronig.SPA` is a plain single-beam collect (history "Collect Sample") |
| 25 | 5, 0x02 | `converted_from_jcamp` | Converted from JCAMP | 0 | |
| 26 | 5, 0x04 | `converted_from_pcir` | Converted from PCIR | 0 | |
| 27 | 5, 0x08 | `converted_from_nicir` | Converted from NicIR | 0 | |
| 28 | 5, 0x10 | `truncated` | Truncated | 1502 | all spectra (cut from the transform to the saved range), including Raman; clear for the 5 interferograms and the phase array. Was `spectral_data` |
| 29 | 5, 0x20 | `expanded` | Expansion | 0 | |
| 30 | 5, 0x40 | `filled_with_constant` | Filled with a constant | 0 | |
| 31 | 5, 0x80 | `constant_added_or_subtracted` | Subtract or Add a constant | 0 | |
| 32 | 6, 0x01 | `multiplied_by_function` | Multiplied by a function | 0 | |
| 33 | 6, 0x02 | `interpolated` | Interpolated | 0 | |
| 34 | 6, 0x04 | `fourier_self_deconvolved` | Fourier Self-Deconvolution | 0 | |
| 35 | 6, 0x08 | `convolved` | Convolved | 0 | |
| 36 | 6, 0x10 | `raman_x_axis_corrected` | Raman X-axis corrected | 0 | set by OMNIC's conversion of an absolute-wavenumber spectrum to Raman shift; the DXR files are shifted on the instrument |
| 37 | 6, 0x20 | `raman_x_shift_corrected` | Raman X-axis shift corrected | 0 | set when OMNIC subtracts a correction from the first/last x and the laser line together |
| 38 | 6, 0x40 | `concatenated` | Concatenation | 0 | |
| 39 | 6, 0x80 | `element_multiplied_or_divided` | ElementMultiply or ElementDivide | 946 | set by the background ratio, together with bit 2. Was `ratioed_to_background` |
| 40 | 7, 0x01 | `reference_divided` | Reference Divide | 0 | |
| 41 | 7, 0x02 | `laser_and_x_axis_adjusted` | Laser and X-Axis Adjustment | 0 | |
| 42 | 7, 0x04 | `raman_shift_to_wavenumber` | none | 0 | set when OMNIC converts a Raman shift back to absolute wavenumbers (first and last x = laser − shift, unit 1) |
| 43 | 7, 0x08 | `region_replaced` | none | 0 | set when a comma-separated "points, first x, last x, values…" string is written over a region of the spectrum through OMNIC's `Poke` command. Our name |
| 44 | 7, 0x10 | `co2_corrected` | none | 0 | the correction of 2250–2400 cm⁻¹, with the history text "CO2 correction on" |
| 45 | 7, 0x20 | `h2o_corrected` | none | 0 | the correction of 3400–4000 cm⁻¹, with the history text "H2O correction on". Bits 44 and 45 are clear in all 43 samples whose history says "Atmospheric suppression applied", so they don't record that step |

## Observations

Checked by `test_processing_flag_invariants`:
- Bytes 0, 1, 7 and 9–11 are constant (2, 0, 0, 0).
- `has_background` and `element_multiplied_or_divided` are equal.
- `fft` implies `multiplied_by_scalar`, and `baseline_corrected` implies `subtracted_or_added`.
- `kubelka_munk` and `photoacoustic` follow `SpectrumMeta.dataunit`. `truncated` is clear for interferograms.
- No bit above 41 is set, except bits 49 and 51 in Raman files.

## Unnamed bits

- **Bits 49 and 51** (byte 8 = 0x0A) occur in all 4 DXR Raman files and nowhere else. OMNIC's highest constant bit number is 45, and no call passes a variable, so a newer OMNIC added them. The Raman files share every setting (white-light, fluorescence and cosmic-ray correction, "smart background"), so they can't be told apart.
