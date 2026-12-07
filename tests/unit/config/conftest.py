import copy
import tomllib
from collections.abc import Callable
from typing import Any

import pytest

from radtherm.config.loader import presets_dir

Data = dict[str, Any]


@pytest.fixture(scope="session")
def _reference_raw() -> Data:
    with (presets_dir() / "pwr_reference.toml").open("rb") as fh:
        return tomllib.load(fh)


@pytest.fixture
def ref_data(_reference_raw: Data) -> Data:
    """A fresh, mutable copy of the raw pwr_reference.toml contents."""
    return copy.deepcopy(_reference_raw)


@pytest.fixture
def mutate(ref_data: Data) -> Callable[..., Data]:
    """Return ref_data with dotted-path overrides, e.g. mutate(**{"geometry.rod_pitch_m": 1})."""

    def _mutate(**changes: Any) -> Data:
        data = copy.deepcopy(ref_data)
        for dotted, value in changes.items():
            *parents, leaf = dotted.split(".")
            node = data
            for key in parents:
                node = node.setdefault(key, {})
            node[leaf] = value
        return data

    return _mutate
