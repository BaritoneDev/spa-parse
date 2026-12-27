# SPA-Parse

SPA-Parse reads **.SPA files** from **Thermo Scientific** FTIR spectrometers (e.g., Nicolet iS50R), as written by **OMNIC**. It gives direct Python access to everything in the file: the spectrum, the interferograms and all metadata, much more than a CSV export keeps.

It also reads OMNIC's other files:

| File | Opened with | Contents |
|---|---|---|
| `.SPG` groups | `SPAFile`, `spa.spectra` | each spectrum with its own title, time, metadata and interferograms |
| `.SRS` series (GC-IR, TGA-IR, rapid scan) | `SRSFile` | spectra over time, background, profiles, Gram-Schmidt data |
| `.EXP` experiments | `SPAFile` | the experiment settings behind a measurement, field by field |
| `.QNT` quant methods | `SPAFile`, `spa.quant_method` | components, regions, standards, calibration arrays, settings |

It also reads OMNIC configuration (`.CON`) and report (`.RPT`) files with `SPAFile`, and user libraries (`.LBD`/`.LBT`) with `Library`; commercial libraries are refused.

## Features

- Python interface to the spectrum, the interferograms and every decoded metadata section
- Checks every size stated in the file
- Exports data and metadata together to an HDF5 file that other tools can read
- Overview plots and a `spa-parse` command
- Documents the file format: every section, field and enum value known so far, with its evidence
- Optionally recomputes spectra from the stored interferograms, as OMNIC does (experimental)

## Installation

```sh
pip install spa-parse
pip install "spa-parse[plot,hdf5]"   # with plots and HDF5 export
pip install "spa-parse[hitran]"      # HITRAN atmospheric correction (experimental)
```

For development:
```sh
git clone https://github.com/BaritoneDev/spa-parse.git
cd spa-parse
```

The development environment lives inside the project directory. Pick one:

**venv (default)**
```sh
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

**conda**
```sh
conda env create -p ./.conda -f environment.yml
conda activate ./.conda
# later, after dependency changes:
conda env update -p ./.conda -f environment.yml --prune
```

## Testing

Tests that need real data run against `.SPA` files in `test_files/`, which git ignores; without any files they are skipped. Download public samples with:
```sh
python scripts/fetch_test_files.py        # one file per source, ~4 MB
python scripts/fetch_test_files.py --all  # every unique .SPA in every source, ~106 MB + ~143 MB of archives (~1500 files)
```
OMNIC group (SPG) and series (SRS) files go to `test_files/omnic_groups/`, apart from the SPA files. [docs/format/spg-srs.md](https://github.com/BaritoneDev/spa-parse/blob/main/docs/format/spg-srs.md) describes them.

Archives need bsdtar for RAR and Info-ZIP `unzip` for Deflate64 zips. Of the 2 GB zip of Zenodo 10839570 only the SPA files are fetched, with HTTP range requests (about 40 MB).

The script verifies checksums, skips files that are already present and fetches only OMNIC files (`.SPA`, plus the SPG/SRS files above), each identical file once. The samples come from public Zenodo records (CC-BY-4.0, CC0 and CC-BY-SA-4.0), from `spectrochempy_data` and from `pricebenjamin/SPA-file-reader`; the full list is in the script. You can also add your own files anywhere under `test_files/`, or put them in a zip directly in `test_files/` and run `python scripts/fetch_test_files.py --no-download` to unpack the `.SPA` files from it.

Then:
```sh
pytest

# In parallel (standard library only; one process per CPU by default):
python scripts/run_tests_parallel.py
python scripts/run_tests_parallel.py -n 8
```

## Usage
```sh
spa-parse input.SPA      # or: python -m spa_parse input.SPA
```
This prints the header and sections of `input.SPA`.

From Python:
```python
from spa_parse import SPAFile

with SPAFile("input.SPA", mode="rb") as spa:
    x, y = spa.spectrum.x, spa.spectrum.values   # or spa.spectrum.to_numpy()
    print(spa.spectrum_meta.resolution, spa.bench_optics.detector)
    print(spa.description_history.text)
    spa.check_sizes()   # verify every stated size in the file
```

Groups and series:
```python
from spa_parse import SPAFile, SRSFile

with SPAFile("group.SPG", mode="rb") as spa:
    for member in spa.spectra:            # works for a single .SPA too
        print(member.title, member.datetime)
        x, y = member.spectrum.to_numpy()

with SRSFile("run.srs") as srs:
    x, times, values = srs.to_numpy()     # values: (spectra, points); times in minutes
    for profile in srs.profiles:
        print(profile.title)
