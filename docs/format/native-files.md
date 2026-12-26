# OMNIC's own files in the SPA container

OMNIC stores experiments, configurations, quant methods and report templates in the same container as spectra: the SPA header, the 16-byte key table and keyed blocks. Surveyed over the files that come with older and newer OMNIC versions: 393 unique files with the "Spectral Data File" signature. They are Thermo's and not part of this repository; the tests read them from your own OMNIC installation through `OMNIC_NATIVE_DIR`.

## Inventory

| File type (0x120) | Kind (OMNIC class) | Unique files | Header version | `check_sizes()` | Main keys |
|---|---|---|---|---|---|
| 1 | spectrum (shipped `.spa`) | 133 | 200–521 | 132 pass | the usual; one 0x14E (9821 B) runs one byte past the end |
| 4 | quant method, TQFILE (`.qnt`) | 60 | 104, 500, 521 | 60 pass | about 90 keys; 0x10/0x16 up to 6.4 MB; 0x98 always 892 B |
| 10 | spectral group (`.spg`) | see [SPG and SRS](spg-srs.md) | | | |
| 13 | experiment, PF (`.exp*`; also `.rpt`) | 184 | 300–521 | 184 pass | 0x82 ×1372, 0x04 ×194, 0x01 ×81, 0x95 ×38, 0x6B ×9 |
| 15 | configuration, CFG (`.con*`) | 15 | 300, 410, 521 | 15 pass | 0xA1 ×437, 0xA2 ×312, 0xAD ×15, 0xBC ×5, 0x82/0x3D ×5, 0x01 ×27 |
| 16 | saved window or report with spectra | 1 | 521 | 1 pass | 17 spectra with 0x6B, 0x82 (0x20/0x73/0x74), 0x95, 0xB5, 0xC1, 0xC7, 0xD6 |

Newer OMNIC versions came with quant methods only, so experiments, configurations and reports cannot be compared between versions.

**Experiment info types** (0x82): 0x06/0x23/0x78 ×162 each, 0x2F ×156, 0x26 ×115, 0x38 ×112, 0x74 ×235, 0x9C ×68, 0xB2 ×49, 0x73 ×22, 0x79 ×8, 0x64 ×3, 0xBC ×1, and 112 blocks of class 0x40 without an info header.

## Container rules from OMNIC's code

1. **The signature is compared up to its NUL.** OMNIC writes "Spectral Data File\r\n" and its NUL, then 0x1E = 0, 0x11E = 0x1A, the file type at 0x120, 0x0209 at 0x122 and the table size at 0x124; bytes 21–29 are never written (leftover memory, e.g. `EXP`). `SPAHeader.magic` compares the same way. The title too can have leftover bytes after its NUL (93 experiments).
2. **Who writes which type:** CFG 15, PF (experiment) 13, SPG 10, COMBINE 1, TQ (quant) 4. Nothing seen writes 16.
3. **Table size.** The u16 at 0x124 counts 256-byte pages (16 records); the first block sits at 0x130 + 256·pages in all 393 files.
4. **Key identity.** The section lookup matches the u16 key, `key_index` (+0x0A) and the u32 at +0x0C, which is `class << 16 | instance` for info blocks. The full u16 matters in quant files: 0x83 and 0x183 both occur (2 files), and their 0x7B–0x8D are TQ keys (0x88 is the TQ fixed-parameter dump), not the child spectra 0x17B–0x18D. Info blocks repeat their class as `info_type`, except class 0x40 (112 blocks) and four of class 0x38, which have no info header.
5. **Key 0x01 is a freed slot** in these files. When OMNIC rewrites a parameter set it sets the old entry's key to 1; the section writer reuses a key-1 slot that is large enough. The key-0x01 blocks hold old info blocks (0x23, 0x38, 0x78, 0x06) and old menu items. In spectra spa_parse calls 0x01 `LIBRARY_GRID_SLOT`; whether that is also a freed slot is open (no spectrum has one).
6. **Padding is not zeroed.** The writer pads blocks to 4 bytes from an unzeroed buffer: 1–3 non-zero bytes after a block are leftover memory.
7. **Parameter sets are read field by field** ([parameter sets](parameter-sets.md) does the same). OMNIC's experiment reader seeks to +6 and passes the *table* length, not `info_length`, to its parameter reader, which copies each field that fits and keeps defaults for the rest. So older, shorter layouts load, and long tails are stale bytes: SEARCH (0x26) carries up to 1942 bytes of old library names, SCPO (0x38) 1297 zero bytes. Header versions 200/210 drop 0x104 bytes from PREF (0x3D).

## Experiments (type 13)

