# Parameter sets

The information blocks (key 0x82) of experiments, configurations, reports and series are OMNIC parameter sets. Their structs are in `structs/parameter_sets.py`; `ExperimentInfo.payload` returns them, and an experiment gives them as attributes:

```python
with SPAFile("default.exp", mode="rb") as exp:
    collect = exp.data_collection_parameters
    print(collect.Resolution, collect.NumScans, collect.ApodizationFunction)
```

| Subtype | Struct | Attribute | Content |
|---|---|---|---|
| 0x06 | `BenchParameters` | `bench_parameters` | bench, beam path, source, aperture, velocity, filters, gain, serial number |
| 0x20 | `DisplayParameters` | `display_parameters` | a spectral window |
| 0x23 | `CollectParameters` | `data_collection_parameters` | resolution, scans, apodization, final format, corrections, background handling, autosave |
| 0x26 | `SearchParameters` | `search_parameters` | library search, QCheck, multi-component search |
| 0x29 | `SpectrumHeaderParameters` | `spectrum_header` | OMNIC's complete spectrum header; one per profile in series files |
| 0x2F | `BenchAccessoryParameters` | `bench_accessory_parameters` | GC interface temperatures, microscope and user ports |
| 0x38 | `SeriesCollectParameters` | `series_collect_parameters` | series collection: time, profiles, timed actions, quant method, gas settings |
| 0x3D | `PreferenceParameters` | `options_parameters` | the preferences of a configuration |
| 0x6E | `SeriesDisplayParameters` | `series_display` | display of a series |
| 0x73, 0x74 | `ReportPageParameters`, `ReportFieldParameters` | `report_parameters`, `report_field_parameters` | page and fields of a report template |
| 0x78 | `SpectralQualityParameters` | `spectral_quality_parameters` | quality checks and their limits, the smart accessory |
| 0x9C | `SuitabilityParameters` | `ssc` | system suitability tests: noise, throughput, contamination, x and y accuracy |
| 0x9D | `DetectorDCParameters` | `detector_dc` | detector DC levels; also in some spectra |
| 0xB2 | `ExtraInfo` | `exinfo` | three unnamed numbers (12, 0, 0 in all 49 records) |

- **Layout.** A set starts right after the block's length, at section offset + 6, and is packed. Fields, types and offsets follow OMNIC's own definition of each set, and so do the names. `Field<n>` has no known name.
- **Older blocks are shorter.** OMNIC only ever added fields at the end and reads the fields that are there. So does `ParameterSet`: a missing field is `None`, and setting it raises `ValueError`. Collect parameters occur with 336, 1104, 1106, 1422, 1424, 1426 and 1686 bytes, search parameters with 3446, 3474, 4844 and 5197.
- **Pointers are left out.** A file holds leftover memory addresses there; the structs name them in a comment.
- **The series set** (0x38) stores its arrays in place, `QuantMethod`, `actions` and `gas_settings` come after a string and are found through its length.
- **Bytes after the last field:** a report page is 450 or 454 bytes, of which the last 28 or 32 are unknown.
- **NIR dark settings** (0xBC) stay raw.

**Checked** on the experiments, configurations and reports that come with OMNIC (`tests/test_parameter_sets.py`, needs `OMNIC_NATIVE_DIR`): 162 bench, collect and quality sets, 156 accessory, 115 search, 112 series, 68 suitability, 314 report fields, 30 report pages, 10 displays, 5 preferences. Every block ends at a field, and the values make sense throughout, e.g. x-accuracy positions 3060, 1601 and 1028.3 cm⁻¹ (polystyrene), page margins 12.7 mm, 25 °C and 760 mmHg.