```

Overview plot (needs the `plot` extra: `pip install "spa-parse[plot]"`, included in `dev`):
```python
from spa_parse.plot import plot_spa

plot_spa("input.SPA", show=True)          # overview + details pages
plot_spa("input.SPA", save="input.pdf")   # multi-page PDF
```
```sh
python -m spa_parse --plot input.SPA          # show
python -m spa_parse --save plots/ input.SPA   # write plots/input.pdf
```
The first page has the spectrum with its annotations and peak-table peaks, the interferograms (with the centreburst enlarged) and the main metadata. The following pages list every decoded field and all text: comment, history, system status, peak table and annotations.

### HDF5 export
Needs the `hdf5` extra (`pip install "spa-parse[hdf5]"`). The `hdf5-compression` extra adds hdf5plugin for zstd, blosc2 and lz4.
```python
from spa_parse.hdf5 import to_hdf5, to_hdf5_collection

to_hdf5("input.SPA", "input.h5")                       # gzip: readable by any HDF5 tool
to_hdf5("input.SPA", "input.h5", compression="zstd")   # needs hdf5plugin to read back too
to_hdf5_collection(["a.SPA", "b.SPA"], "set.h5")       # one complete subtree per file
```
```sh
python -m spa_parse --hdf5 out/ input.SPA [--compression zstd]
```
Layout (in this order):
```
/                       source and header attributes (title, datetime, source md5, encoding, ...)
/spectrum               float32 data; x_first, x_last, x_unit, y_unit
/spectrum_meta          SpectrumMeta fields as attributes
/interferograms/{sample,background}
/instrument/{bench,processing_flags}
/experiment/<subtype>   experiment_accessory, stepscan_meta, laserfreq, system, peak_table, ...
/text/{comment,history,custom_info}
/annotations            table (one row per annotation)
/sections               the key table, with the HDF5 path of every section
/raw/<index>_<KEY>      sections without a decoder (nothing is dropped)
```
Notes:
- Attribute names are the Python field names.
- Every enum or flag attribute is followed by `<name>_name`, its string form (e.g. `dataunit = 17`, `dataunit_name = "ABSORBANCE"`). The tables have a `type_name` column.
- The computed properties of each struct are stored after its fields, e.g. `measurement_time` (seconds), `resolution` and `opd_step` in `/spectrum_meta`.
- `source_name` (the original file name) is on every file's root. In a collection, each subtree also has `source_path`, and `/files` lists group → original file, in input order.
- Strings are fixed-length UTF-8, which h5py returns as `bytes` (`.decode()`).
- A damaged SPA raises `SizeMismatchError` and writes nothing.

### Experimental: OMNIC's processing
`spa_parse.experimental` holds opt-in, independent reimplementations of OMNIC's processing, with standard numerics and OMNIC's bugs fixed, checked against the spectra OMNIC stored. They are separate from reading a file, and their API may still change.
- `transform.recompute_spectrum(spa)`: OMNIC's interferogram-to-spectrum transform (apodization, phase correction, zero fill, ratio), from the interferograms stored in the file.
- `kramers_kronig`, `gas_correction` (H2O/CO2 correction against a reference spectrum) and `atmospheric_suppression` (needs a method file from your own OMNIC installation; spa_parse ships none).
- `atmospheric_model` (the `hitran` extra): atmospheric correction built from public HITRAN line data, not from OMNIC. The line data is downloaded to your machine on first use. If you publish results made with it, cite the HITRAN edition and HAPI (the text is in `atmospheric_model.SOURCE`):
  - HITRAN2024: I.E. Gordon et al., J. Quant. Spectrosc. Radiat. Transfer 353, 109807 (2026);
  - HAPI: R.V. Kochanov et al., J. Quant. Spectrosc. Radiat. Transfer 177, 15–30 (2016).

Details and accuracy against OMNIC: [docs/processing/](https://github.com/BaritoneDev/spa-parse/blob/main/docs/processing).

## Documentation
- [Documentation index](https://github.com/BaritoneDev/spa-parse/blob/main/docs/README.md)
- [File format](https://github.com/BaritoneDev/spa-parse/blob/main/docs/format/overview.md): header, key table and every section type
- [Python API](https://github.com/BaritoneDev/spa-parse/blob/main/docs/api.md)

## Contributing
Contributions, suggestions, and bug reports are welcome! Please open an issue or submit a pull request.

## License
This project is licensed under the MIT License.

## Trademarks
OMNIC, Nicolet and Thermo Scientific are trademarks of Thermo Fisher Scientific. spa-parse is an independent project, not affiliated with or endorsed by Thermo Fisher Scientific. It reads files for interoperability and contains no Thermo software or data.