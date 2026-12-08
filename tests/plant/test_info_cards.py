"""M8 checkpoint: every pickable has a card and card values equal the plant state."""

from __future__ import annotations

import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d.info import (
    PCM,
    SYSTEMS,
    CardValue,
    ValueHistory,
    info_card,
    key_of_node,
    pickable,
    pickable_keys,
    system_keys,
)
from radtherm.plant3d.layout import assembly_positions, loop_placements, site_placements
from radtherm.plant3d.mapping import visual_state


def _values(card_values: tuple[CardValue, ...]) -> dict[str, float | bool]:
    return {v.key: v.value for v in card_values}


def test_every_pickable_has_a_card(plant_cfg: PlantConfig, plant_state: PlantState) -> None:
    vis = visual_state(plant_state, plant_cfg)
    keys = pickable_keys(plant_cfg)
    assert len(keys) == len(set(keys))
    for key in keys:
        card = info_card(key, plant_state, plant_cfg, vis)
        assert card.title and card.key == key
        sentences = [s for s in card.text.split(". ") if s.strip()]
        assert 2 <= len(sentences) <= 3, key
        assert card.system in SYSTEMS
        assert len({v.key for v in card.values}) == len(card.values), key


def test_named_scene_nodes_map_to_pickables(plant_cfg: PlantConfig) -> None:
    keys = set(pickable_keys(plant_cfg))
    names = [p.name for p in site_placements() + loop_placements(plant_cfg.loops)]
    skipped = {"terrain"} | {n for n in names if n.startswith(("pylon", "span"))}
    for name in names:
        if name in skipped:
            assert key_of_node(name) is None
        else:
            assert key_of_node(name) in keys, name
    assert key_of_node("vessel") == "vessel"
    assert key_of_node("assembly0") == "assembly0"
    bank = plant_cfg.rod_banks[0].name
    assert key_of_node(f"rcca_{bank}_-2_3") == f"bank:{bank}"
    assert key_of_node("particles") is None


def test_unknown_key_is_rejected(plant_cfg: PlantConfig, plant_state: PlantState) -> None:
    with pytest.raises(KeyError):
        pickable("sg99", plant_cfg)
    with pytest.raises(KeyError):
        info_card("terrain", plant_state, plant_cfg)


