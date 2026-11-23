# Enum values

## Values found in the samples

**Unknown types in the samples** (870 files; `test_enum_values_are_known` keeps checking every enum field and flag bit):
- **Section keys and info subtypes:** none unknown. `DETECTOR_DC` (0x9D) occurs only in RepOD K7WUSF.
- **New `ACCESSORY_TYPE` IDs**, named after the `Accessory` string stored next to the ID:

  | ID | Accessory | Files |
  |---|---|---|
  | 35 | Smart Orbit | 8 |
  | 40 | iD1 Transmission | 296 |
  | 42 | iD5 ATR | 259 |
  | 45 | iD7 ATR (string "ID7", experiment file `iD7_ATR_Diamond KBr iS5.exp`) | 78 |
  | 46 | Smart iTX | 20 |

  The DXR Raman files store ID 1 (`Transmission_ESP`) with the string "Microscope".
- **`ERROR_FLAGS` is a bitmap of failed scan checks** For every rejected scan OMNIC adds 1 to the bad-scan count and ORs a bit into the map, so the map says which checks failed and the count how often. The labels are Thermo's own; the last column is what OMNIC does:

  | Bit | Member | Thermo's label | What sets it in OMNIC |
  |---|---|---|---|
  | 0x01 | `INVALID_BUFFER_OWNERSHIP` | invalid buffer ownership | the driver's `CM_NOBUFFER`, or a scan buffer in the wrong state |
  | 0x02 | `INVALID_DATA_POINTS` | invalid number of data points | the driver's `CM_BADDATA` (a missed block, wrong scan count, bad transfer; after a retry limit), or a scan with no points |
  | 0x04 | `COADD_FAILED`, alias `NO_CENTERBURST` | coaddition failed | the first scan's peak is less than 0.001 V from the mean (counts · 10 V / 2²³), or a failed floating-point co-add |
  | 0x08 | `CORRELATION_REJECT`, alias `CENTERBURST_SHIFTED` | correlation reject | the centreburst does not line up with the reference scans, or the shifted peak falls outside the scan |
  | 0x10 | `BUFFER_SPACE_EMPTY` | buffer space empty | no check found |
  | 0x20 | `COSMIC_RAY_REJECTION` | cosmic ray rejection | no check found |
  | 0x40 | `CHECKSUM_ERROR` | checksum error | bench message 0x406, which the bench driver never sends |
  | 0x80 | `ADC_SATURATION` | peak saturation error | the peak reaches 0x7EB850 counts (99 % of the 24-bit range); a warning, the scan is kept |
  | 0x100 | `TIMEOUT` | timeout | the driver's wait for data timed out. Also a processing failure that aborts the collection |
  | 0x200 | `COMMUNICATIONS_FAILED` | communications channel failed | a failed USB transfer (the driver's "Bad or stopped") |
  | 0x400 | — | none | message 0x2D, which the bench driver never sends |

    - Only 0x04, 0x08 and `NOT_A_MEASUREMENT` occur in the samples.
    - After 10 bad scans in a row the collection aborts.
    - Samples: 0x04 in all 115 maps with one bad scan, 0x08 in the maps with 2, 5 and 16 (the local `Sample_and_BG_Badscan` and `extA_badscans` samples). Those runs failed the alignment check every time; 0x08 does not mean "several". OMNIC also sets 0x04 from the first scan's amplitude check, so it doesn't always mean that a co-add failed. `test_error_maps_follow_bad_scan_counts` checks that a map is set exactly when scans were rejected.
    - `NOT_A_MEASUREMENT` (0xFFFFFFFF) is OMNIC's default for a map that was never set. Ratioing copies the background's map into the background fields, so it also marks a background without a map.
- **`ANNOTATION_TYPES`:** 0x1148 (2 records) is HEIGHTCORR with bit 0x1000, `REGION_00` (stored as the bytes `48 11`). The samples show the corrected-height layout, with text "Corrected Ht=…".

## Comparison with OMNIC's value lists

**Agreement with our enums.** Matching by (value, name) with the 2012 lists:
- Exact: `WINDOW_TYPES` (18/18), `BEAMPATH_TYPES` (45/45) and `APODIZATION_TYPES` (0–7; 8 was added in a newer OMNIC version). Newer versions add no beam paths; they only name sample compartment 3 "RightScope" (beam path 5 `RightMicroscope`), which older versions already used without a name.
- Nearly exact: `UNIT_TYPES` (41/42), `ACCESSORY_TYPE` (25/25 of the list) and `BENCH_TYPES` (131/133).
- Our enums also have later entries (benches 0x83–0x8D, newer detectors and units) from newer OMNIC versions.

**Added:**
- **`UNIT_TYPES.INTENSITY_B` (10):** "Intensity", like 29.
- **`BENCH_TYPES`:** `GALAXY_4020` (0x4A) and `GALAXY_6020` (0x4C).
- **`ACCESSORY_TYPE` 17–44:** the IDs OMNIC stores with the accessory name in its experiment settings, which match the smart-accessory programming table: 17 PAC 300 ESP, 18 Near-IR UpDRIFT, 19 Near-IR FiberPort, 20 Golden Gate ZnSe, 21/22 DuraScope 1/3 bounce, 23 Golden Gate KRS-5, 25 Smart ARK, 26 Mid-IR FiberPort, 28 NIR heated cuvette holder, 29 SpeculATR, 30 Nexus SAGA, 31 Smart Refractor, 32 Smart SplitPea, 36 Smart Thermal Orbit, 37 NIR integrating sphere, 41 iD3 ATR, 43 iD Base, 44 iD Foundation; 99 Test Shuttle E.S.P. from the programming table alone.
    - **Removed `Avatar_Smart_MIRacle` (18):** it came from a few old MIRacle experiment files whose other settings say 14; 18 is the UpDRIFT everywhere else. **`Smart_Golden_Gate` (153)** likewise comes only from a few old Golden Gate experiment files (other settings: 20/23); it is kept but marked unconfirmed. No sample spectrum has 18 or 153.
    - In older files IDs 3 and 4 carry two names each (3: ARK E.S.P. and Transmission E.S.P.; 4: ARK E.S.P. and Custom E.S.P.), so the number is not always one model.

- **`BENCH_TYPES` names from OMNIC's bench list:** 10 `VARIAN_UV`, 26 `S_740M`, 69 `DETERMINATOR`; the old names `VALERIAN_UV`, `S_240M` and `DETERMINATIR` stay as aliases. 121 is not in OMNIC's list, but the bench driver treats it like the iS5 (0x77).
- **`RAMAN_ACCESSORY_TYPES`** (new): OMNIC's Raman accessory list: 1 Microscope, 2 180°, 3 carousel, 11–14 universal platform (plate, universal insert, tablet, bottle holder), 15 vial/tube holder, 16 spinner, 50 fiber probe, 100 calibration/alignment tool. It explains DXR Raman spectra that store accessory 1 with the name "Microscope". The field is the same as for FT-IR (`ExperimentAccessoryInfo.SmartAccessoryID`), so the bench type decides which enum applies: `SPAFile.accessory` uses `RAMAN_ACCESSORY_TYPES` on the `DISPERSIVE_RAMAN_BENCHES` (iXR, DXRxi, DXR SmartRaman, DXR Raman Microscope, Almega) and `ACCESSORY_TYPE` otherwise. Only the DXR Raman Microscope is in the samples; the FT-Raman modules (950, 960, 9600) sit on FT-IR benches and keep `ACCESSORY_TYPE`.

**Conflicts, not applied:**
- **`DETECTOR_TYPES` and `BEAMSPLITTER_TYPES` are stored codes; OMNIC's display lists use its own IDs.** OMNIC translates between them when it reads and writes 0x6A. Translated, every code matches our enum name: detector 2 → OMNIC 3 "MCT/B", 10 → 12 "DTGS KBr", 41 → 19 "XL array"; beamsplitter 1 → 0 "KBr", 15 → 30 "XT-KBr". Beamsplitter codes from 16 up pass through unchanged, which is why XT-KBr occurs both as 15 and as 30 in the samples, and why the `*_DUP` members (0x14–0x19, 0x1E) duplicate the Mylar and XT-KBr names. Detector codes 14, 15 and anything outside the table become OMNIC's "Unknown" (20000).
- **The bench itself numbers detectors and beamsplitters by OMNIC's IDs**, not by the stored codes. On an iS50R with a DLaTGS/KBr, an MCT-A and a TEC extended InGaAs detector and KBr and CaF2 beamsplitters, the files store detector 10, 1 and 35 and beamsplitter 1 and 3. Those are OMNIC IDs 12, 1, 35 and 0, 2.
- **Stored detector 19 (`XL_ARRAY_DETECTOR`) is probably never written.** 19 is OMNIC's own ID for the XL array, which files store as 41 (`XLArray`), and OMNIC reads a stored 19 as "Unknown". The member is kept in case a newer OMNIC writes it; no sample has 19.
- **Detector codes 8 and 12 have other names in another Thermo name list** ("Bolometer" and "DTGS KRS5"). OMNIC itself shows them as "Ge" and "DTGS TEC", so the enum keeps `GE` and `DTGS_TEC`. No sample uses either code. Codes 16 and 17 (`HOT_GE`, `COOL_GE`) are the same germanium detector with its cooler off and on.
- **`SOURCE_TYPES` matches the bench's own source numbering.** An iS50 accepts 0 `DISABLED`, 1 `EXTERNAL`, 2 `IR`, 3 `VIS` and 11 `COLLIMATED_EMISSION`, and treats 9 `IR_TURBO` and 10 `IR_REST` as `IR`. The other members belong to other benches. The iS50 samples store `IR`, `VIS` and `EXTERNAL`. OMNIC already names 11 "Collimated Emission" in most of its source lists; newer OMNIC adds it to the last one and adds 12 "External right". No sample stores 11 or 12.
- **`APODIZATION_TYPES` 6–8 follow OMNIC's list.** OMNIC names 6 "Cosine" and 7 "Blackman-Harris" and computes them so; newer OMNIC keeps both and adds 8 "Blackman-Harris (3 term only)". spa_parse used to name 6 `BLACKMAN_HARRIS_4` and 7 `BLACKMAN_HARRIS_3`, after a reading of the OMNIC that collected the 2023 photoluminescence files (Zenodo 10839570); no OMNIC version we know uses those names, and the 12 DCPEM files with value 7 fit the 4-term window ([transform](../processing/transform.md)). The enum is now `COSINE` 6, `BLACKMAN_HARRIS_4` 7, `BLACKMAN_HARRIS_3` 8; `LEGACY_APODIZATION_TYPES` is removed.
- **`PHASE_CORRECTION_TYPES.DE_HASETH` (2)** is not in OMNIC's phase list, though its transform implements it; newer OMNIC adds it to the list and drops its sign flip ([transform](../processing/transform.md)).
