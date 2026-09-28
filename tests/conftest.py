from pathlib import Path

import matplotlib
import pytest

matplotlib.use("Agg")


@pytest.fixture
def example_map() -> Path:
    return Path(__file__).parents[1] / "data" / "indoor_map.json"