Mostly parameter sets (0x82) that spa_parse already knows from spectra, plus:
- **class 0x40 blocks** (44 B, no info header, `WheelRecord`): u32 position and the wheel's name[40] (validation, screen, filter wheel, polarizer);
- **0x95**: a Windows metafile (`01 00 09 00 00 03`);
- **0xB6**: a complete SQR (0x79) info block;
- **0x6B**: a 256- or 264-byte title;
- **0xBC** info: NIR dark settings.

**Report templates** (`.rpt`) are type 13 too: N field objects (FPO, 0x82/0x74, instance = field number), each followed by its content (0x04 text or 0x95 metafile) with `key_index` = that instance (not the set's own `FieldID`), and one page-layout object (PLPO, 0x73).

## Configurations (type 15)

- **0xA1 menu item** (`key_index` 1…n, `MenuItem`): `kind:u16, id:u16, flags:u16`; kind 0 (the state of a standard item) ends there (6 B), kind 1 (popup) adds name[80] (0x56 B), kinds 4–6 (added item) add name[80] and command[256] (0x156 B).
- **0xA2 toolbar button:** a standard one (kind 0, 0x156 B, `ToolbarButton`) has the same head, name[80] at +0x06 and tooltip[80] at +0x106; one for a command (kinds 4–6, 600 B, `ToolbarCommand`) has an image number at +0x06 and name[80], tooltip[80] and command[256] at +0x08, +0x108 and +0x158.
- **0xAD toolbar state** (14 B, `ToolbarState`): three zeros, width, height, style, toggle.
- **0xBC**: the library path.
- **0x82/0x3D PREF**: preferences, about 6.4 KB.
OMNIC deletes every section with a key before writing it again.

## Quant methods (type 4)

Names are OMNIC's own parameter names.

**Two block formats** cover nearly everything:
- **strings:** u16 count, u16 length, NUL-terminated strings;
- **arrays:** u16 rows, u16 columns, u32 count, values row by row: float32, or float64 when `SaveArraysAsSingle` is off (the oldest files), u16, u32 or 32-bit flags. Newer files have 4 unused bytes and padding after them. rows and columns are the low 16 bits; count is right.

| Key | Content |
|---|---|
| 0x98 | method header, 890 B or 374 B (`QuantMethodHeader`): type (31 PCR, 68 measurement only), components, standards, regions, spacing, points, y unit code, revision, standards library, developer |
| 0x9F | settings (`QuantOptions`), up to 2650 B, 2982 B in newer OMNIC versions: 215 of TQ Analyst's parameters 9–399, e.g. `PCRSpecial` +0xE4, `PCRWgtIntensity` +0x986, `SaveArraysAsSingle` +0x9C |
| 0x0D, 0x74, 0x23 | names, abbreviations and units of the components |
| 0x83 | description (text from +4) |
| 0x0E, 0x10 | concentrations (standards × components), spectra of the standards |
| 0x0F | regions, 13 floats each: measurement type, baseline type, baseline points, constant, start, –, end, baseline region 1 (7, 9), component (8), baseline region 2 (10, 12), minimum height (11); 5 floats in the oldest files |
| 0x22 | pathlength: u16 type, u16 count, a region, a value per standard |
| 0x99 | factors: u16 components, used per component, maximum per component |
| 0x7A | component in region |
| 0x73, 0x131 | significant digits of the results, per component and per composite |
| 0xC3, 0xD2, 0x156 | per component, a u16 each without a header: type, number of regions, whether it goes to the text file |
| 0xD3 | the same per class: calibration per class |
| 0x134, 0x157 | the same per composite: type, text file |
| 0x7B, 0x7C, 0x132, 0xBD | expected range, control limits, threshold limits, uncertainty limits (`key_index` 0: components, 1: composites; 0xBD/1 is the critical RMSE, 0x183 the composites' uncertainty) |
| 0x72 | slope and intercept (0 components, 1 composites) |
| 0xC5, 0x12E–0x130 | composites: names, abbreviations, units, formulas |
| 0x7F, 0x9C, 0x9D, 0x15C, 0x81, 0xA0, 0xD8 | per standard: usage, displayed, correction usage, variation group, temperature and pressure, index (0 used, 1 feasibility, 2 deleted), baseline ID |
| 0xAC, 0x7E | points per region (further index numbers per component), usage mask per point |
| 0x16, 0x17, 0x18, 0x12–0x15, 0x87 | calibration: loadings (points × factors), regression, scores (standards × factors), centers and scales, cumulative variance in % |
| 0x19, 0xA3, 0xA4, 0xA5, 0xA8, 0x15B, 0x15D | results object (class 0x72): calibration error, PLS scores, calibration and cross-validation results, full and region fit, ignored and variational results |
| 0xB2, 0xB3, 0xB4, 0xC6, 0xD9, 0xB1 | residuals, standard deviation, correlations, bias, residual variances (0 x, 1 y, 2 calibration x, 3 F result) |
| 0x80, 0xA6, 0x77 | performance index (old, new), feasibility ANOVA, suggested factors |
| 0x9B, 0xE0, 0x142, 0x143, 0xC2, 0xC4, 0xC8, 0xD7 | corrections and preprocessing: correction, pathlength, cross correction, standard addition, smoothing coefficients, baseline indices, polynomial baseline, settings per region |
| 0x13B–0x13D, 0x147–0x149 | peak fits, targets |
| 0x133, 0x144, 0x14F, 0x150, 0x154, 0x155, 0x158, 0x159, 0x15F, 0x17F, 0x181, 0x182 | class uncertainty, column widths, extra libraries, spectral limits, F statistics, extra library data, categories, F ratio limits, uneven x data, true values, included methods |
| 0x84, 0x88, 0xDE | application ID, TQ's fixed-parameter dump, temperature and pressure settings |

By shape and value only: the names of 0x12–0x18. The check that the names are right: `PCRSpecial` = 12 and `PCRWgtIntensity` are the two options the atmospheric suppression was found to depend on, at the offsets found there by experiment; the 35 PCR methods have loadings, scores and variance of matching sizes, the variance rising from 0 towards 100 %.
- **Newer OMNIC versions add** (two of the shipped methods have the first two; the others from the writer's code only):
    - 29 fields at the end of 0x9F, from +0xA5A: `ReferencePathlength`, `MethodCopyright`, `AllowAlwaysPass`, `LockDownStds`, `AutopathlengthOption`, …; all 0 in both methods, which hold 2940 B;
    - 0x185 (164 B, `QuantCollection`, `method.collection`): how the standards were collected (scans, resolution, aperture, velocity, bench, laser, apodization, x range), copied from the first standard's header;
    - 0x192 pure-spectrum contribution, 0x195 detection factors, 0x193 laser frequency and 0x194 x shift per standard;
    - 0x190 and 0x191, alternative components and composites, and 0x18E, arrays of unknown meaning: raw.

**In spa_parse:** `spa.quant_method` (`QuantMethod`): `components`, `units`, `regions`, `header`, `options`, `factors`, `method["loadings"].to_numpy()`, `method.names`. The atmospheric suppression's `load_method` uses it.

## Saved windows and reports (file type 16)

One file: 17 spectra (each a block run with a 256/264-byte 0x6B title), display blocks (0x82 info 0x20) per pane, report fields (0x74, 0x73), metafiles (0x95, 0xC1 EMF), 0xB5 (76 B, unknown) and an electronic signature:
- **0xC7 signature** (`Signature`; quant methods can have one too): `u16 1, u16 100, u32 64`, a 64-byte RSA signature, `u32 84`, a CryptoAPI PUBLICKEYBLOB ("RSA1", 512-bit), then the signer and reason in UTF-16. OMNIC verifies it; spa_parse does not.
- **0xD6** (`SignatureText`): the signature's display text (`u32 length`, UTF-16 "By: …\r\nDate: …").
- **0x14E** (in one spectrum): a whole embedded SPA file.
Its `key_index` numbers panes, not spectra (`index_long` tells those of a pane apart), and its blocks overlap by 1–2 bytes ([SPG and SRS](spg-srs.md)).

## In spa_parse

- **`SPAFile` opens all of these**; `spa.kind` (`FILE_TYPES`) tells what a file is, `Section.key` gives the full key, `owner_class`/`owner_instance` the object a block belongs to and `is_free` a freed slot. `SPAFile.strict_sizes` is False here: leftover bytes after an info block are accepted, and the last block may lack bytes at the end of the file (67 files, always the tail after a complete info block).
- **Parameter sets:** every set but NIR dark has its [struct](parameter-sets.md). A system-status block with memory pointers instead of its texts stays raw. In four series blocks the type in the info header is 0; the class of the owning object tells it.
- **Contents:** `spa.wheels`, `spa.menu_items`, `spa.toolbar_buttons`, `spa.report_fields`, `spa.quant_method`; keys that mean something else per kind of file get their struct from `Section.payload` only in that kind. HDF5 and plot work for every kind.
- **Still raw:** metafiles, NIR dark settings, the quant keys without a name in `QUANT_BLOCKS`, 0xB5.
- **Tests:** `OMNIC_NATIVE_DIR` (paths separated by `os.pathsep`), skipped when unset; synthetic fixtures for each struct.

**Open:** who writes type 16 and what 0xB5 holds; whether key 0x01 in spectra is also a freed slot; 0x18E; whether OMNIC reads a stale SEARCH tail into newer fields.
