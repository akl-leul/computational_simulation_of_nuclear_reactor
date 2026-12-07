from typing import Any

import pytest

from radtherm.config import CoolantProperties, Materials, SolidMaterial
from radtherm.utils.exceptions import ConfigError


def test_reference_materials(ref_data: dict[str, Any]) -> None:
    mats = Materials.from_mapping(ref_data["materials"])
    assert mats.fuel.conductivity_W_mK == 3.0
    assert mats.coolant.model == "constant"


@pytest.mark.parametrize("field", ["conductivity_W_mK", "density_kg_m3", "specific_heat_J_kgK"])
def test_solid_properties_positive(field: str) -> None:
    data = {"conductivity_W_mK": 3.0, "density_kg_m3": 10400.0, "specific_heat_J_kgK": 300.0}
    data[field] = 0.0
    with pytest.raises(ConfigError, match=field):
        SolidMaterial.from_mapping(data)


def test_coolant_model_literal(ref_data: dict[str, Any]) -> None:
    coolant = dict(ref_data["materials"]["coolant"], model="steam_tables")
    with pytest.raises(ConfigError, match="model"):
        CoolantProperties.from_mapping(coolant)


def test_coolprop_mode_keeps_constant_fallback(ref_data: dict[str, Any]) -> None:
    coolant = dict(ref_data["materials"]["coolant"], model="coolprop")
    assert CoolantProperties.from_mapping(coolant).density_kg_m3 == 726.0
    del coolant["viscosity_Pa_s"]
    with pytest.raises(ConfigError, match="viscosity_Pa_s"):
        CoolantProperties.from_mapping(coolant)
