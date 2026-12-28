"""Shared test fixtures.

The dataset is loaded once per test session. On a fresh clone the first test
run downloads it to data/raw/ (see the README), after which tests run offline.
"""

import pytest

from src import data
from src.config import load_config


@pytest.fixture(scope="session")
def config():
    return load_config()


@pytest.fixture(scope="session")
def raw_data(config):
    return data.load_raw_data(config)


@pytest.fixture(scope="session")
def splits(config):
    return data.load_splits(config)
