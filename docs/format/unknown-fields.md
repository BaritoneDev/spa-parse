# Unknown fields and open hypotheses

Fields whose meaning is still unknown, and named fields whose interpretation is a hypothesis. Fields that have since been named and understood are documented on their own pages instead. Found by tabulating each field against all known fields over the samples.

## Data blocks

- **`BenchOptics.sgh`, `sgl`, `sgp1`, `sgp2`** (OMNIC names, +0x1C…+0x28): reserved, always 0.
- **0x80 block, first 8 bytes:** OMNIC keeps them with the spectrum; always 0 in the samples. *Hypothesis:* the first u32 is a code for how a calculated spectrum was made, and the second a bench-related flag.
- **0x80 block, offset 8** (int32; newer OMNIC's ratio sign marker, see [overview](overview.md)): 0 in older OMNIC files; newer OMNIC's code writes only 0; −1 in one DCPEM "Input B" sample, origin unknown. Offset 4 is still unexplained.
- **`InterferogramMeta.unknown`:** always 0 for the background, nearly always for the sample (one file differs).
- **`BenchOptics.accessory_id`** (OMNIC `AccessoryID`, the bench's `Accessories` parameter): identifies the accessory unit. Without a smart accessory it holds the bench driver's feature bitmap (`BENCH_FEATURES`), whose bits 0x01, 0x02, 0x04 and 0x80000 are tested nowhere; 10000 is unexplained. See [sections](sections.md).
- **Processing flags:** bits 0–45 are explained from OMNIC; only the Raman-only bits 49 and 51 (byte 8 = 0x0A) are not. See [processing flags](processing-flags.md#unnamed-bits).

## Experiment information

- **`StepscanInfo.Resolution`:** not the spectral resolution: 0 in 2019/2020 files, 128 / `SampleSpacing` from 2022 on. See [step-scan](step-scan.md).
- **`ExperimentAccessoryInfo.BkgLowCutOff` / `BkgHighCutOff`:** set by the background spectral-range check ([experiment information](experiment-info.md#spectral-quality-checks)). Usually the data range rounded down to whole wavenumbers (550/6000 for 550.1–6000.0, 600/4000 for 600.2–4000.1); one file has 399/3999 against 450.1–3999.9, which is unexplained.
- **`ExperimentInfo.aux` for LASERFREQ:** 0 or 1, meaning unknown.
- **DetectorDC `Parameter0`–`5`, `Float1`–`3`:** always 0.
