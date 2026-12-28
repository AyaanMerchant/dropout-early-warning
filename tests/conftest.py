"""Shared test fixtures.

The dataset is loaded once per test session. On a fresh clone the first test
run downloads it to data/raw/ (see the README), after which tests run offline.
"""

import pytest

from src import data, scoring
from src.config import REPO_ROOT, load_config


@pytest.fixture(scope="session")
def config():
    return load_config()


@pytest.fixture(scope="session")
def raw_data(config):
    return data.load_raw_data(config)


@pytest.fixture(scope="session")
def splits(config):
    return data.load_splits(config)


@pytest.fixture(scope="session")
def built_artifacts():
    """Make sure `python run_all.py` has been run, because the app needs its output.

    On a fresh clone this runs the pipeline once; afterwards it does nothing.
    """
    needed = [
        REPO_ROOT / "reports" / "metrics.json",
        scoring.bundle_path("A"),
        scoring.bundle_path("B"),
    ]
    if not all(path.exists() for path in needed):
        import run_all

        run_all.run_pipeline()
