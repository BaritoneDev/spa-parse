# Annotations (keys 0xBB `ANNOTATIONS` and 0x68 `BASIC_ANNOTATIONS`)

Implemented in `structs/annotations.py`.

## Layout

Verified on 3414 records in 384 files with no exceptions:
- The count is a `uint32`. Records are packed without alignment, and the section is NUL-padded after the last one (sections are preallocated, about 3× the records).
- A record is `type:uint16`, then `x`, `x_label` and `y_label` as `float32`, then the NUL-terminated `text`, then the optional floats.
- An `Annotations` record starts with an extra `length:uint16` that counts itself and matches the computed size in every record.
- The `type` value is also the `ANNOTATION_FLAGS`:
    - `BASELINE` (0x40) adds `baseline_start` and `baseline_end`;
    - `AREA` (0x80) or `CURSOR` (0x100) adds `area_start` and `area_end`.
  For the height types (`CURSOR`), both "area" floats equal the cursor position.

## Python API

- **`BasicAnnotations` and `Annotations`** are read-only sequences of records. `len`, indexing and iteration go through a cursor walk; `.records` gives a list. `spa.annotations` returns either type.
- **The records** are `BasicAnnotation` and `Annotation`, ordinary `BinaryStruct`s at their own offsets with a callable `SIZE`. `flags` decodes the type. Optional floats are `None` when absent. `text` uses the file's encoding.
- **Errors:** a record that runs past the section raises `BinaryFormatError`; a `length` that disagrees with the layout raises `SizeMismatchError`.
- **Writing:**
    - Numbers are written in place.
    - `text` can only be replaced by text of the same encoded length, so later records don't move.
    - Changing `type` changes the layout and is not checked.
    - Inserting or removing records is not supported; it would change the section length and the later block offsets.
- **Tests:** synthetic tests in `test_structs.py`, real-data invariants in `test_spa_file.py::test_annotations`.

## Observations

- **Type values:** `BasicAnnotations` holds only `REGION` (0x0008) and `CURSOR` (0x1008) peak labels (3399 records). `Annotations` also holds the AREA, AREACORR, HEIGHT and HEIGHTCORR measurements, plus 0x1148 (HEIGHTCORR with bit 0x1000), `ANNOTATION_TYPES.REGION_00`. The samples show the corrected-height layout, with text "Corrected Ht=…". Values outside the enum stay an int, and the flags still decide the layout.
- **Section count:** no file has both section types or more than one of either.
- **Bit 0x1000** (`ANNOTATION`) marks labels that OMNIC has read or copied. OMNIC sets it whenever it adds a label to a spectrum, including when reading 0x68/0xBB and when copying labels from another spectrum, and never clears it. So a record without it was made after the file was last opened, which fits the two local files (`Input Bc`/`Bd`) that differ only in this bit on one label. It doesn't track whether the label was moved off its position (`x_label != x`): 2630/519 records with the bit, 186/79 without.
- **Section choice:** OMNIC's writer uses 0xBB if any record has bit 0x04, 0x40, 0x80 or 0x100, and 0x68 otherwise.
- **`KEEP_ON_CLEAR` (0x04, our name):** OMNIC's delete-by-type skips these labels. Never set in the samples.
- **`y_label`** is not in data units in every file (≈ 24 for absorbances below 1 in the enamel set), so the plot anchors labels at the annotated point.
