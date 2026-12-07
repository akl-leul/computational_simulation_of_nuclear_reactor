"""Plant configuration: reference values, derived quantities and validation."""

from __future__ import annotations

import math
import tomllib
from pathlib import Path
from typing import Any

import pytest

from radtherm.plant.config import (
    default_plant_path,
    load_plant_config,
    parse_plant_config,
)
from radtherm.utils.exceptions import ConfigError, PlantConfigError


def _raw() -> dict[str, Any]:
    with default_plant_path().open("rb") as fh:
        return tomllib.load(fh)


def test_reference_plant_derived_values() -> None:
    cfg = load_plant_config()
    assert cfg.core.fuel_rods == 193 * 264
    # PLAN §1.4 gap 3: q'_avg = 3 411 MW / (50 952 × 3.66 m)
    assert cfg.core.average_linear_heat_rate_W_m == pytest.approx(3.411e9 / (50952 * 3.66))
    assert cfg.core.average_linear_heat_rate_W_m == pytest.approx(18_290.0, rel=1e-3)
    assert cfg.flow_per_rod_kg_s == pytest.approx(17400 * 0.945 / 50952)
    cp = cfg.coolant.specific_heat_J_kgK
    assert cfg.vessel_outlet_temperature_K() == pytest.approx(565.15 + 3.411e9 / (17400 * cp))
    assert cfg.core_outlet_temperature_K() > cfg.vessel_outlet_temperature_K()
    assert cfg.core_outlet_temperature_K(0.0) == cfg.cold_leg_temperature_K
    assert cfg.kinetics.beta == pytest.approx(0.006502)
    beta_i, lam_i = cfg.kinetics.active()
    assert len(beta_i) == 6
    assert cfg.kinetics.one_group_lambda_per_s == pytest.approx(
        cfg.kinetics.beta / sum(b / lam for b, lam in zip(beta_i, lam_i, strict=True))
    )
    vol = 50952 * math.pi * cfg.core.fuel_radius_m**2 * 3.66
    assert cfg.fuel_heat_capacity_J_K == pytest.approx(vol * 10400.0 * 300.0)
    t_m0 = 0.5 * (cfg.cold_leg_temperature_K + cfg.core_outlet_temperature_K())
    assert cfg.fuel_to_moderator_resistance_K_W == pytest.approx((900.0 - t_m0) / 3.411e9)


def test_one_group_option() -> None:
    raw = _raw()
    raw["kinetics"]["groups"] = "one"
    cfg = parse_plant_config(raw)
    beta_i, lam_i = cfg.kinetics.active()
    assert beta_i == (cfg.kinetics.beta,)
    assert lam_i == (cfg.kinetics.one_group_lambda_per_s,)


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (("cold_leg_temperature_K",), 700.0, "below T_sat"),
        (("total_rcs_flow_kg_s",), 2000.0, "reaches T_sat"),
        (("total_rcs_flow_kg_s",), 0.0, "greater than 0"),
        (("core", "clad_inner_radius_m"), 4.0e-3, "radii"),
        (("core", "rod_pitch_m"), 9.0e-3, "pitch"),
        (("kinetics", "beta_i"), [0.001], "same length"),
        (("kinetics", "lambda_i_per_s"), [0.0124, 0.0305, 0.111, 0.301, 1.14, -1.0], "> 0"),
        (("kinetics", "beta_i"), [0.5, 0.5, 0.1, 0.1, 0.1, 0.1], "< 1"),
        (("feedback", "doppler_pcm_per_K"), 1.0, "less than or equal"),
        (("decay_heat", "fit_window_s"), [10.0, 1.0], "fit_window"),
        (("decay_heat", "group_lambdas_per_s"), [1.0, -1.0], "> 0"),
        (("core_thermal", "average_fuel_temperature_full_power_K"), 500.0, "fuel temperature"),
        (("runtime", "time_step_s"), 5.0, "chunk"),
        (("pressurizer", "heat_loss_W"), 5.0e6, "heat loss"),
        (("pressurizer", "steam_density_kg_m3"), 700.0, "lighter"),
        (("steam_generators", "full_power_steam_pressure_Pa"), 8.0e6, "below the cold leg"),
        (("feedwater", "temperature_K"), 560.0, "subcooled"),
        (("steam_generators", "no_load_average_temperature_K"), 590.0, "no-load T_avg"),
        (("steam_dump", "opening_pressure_Pa"), 6.0e6, "steam dump"),
    ],
)
def test_non_physical_values_are_rejected(
    path: tuple[str, ...], value: object, message: str
) -> None:
    raw = _raw()
    node = raw
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(PlantConfigError) as info:
        parse_plant_config(raw, source="test.toml")
    assert isinstance(info.value, ConfigError)
    assert any(message in p for p in info.value.problems), info.value.problems
    assert "test.toml" in str(info.value)


def test_duplicate_bank_names_are_rejected() -> None:
    raw = _raw()
    raw["rod_banks"][1]["name"] = raw["rod_banks"][0]["name"]
    with pytest.raises(PlantConfigError, match="problem"):
        parse_plant_config(raw)


def test_fuel_colder_than_moderator_is_reported() -> None:
    raw = _raw()
    raw["core_thermal"]["average_fuel_temperature_full_power_K"] = 570.0  # > T_cold, < T_m0
    cfg = parse_plant_config(raw)
    with pytest.raises(PlantConfigError, match="average moderator"):
        _ = cfg.fuel_to_moderator_resistance_K_W


def test_file_errors(tmp_path: Path) -> None:
    with pytest.raises(PlantConfigError, match="Cannot read"):
        load_plant_config(tmp_path / "missing.toml")
    bad = tmp_path / "bad.toml"
    bad.write_text("this is = = not toml", encoding="utf-8")
    with pytest.raises(PlantConfigError, match="Invalid TOML"):
        load_plant_config(bad)
