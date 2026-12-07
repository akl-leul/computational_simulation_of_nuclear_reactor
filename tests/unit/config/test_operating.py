from typing import Any

import pytest

from radtherm.config import AxialProfile, LocalLosses, OperatingConditions
from radtherm.config.constants import MIN_MASS_FLOW_KG_S
from radtherm.utils.exceptions import ConfigError


def _op(ref_data: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return dict(ref_data["operating"], **changes)


@pytest.mark.parametrize("flow", [0.0, -0.3])
def test_zero_or_negative_flow_mentions_natural_circulation(
    ref_data: dict[str, Any], flow: float
) -> None:
    with pytest.raises(ConfigError, match="natural circulation"):
        OperatingConditions.from_mapping(_op(ref_data, mass_flow_kg_s=flow))


def test_flow_below_minimum(ref_data: dict[str, Any]) -> None:
    with pytest.raises(ConfigError, match="below the minimum"):
        OperatingConditions.from_mapping(_op(ref_data, mass_flow_kg_s=MIN_MASS_FLOW_KG_S / 2))


def test_minimum_flow_accepted(ref_data: dict[str, Any]) -> None:
    op = OperatingConditions.from_mapping(_op(ref_data, mass_flow_kg_s=MIN_MASS_FLOW_KG_S))
    assert op.mass_flow_kg_s == MIN_MASS_FLOW_KG_S


def test_zero_power_allowed(ref_data: dict[str, Any]) -> None:
    op = OperatingConditions.from_mapping(_op(ref_data, linear_heat_rate_avg_W_m=0.0))
    assert op.linear_heat_rate_avg_W_m == 0.0


@pytest.mark.parametrize("pressure", [0.05e6, 22.064e6, 30e6])
def test_pressure_range(ref_data: dict[str, Any], pressure: float) -> None:
    with pytest.raises(ConfigError, match="pressure_Pa"):
        OperatingConditions.from_mapping(_op(ref_data, pressure_Pa=pressure))


def test_inlet_below_triple_point(ref_data: dict[str, Any]) -> None:
    with pytest.raises(ConfigError, match="inlet_temperature_K"):
        OperatingConditions.from_mapping(_op(ref_data, inlet_temperature_K=250.0))


def test_chopped_cosine_requires_extrapolation() -> None:
    with pytest.raises(ConfigError, match="extrapolation_length_m is required"):
        AxialProfile.from_mapping({"shape": "chopped_cosine"})
    prof = AxialProfile.from_mapping({"shape": "chopped_cosine", "extrapolation_length_m": 0.1})
    assert prof.extrapolation_length_m == 0.1


def test_extrapolation_only_for_chopped_cosine() -> None:
    with pytest.raises(ConfigError, match="only applies"):
        AxialProfile.from_mapping({"shape": "sine", "extrapolation_length_m": 0.1})


def test_default_profile_and_losses() -> None:
    assert AxialProfile().shape == "sine"
    losses = LocalLosses()
    assert (losses.inlet_loss_coefficient, losses.outlet_loss_coefficient) == (0.5, 1.0)
    assert losses.total_loss_coefficient == 1.5


def test_total_loss_with_grids() -> None:
    losses = LocalLosses.from_mapping({"spacer_grid_loss_coefficient": 0.9, "spacer_grid_count": 6})
    assert losses.total_loss_coefficient == pytest.approx(0.5 + 1.0 + 6 * 0.9)


@pytest.mark.parametrize(
    ("data", "needle"),
    [
        ({"spacer_grid_count": 2, "spacer_grid_positions_m": [1.0]}, "entries"),
        ({"spacer_grid_count": 2, "spacer_grid_positions_m": [2.0, 1.0]}, "ascending"),
        ({"inlet_loss_coefficient": -0.1}, "inlet_loss_coefficient"),
        ({"spacer_grid_count": -1}, "spacer_grid_count"),
    ],
)
def test_invalid_losses(data: dict[str, Any], needle: str) -> None:
    with pytest.raises(ConfigError, match=needle):
        LocalLosses.from_mapping(data)
