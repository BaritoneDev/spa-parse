import shutil
from pathlib import Path

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent
TEST_FILES = REPO_ROOT / "test_files"

SPA_PATHS = sorted(
    p for p in TEST_FILES.rglob("*") if p.suffix.lower() == ".spa"
)


# Files altered by hand, which no longer follow OMNIC's layout.  Tests that
# check layout invariants skip them; all other tests still run on them.
MODIFIED_FILES = {
    "spa_files/testing omnic/PEM/Sat Mar 29 09-48-18 2025 (GMT+01-00) - Input B.SPA":
        "Input A with FF FF FF FF inserted at offset 708; section table not updated",
}


def spa_id(path):
    return str(path.relative_to(TEST_FILES))


def skip_if_modified(path):
    reason = MODIFIED_FILES.get(spa_id(path))

    if reason is not None:
        pytest.skip(f"modified file: {reason}")


@pytest.fixture(params=SPA_PATHS, ids=spa_id)
def spa_path(request):
    return request.param


@pytest.fixture
def spa_copy(tmp_path):
    """A writable copy of one SPA file."""
    if not SPA_PATHS:
        pytest.skip("no SPA test files found")

    destination = tmp_path / "copy.SPA"
    shutil.copyfile(SPA_PATHS[0], destination)
    return destination


def pytest_collection_modifyitems(config, items):
    """
    SPA_TEST_SHARD=i/n keeps every n-th test, starting at test i (0-based,
    in node-id order), so n processes together run the whole suite once.
    scripts/run_tests_parallel.py sets it.
    """
    import os

    shard = os.environ.get("SPA_TEST_SHARD")

    if not shard:
        return

    index, count = (int(part) for part in shard.split("/"))

    if not 0 <= index < count:
        raise pytest.UsageError(f"SPA_TEST_SHARD={shard}: need 0 <= i < n")

    ordered = sorted(items, key=lambda item: item.nodeid)
    keep = {id(item) for item in ordered[index::count]}

    selected = [item for item in items if id(item) in keep]
    deselected = [item for item in items if id(item) not in keep]

    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected
