from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")


@pytest.fixture
def example_map() -> Path:
    return Path(__file__).parents[1] / "data" / "indoor_map.json"


@pytest.fixture
def assisted_care_map() -> Path:
    return Path(__file__).parents[1] / "data" / "assisted_care_map.json"


@pytest.fixture
def evaluation_scenarios() -> Path:
    return Path(__file__).parents[1] / "data" / "evaluation_scenarios.json"
