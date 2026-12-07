from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from radtherm.config import (
    RadthermCase,
    case_to_dict,
    list_presets,
    load_case,
    load_preset,
    parse_case,
    save_case,
)
from radtherm.utils.exceptions import ConfigError, ExportError

PRESETS = ["high_power", "low_flow", "pwr_reference"]


def test_list_presets() -> None:
    assert list_presets() == PRESETS


@pytest.mark.parametrize("name", PRESETS)
def test_presets_load(name: str) -> None:
    case = load_preset(name)
    assert isinstance(case, RadthermCase)
    assert case.estimated_max_outlet_temperature_K() < case.saturation_temperature_K()


@pytest.mark.parametrize("name", PRESETS)
def test_roundtrip(name: str, tmp_path: Path) -> None:
    case = load_preset(name)
    out = save_case(case, tmp_path / "sub" / f"{name}.toml")
    text = out.read_text(encoding="utf-8")
    assert "EDUCATIONAL USE ONLY" in text
    assert "hydraulic_diameter_m" not in text
    assert load_case(out) == case


def test_reference_values() -> None:
    """pwr_reference.toml must equal the master prompt §2.5 table."""
    c = load_preset("pwr_reference")
    g, m, op = c.geometry, c.materials, c.operating
    assert (g.fuel_radius_m, g.clad_inner_radius_m, g.clad_outer_radius_m) == (
        4.096e-3,
        4.180e-3,
        4.750e-3,
    )
    assert (g.rod_pitch_m, g.heated_length_m) == (12.6e-3, 3.66)
    assert op.linear_heat_rate_avg_W_m == 17.8e3
    assert (m.fuel.conductivity_W_mK, m.cladding.conductivity_W_mK) == (3.0, 17.0)
    assert (m.fuel.density_kg_m3, m.fuel.specific_heat_J_kgK) == (10400.0, 300.0)
    assert (m.cladding.density_kg_m3, m.cladding.specific_heat_J_kgK) == (6550.0, 330.0)
    assert m.gap.conductance_W_m2K == 5700.0
    assert op.pressure_Pa == 15.5e6
    assert op.inlet_temperature_K == pytest.approx(292.0 + 273.15, abs=1e-12)
    assert op.mass_flow_kg_s == 0.30
    cool = m.coolant
    assert (cool.density_kg_m3, cool.specific_heat_J_kgK) == (726.0, 5500.0)
    assert (cool.conductivity_W_mK, cool.viscosity_Pa_s) == (0.56, 9.0e-5)
    losses = op.local_losses
    assert (losses.inlet_loss_coefficient, losses.outlet_loss_coefficient) == (0.5, 1.0)
    assert losses.spacer_grid_loss_coefficient == 0.0


def test_unknown_key(tmp_path: Path) -> None:
    text = tmp_path / "x.toml"
    case_text = save_case(load_preset("pwr_reference"), tmp_path / "ok.toml").read_text("utf-8")
    text.write_text(case_text.replace("[geometry]", "[geometry]\nfuel_radius_mm = 4.0"), "utf-8")
    with pytest.raises(ConfigError, match="fuel_radius_mm") as info:
        load_case(text)
    assert str(text) in str(info.value)


def test_bad_toml(tmp_path: Path) -> None:
    bad = tmp_path / "bad.toml"
    bad.write_text("[geometry\nfuel = ", encoding="utf-8")
    with pytest.raises(ConfigError, match="Invalid TOML"):
        load_case(bad)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Cannot read"):
        load_case(tmp_path / "nope.toml")


def test_unknown_preset() -> None:
    with pytest.raises(ConfigError, match="pwr_reference"):
        load_preset("does_not_exist")


def test_save_failure(tmp_path: Path) -> None:
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(ExportError):
        save_case(load_preset("pwr_reference"), blocker / "case.toml")


def test_custom_preset_dir(tmp_path: Path) -> None:
    save_case(load_preset("low_flow"), tmp_path / "mine.toml")
    assert list_presets(tmp_path) == ["mine"]
    assert load_preset("mine", tmp_path).operating.mass_flow_kg_s == 0.27


def test_chopped_cosine_roundtrip(tmp_path: Path) -> None:
    data = case_to_dict(load_preset("pwr_reference"))
    data["operating"]["axial_profile"] = {"shape": "chopped_cosine", "extrapolation_length_m": 0.1}
    case = parse_case(data)
    assert load_case(save_case(case, tmp_path / "c.toml")) == case


@settings(
    max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(
    fuel_radius=st.floats(3.0e-3, 5.0e-3),
    gap=st.floats(1.0e-5, 2.0e-4),
    clad=st.floats(3.0e-4, 1.0e-3),
    pitch_factor=st.floats(1.05, 1.6),
    length=st.floats(1.0, 4.0),
    inlet=st.floats(500.0, 560.0),
    flow=st.floats(0.25, 0.6),
    power=st.floats(0.0, 15.0e3),
)
def test_roundtrip_property(
    fuel_radius: float,
    gap: float,
    clad: float,
    pitch_factor: float,
    length: float,
    inlet: float,
    flow: float,
    power: float,
    tmp_path: Path,
) -> None:
    data = case_to_dict(load_preset("pwr_reference"))
    r_co = fuel_radius + gap + clad
    data["geometry"].update(
        fuel_radius_m=fuel_radius,
        clad_inner_radius_m=fuel_radius + gap,
        clad_outer_radius_m=r_co,
        rod_pitch_m=2.0 * r_co * pitch_factor,
        heated_length_m=length,
    )
    data["operating"].update(
        inlet_temperature_K=inlet, mass_flow_kg_s=flow, linear_heat_rate_avg_W_m=power
    )
    case = parse_case(data)
    assert load_case(save_case(case, tmp_path / "prop.toml")) == case
