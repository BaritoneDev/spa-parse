import subprocess
import sys


def test_import_has_no_side_effects(tmp_path):
    # Fresh interpreter in an empty directory: importing must not print
    # anything or try to open files.
    result = subprocess.run(
        [sys.executable, "-c", "import spa_parse"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == ""


def test_public_api():
    import spa_parse

    for name in (
        "SPAFile",
        "inspect_spa",
        "SPAHeader",
        "SectionMeta",
        "Section",
        "SpectrumMeta",
        "OBCFILTERS",
        "SECTION_TYPES",
        "UNIT_TYPES",
        "BENCH_TYPES",
        "OMNIC_EPOCH",
        "BinaryFormatError",
    ):
        assert hasattr(spa_parse, name), name