def test_core_and_primary_values_equal_state(
    plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    s = plant_state
    v = _values(info_card("vessel", s, plant_cfg).values)
    assert v["core.power"] == s.thermal_power_W
    assert v["core.n"] == s.n
    assert v["core.reactivity"] == pytest.approx(s.reactivity_pcm, abs=1e-9)
    assert v["core.inlet"] == s.core_inlet_K
    assert v["core.outlet"] == s.rcs.upper_plenum_K
    assert v["core.fuel"] == s.fuel_K
    assert v["core.flow"] == s.core_flow_kg_s
    assert v["core.tripped"] is s.tripped
    p = _values(info_card("pressurizer", s, plant_cfg).values)
    assert p["pzr.pressure"] == s.pressurizer.pressure_Pa
    assert p["pzr.level"] == s.pressurizer.level_fraction
    assert p["pzr.heater"] == s.pressurizer.heater_W
    for k in range(plant_cfg.loops):
        n = k + 1
        sg = _values(info_card(f"sg{n}", s, plant_cfg).values)
        assert sg[f"sg{n}.pressure"] == s.secondary.steam_pressure_Pa[k]
        assert sg[f"sg{n}.level"] == s.secondary.level_fraction[k]
        assert sg[f"sg{n}.heat"] == s.rcs.sg_heat_W[k]
        assert sg[f"sg{n}.feed"] == s.secondary.feed_flow_kg_s[k]
        rcp = _values(info_card(f"rcp{n}", s, plant_cfg).values)
        assert rcp[f"rcp{n}.speed"] == s.rcs.pump_speed[k]
        assert rcp[f"rcp{n}.running"] is s.rcs.pump_running[k]
        loop = _values(info_card(f"loop{n}_piping", s, plant_cfg).values)
        assert loop[f"loop{n}.hot"] == s.rcs.hot_leg_K[k]
        assert loop[f"loop{n}.cold"] == s.rcs.cold_leg_K[k]
        assert loop[f"loop{n}.flow"] == s.rcs.loop_flow_kg_s[k]


def test_secondary_and_bank_values_equal_state(
    plant_cfg: PlantConfig, tripped_state: PlantState
) -> None:
    s = tripped_state
    tg = _values(info_card("turbine", s, plant_cfg).values)
    assert tg["tg.electric"] == s.secondary.electric_W
    assert tg["tg.input"] == s.secondary.turbine_input_W
    assert tg["tg.tripped"] is s.secondary.turbine_tripped
    assert _values(info_card("transformer", s, plant_cfg).values) == {
        "tg.electric": s.secondary.electric_W
    }
    feed = _values(info_card("fw_pump1", s, plant_cfg).values)
    assert feed["feed.total"] == pytest.approx(sum(s.secondary.feed_flow_kg_s))
    tower = _values(info_card("cooling_tower2", s, plant_cfg).values)
    assert tower["condenser.heat"] == s.secondary.condenser_W
    assert _values(info_card("vessel", s, plant_cfg).values)["core.tripped"] is True
    for i, bank in enumerate(plant_cfg.rod_banks):
        b = _values(info_card(f"bank:{bank.name}", s, plant_cfg).values)
        assert b[f"bank.{bank.name}.insertion"] == s.rod_insertion[i]
        assert b[f"bank.{bank.name}.target"] == s.rod_target[i]
        assert b[f"bank.{bank.name}.worth"] == bank.worth_pcm
        assert b["core.rho_rods"] == pytest.approx(s.rho_rods / PCM)


def test_assembly_power_is_flagged_illustrative(
    plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    vis = visual_state(plant_state, plant_cfg)
    last = len(assembly_positions()) - 1
    card = info_card(f"assembly{last}", plant_state, plant_cfg, vis)
    assert card.illustrative
    power = card.values[0]
    assert power.illustrative and power.value == vis.assembly_glow[last]
    assert not any(v.illustrative for v in card.values[1:])
    assert not info_card(f"assembly{last}", plant_state, plant_cfg).illustrative
    assert not info_card("vessel", plant_state, plant_cfg, vis).illustrative


def test_buildings_without_a_model_have_no_values(
    plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    for key in ("containment", "auxiliary_building", "fuel_building"):
        assert info_card(key, plant_state, plant_cfg).values == ()


def test_system_keys_partition_the_pickables(plant_cfg: PlantConfig) -> None:
    groups = [set(system_keys(s, plant_cfg)) for s in SYSTEMS]
    assert set().union(*groups) == set(pickable_keys(plant_cfg))
    assert sum(len(g) for g in groups) == len(pickable_keys(plant_cfg))
    assert {"sg1", "rcp1", "pressurizer"} <= set(system_keys("primary", plant_cfg)) | set(
        system_keys("secondary", plant_cfg)
    )
    assert "vessel" in system_keys("core", plant_cfg)


def test_value_history_keeps_recent_numeric_values() -> None:
    hist = ValueHistory(points=3)
    for t in range(5):
        hist.add(float(t), (CardValue("a", "A", float(t)), CardValue("f", "F", True)))
    hist.add(4.0, (CardValue("a", "A", 99.0),))  # same time: ignored
    assert hist.series("a") == (2.0, 3.0, 4.0)
    assert hist.series("f") == ()
    hist.clear()
    assert hist.series("a") == ()
    with pytest.raises(ValueError):
        ValueHistory(points=1)


def test_zone_labels_are_pickables(plant_cfg: PlantConfig) -> None:
    from radtherm.plant3d.info import zone_label_keys

    keys = set(pickable_keys(plant_cfg))
    for zone in ("site", "containment", "vessel", "assembly", "turbine_hall"):
        labels = zone_label_keys(zone, plant_cfg)
        assert labels and set(labels) <= keys, zone
    assert zone_label_keys("nowhere", plant_cfg) == ()
