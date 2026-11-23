"""Tests for spa_parse.plot (skipped without matplotlib)."""
import re
import struct

import pytest

pytest.importorskip("matplotlib")

from conftest import MODIFIED_FILES, SPA_PATHS, TEST_FILES, spa_id
from test_structs import annotation_record, annotation_section, section_file, spectrum_meta_bytes

from spa_parse import SECTION_TYPES, SPAFile, UNIT_TYPES
from spa_parse.plot import details_figures, overview_figure, plot_spa


PLOTS = TEST_FILES / "plots"


def pdf_pages(path):
    return len(re.findall(rb"/Type\s*/Page\b(?!s)", path.read_bytes()))


def figure_texts(figure):
    texts = [t.get_text() for t in figure.texts]

    for ax in figure.axes:
        texts += [t.get_text() for t in ax.texts]
        texts += [ax.get_title(loc="left"), ax.get_xlabel(), ax.get_ylabel()]

    return "\n".join(texts)


def synthetic_file(tmp_path):
    values = [0.1, 0.5, 0.9, 0.4, 0.2]
    meta = spectrum_meta_bytes(
        spectrum_points=len(values), xunit=UNIT_TYPES.WAVENUMBERS_CM1,
        dataunit=UNIT_TYPES.ABSORBANCE, wavenumber_max=4000.0, wavenumber_min=400.0,
    )
    peak = annotation_section([annotation_record(0x1008, 1300.0, 1300.0, 0.95, b"1300 peak")])
    comment = b"first line\x00second line\x00".ljust(24, b"\x00")

    return section_file(tmp_path, [
        (SECTION_TYPES.METADATA_SPECTRUM, meta),
        (SECTION_TYPES.SPECTRUM, struct.pack(f"<{len(values)}f", *values)),
        (SECTION_TYPES.PROCESSING_FLAGS, bytes.fromhex("02 00 0c 00 00 10 80 00 00 00 00 00")),
        (SECTION_TYPES.BASIC_ANNOTATIONS, peak),
        (SECTION_TYPES.USER_TEXT_COMMENT_BOX, comment),
    ])


def test_synthetic_overview_and_details(tmp_path):
    path = synthetic_file(tmp_path)

    with SPAFile(path, mode="rb") as spa:
        overview = overview_figure(spa)
        details = details_figures(spa)

    text = figure_texts(overview)
    assert "Absorbance" in text and "Wavenumbers" in text
    assert "1300 peak" in text
    assert "first line" in text                    # first comment line in the title
    assert "absorbance_or_log" in text             # set processing flags

    spectrum_axes = next(ax for ax in overview.axes if ax.get_ylabel() == "Absorbance")
    left, right = spectrum_axes.get_xlim()
    assert left > right                            # wavenumbers drawn high to low

    detail_text = "\n".join(figure_texts(figure) for figure in details)
    assert "second line" in detail_text            # the full comment
    assert "METADATA_SPECTRUM" in detail_text and "spectrum_points" in detail_text


def test_saved_pdf_has_all_pages(tmp_path):
    path = synthetic_file(tmp_path)
    target = tmp_path / "out" / "plot.pdf"

    figures = plot_spa(path, save=target)

    assert target.read_bytes().startswith(b"%PDF")
    assert pdf_pages(target) == len(figures) >= 2


# A curated subset of the samples, one per kind; PDFs go to test_files/plots/.
SUBSET = [
    "PEM/ATR.SPA",                                   # single beam, sample interferogram
    "Enamel_African_ungulates/FTIR spectra/BlackWB1_01.SPA",  # absorbance, both ifgs, labels, peak table
    "16-45-07 2025 (GMT+01-00) - Input Ba.SPA",      # area / height / baseline annotations
    "Raman Spectroscopy 1.SPA",                      # Raman, custom y-axis label
    "spectrochempy/interfero.SPA",                   # standalone interferogram
    "repod/0D2C0O/FTIR/SiO2.SPA",                    # %reflectance, no interferograms
    "pricebenjamin/113-degC/11301_2-16.SPA",         # single-sided interferograms
    next(iter(MODIFIED_FILES)),                      # damaged file: error panels
]


@pytest.mark.parametrize("name", SUBSET)
def test_plot_subset(name):
    path = next((p for p in SPA_PATHS if str(p).endswith(name) or name in spa_id(p)), None)

    if path is None:
        pytest.skip(f"{name} not present")

    target = PLOTS / spa_id(path)
    target = target.with_name(target.name + ".pdf")

    figures = plot_spa(path, save=target)

    assert target.stat().st_size > 0
    assert pdf_pages(target) == len(figures)
