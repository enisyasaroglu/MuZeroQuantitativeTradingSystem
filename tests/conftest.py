import pytest

from src.service import evaluation


@pytest.fixture(autouse=True, scope="session")
def snapshots_in_tmp(tmp_path_factory):
    """Evaluations save data snapshots; keep the tests' out of data/service.
    Session-wide, so module-scoped fixtures that run evaluations use it too."""
    saved = evaluation.SNAPSHOT_DIR
    evaluation.SNAPSHOT_DIR = str(tmp_path_factory.mktemp("snapshots"))
    yield
    evaluation.SNAPSHOT_DIR = saved
