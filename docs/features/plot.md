# Overview plot (`spa_parse.plot`)

`plot_spa(spa_or_path, interferograms="both", annotations=True, save=None, show=False)` returns `[overview, details pages…]`. It needs the optional `plot` extra (matplotlib), which is included in `dev`. The figures are built without pyplot (headless) unless `show=True`. For a group file it returns `[group_figure, overview of each spectrum…]`. A `.pdf` save gets all pages (`PdfPages`); another suffix gets the overview only. CLI: `python -m spa_parse --plot|--save DIR FILE…`.

- **Page 1** (`subplot_mosaic`):
    - **Spectrum:** OMNIC orientation (high → low wavenumber); custom axis labels when set; title plus the first comment line.
    - **Annotations:** labels are anchored at the annotated point, because `y_label` is not in data units in every file (≈ 24 for absorbances below 1 in the enamel set). Area spans are shaded and baselines dashed.
    - **Peak-table** peaks are drawn as markers.
    - **Interferograms:** sample and background on retardation axes, with a ±64-point centreburst inset.
    - **Metadata:** a compact block.
- **Following pages:** every field of every typed struct and all text, in fixed 80-line columns, three per page.
- **Robustness:** each panel, overlay and text block fails separately with a red error note. The damaged `Input B` still plots its spectrum.
- **Tests:** `tests/test_plot.py` (skipped without matplotlib) has synthetic checks and a curated subset of 8 samples. Their PDFs are written to `test_files/plots/` (git-ignored).

**Series files** (`.srs`): `series_figure` shows all spectra as an image over time, OMNIC's profiles beside it and the spectra at five times below; an overview of each background follows. `plot_spa` chooses it by the file's signature.
