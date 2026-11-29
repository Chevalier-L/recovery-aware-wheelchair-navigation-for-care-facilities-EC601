"""Declared synthetic test inputs, not measurements or executable geometry."""
from os import environ
REPOSITORY = environ['EC601_WORKSPACE_ROOT']
FIXTURES = {
    "no_alternative": dict(nodes=("main_junction", "accessible_bathroom"), patch=None, connector_valid=True),
    "alternative": dict(nodes=("main_junction", "nurse_station"), patch=None, connector_valid=True),
    "unknown_alternative": dict(nodes=("main_junction", "nurse_station"), patch="alternative_unknown", connector_valid=True),
    "unknown_original": dict(nodes=("main_junction", "accessible_bathroom"), patch="original_unknown", connector_valid=True),
    "unknown_connector": dict(nodes=("main_junction", "nurse_station"), patch=None, connector_valid=False),
}
