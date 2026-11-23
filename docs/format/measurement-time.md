# Measurement time (`SpectrumMeta.measurement_time`)

`measurement_time_cs` (+68, OMNIC `Duration`) is the duration in centiseconds; `measurement_time` gives seconds. OMNIC measures it rather than computing it from the settings (see [overview](overview.md#header)):
- **Rapid scan:** the elapsed wall-clock time of the collection, scaled to the requested number of scans.
- **Step-scan:** the collection driver's time, whole seconds in all samples.

So the models below fit a measured time, overheads included. How it relates to the settings depends on the collection mode.

## Step-scan

```
t ≈ [N · (StT + dT) + W · StT · (StF − 1)] / 1000 + 20.5 s
```

| Symbol | Field | Meaning |
|---|---|---|
| N | `SpectrumMeta.scan_points` | steps collected (stored interferogram points + 32, sometimes + 64 or + 288) |
| StT | `StepscanInfo.SettlingTime` | settling time per step, ms |
| dT | `StepscanInfo.IntegrationTime` | integration time per step, ms |
| StF | `StepscanInfo.SettlingFactor` | multiplier on the settling time near the ZPD |
| R | `StepscanInfo.SettlingFactorRange` | half-width, in steps, of the window around the ZPD |
| W | derived | steps inside the window: 2R + 1, clipped at the start and end of the scan |

- **Fit:** over 501 files (2019–2023) `measurement_time` = 0.9993 · Σ(settling + `IntegrationTime`) + 20.5 s, rms 8.3 s of a median 192 s.
    - Without the factor the slope was 1.064 (rms 22 s).
    - With a window of `SettlingFactorRange` steps in total it was 1.033 (rms 13 s).
    - So the range is a half-width, both times are ms per step, and `scan_points` counts the steps.
- **Uncertain:** the 20.5 s overhead is a fitted constant (mirror moves, transform, saving?). "± R" (2R + 1 steps) and "2R" can't be told apart, nor where the window is centred: the window never reaches the scan ends in these files.
- **Survey scan off only.** All 501 fitted files have `SurveyScan` = 0. The only survey-scan file with a time (`Sat Mar 29 10-38-43`) fits at 0.98: too little to measure an effect. (`SSTInternalSurveyScan.SPA` has `SurveyScan` = 0 despite its name, and the same time as `SSTInternal.SPA`.)
- **DCPEM** files store `measurement_time` = 0.
- **Sample spacing 2:** the two `SampleSpacing2` files take 1.34× the model.
- Example: N = 1312, StT = 5 ms, dT = 50 ms, StF = 10, R = 128 gives 72.2 + 11.6 + 20.5 ≈ 104 s.

## Rapid scan

The mirror sweeps the points at 2·v·σ per second, sampling at both zero crossings of each laser fringe:

```
t ≈ scans · ( N · ss / (2 · optical_velocity · laser_frequency) + per-scan overhead )
```

with N = `scan_points`, ss = `sample_spacing`, v = `BenchOptics.optical_velocity` (cm/s) and σ = `SpectrumMeta.laser_frequency`.

| Bench | Per-scan overhead | rms |
|---|---|---|
| 6700 (140 files) | 346 ms | 0.2 s |
| iS50 (72 files) | 378 ms | 0.8 s |
| iS5 (642 files) | 775 ms (with the header laser frequency) | 1.1 s |

- The iS10 and iS50_C have outliers of up to 12–16 s, so this is approximate there.
- A free fit gives a sweep factor of 0.49–0.56 instead of ½ on most benches; the iS5 is the exception at 1.16 (its `optical_velocity` may be on another scale; unconfirmed).
- Backward-scan turnaround and bidirectional collection are not modelled.
