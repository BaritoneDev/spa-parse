# OMNIC spectral libraries (.lbd / .lbt)

A library is a pair of files with the same name: `.lbd` holds the spectra, `.lbt` the text fields. They are not in the SPA container. Checked on 45 library files (31 `.lbd`, 14 `.lbt`) that come with OMNIC; all decode cleanly. No public specification or open-source reader was found.

**Scope:** spa_parse reads **user libraries only**. Protected commercial libraries are not supported: the reader refuses them.

## Header

Fixed-width ASCII fields; the first is the header length, `1024` or `2794`, then `\r\n`.

| Offset | Field |
|---|---|
| 0x00 | header length |
| 0x08, 0x5A, 0xAC | company, copyright, title (80 characters each) |
| 0xFE | version (`1.00`, `1.15`, `4.0 U`, `6.0 U`); 2.0 or less selects the old format |
| 0x116 | live entries |
| 0x3EC | deleted entries (total = live + deleted) |

**`.lbd` only:** 0x122 record size; 0x13E x units (1 = cm⁻¹); 0x146 y units (0x11 absorbance, 0x10 %T); 0x14E bits (8/16/32); 0x156 bytes per point; 0x15E points; 0x166/0x172 first and last x; 0x18A spacing; 0x1A2 field count; from 0x1A8 field descriptors (4-character code and 20-character name, `\r\n`-terminated), ended by `\x1A\x04`.

**`.lbt` only:** four 80-character description lines from 0x122; field count at 0x26A; descriptors from 0x270.

**Extended header (2794 bytes).** Used when a point takes 4 bytes. 0x45A/0x468 timestamps (seconds since 1900); 0x484–0x526 float parameters (0x526 = 2 × spacing); 0x53A/0x58C `Extra1`/`Extra2`; 0x5DE = 1280, the length of a block at 0x5EA that looks like a spectrum-header template (points +0x0C, x units +0x10, y units +0x14, first/last x as float +0x18/+0x1C, title +0x20). Not `SpectrumMeta`.

## Fields

The first digit of a field code gives its storage:

| Digit | Storage | Seen |
|---|---|---|
| 1 | text: u8 length + characters | compound name, functional groups FG1–6, date collected |
| 2 | 4 bytes | `213` pre-calc (float32, OMNIC's search norm) |
| 3 | 2 bytes | |
| 4 | spectrum: points × bytes per point | `400` |
| 5 | 1 byte | `512` deleted flag |
| 6 | 4-byte pointer | `609` text pointer (in `.lbd`), `611` spectrum pointer (in `.lbt`) |

## Records

- **`.lbd`:** fixed size, at header length + i × record size. File sizes match exactly (e.g. 2794 + 16 × 7480 bytes with 1867 float32 points).
- **`.lbt`:** a u16 length, the text fields, then the u32 spectrum pointer.
- **Pointers** are u32 stored in byte order [0, 2, 1, 3] (0x10B88 is stored `88 01 0B 00`). The two files point at each other.
- **y values:** u8 and u16 are unsigned and divided by 2^bits − 1; every 8- and 16-bit library spans exactly 0…255 or 0…65535, so these are **normalised** spectra and the original scale is lost. float32 is raw (absorbance).
- **x axis:** evenly spaced from first to last x, ascending. Check: a polystyrene entry peaks at about 698–704 cm⁻¹.

## Versions

Newer OMNIC versions use the same format (version `6.0 U`, the same field names).

## In spa_parse

`Library` (`library.py`, read-only) opens a user library by its `.lbd` or `.lbt` path and finds the other file next to it, in either letter case:

```python
with Library("polymers.lbd") as library:
    for entry in library:
        print(entry.name, entry.texts, entry.is_deleted)
    x, spectra = library.to_numpy()
```

- **Refused:** protected and commercial libraries raise `ProtectedLibraryError` before any entry is read. That includes the example and quality-control libraries that come with OMNIC.
- **Entries:** `y` (scaled to 0…1 for 8- and 16-bit libraries, `Library.is_normalized`), `x` (ascending), `texts`, `search_norm` (the pre-calc value).
- **Not read:** the extended header.
- **Tests:** `tests/test_library.py`: synthetic pairs with 8, 16 and 32 bits; with `OMNIC_NATIVE_DIR` every library of your own OMNIC installation.

**Open:** header fields 0x12E/0x136/0x17E/0x196 and the extended floats; a third file the reader opens when +0x33 is set; exactly what pre-calc is; real user libraries with deleted records (only one user example library was available).

## Not worth a parser

Bench parameter files (`.par`, `.cfg`), macros (`.mac`, text), and accessory and other INI files.
