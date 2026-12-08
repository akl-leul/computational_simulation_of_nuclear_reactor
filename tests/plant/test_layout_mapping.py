"""Plant 3D layout (core map, rod clusters, loops, cameras) and the state → visual mapping."""

from __future__ import annotations

import dataclasses
import math

import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d import layout, mapping
from radtherm.plant3d.mapping import VisualState, interpolate, visual_state

ASSEMBLIES = 193
CLUSTERS = 53
LOOPS = 4


# --------------------------------------------------------------------------- layout
def test_core_map_has_193_assemblies_with_8_fold_symmetry() -> None:
    core = layout.assembly_positions()
    assert len(core) == ASSEMBLIES == sum(layout.CORE_ROW_WIDTHS)
    s = set(core)
    assert len(s) == ASSEMBLIES and (0, 0) in s
    for i, j in core:
        for p in ((-i, j), (i, -j), (j, i), (-j, -i)):
            assert p in s


def test_clusters_are_53_symmetric_and_inside_the_core() -> None:
    clusters = layout.cluster_positions()
    assert len(clusters) == CLUSTERS == len(set(clusters))
    core = set(layout.assembly_positions())
    assert set(clusters) <= core
    for i, j in clusters:
        assert (j, i) in clusters and (-i, -j) in clusters


def test_banks_take_whole_symmetric_orbits() -> None:
    names = ("SA", "SB", "A", "B", "C", "D")
    banks = layout.bank_of_cluster(names)
    assert set(banks) == set(layout.cluster_positions())
    assert banks[(0, 0)] == names[-1], "the centre belongs to the lead control bank"
    for (i, j), bank in banks.items():
        assert banks[(j, i)] == bank and banks[(-i, j)] == bank
    assert set(banks.values()) == set(names)


def test_radial_shape_has_mean_one_and_peaks_in_the_centre() -> None:
    shape = layout.radial_power_shape()
    core = layout.assembly_positions()
    assert len(shape) == ASSEMBLIES
    assert sum(shape) / len(shape) == pytest.approx(1.0, abs=1e-12)
    centre = shape[core.index((0, 0))]
    assert centre == pytest.approx(max(shape))
    assert 1.2 < centre < 1.6, "illustrative J0 peaking"
    assert min(shape) > 0.0


def test_assembly_xy_uses_the_pitch() -> None:
    x, y = layout.assembly_xy((2, -3))
    assert x == pytest.approx(2 * layout.ASSEMBLY_PITCH)
    assert y == pytest.approx(-3 * layout.ASSEMBLY_PITCH)


def test_loop_placements_are_rotated_copies() -> None:
    places = layout.loop_placements(LOOPS)
    assert len(places) == 3 * LOOPS
    names = {p.name for p in places}
    assert {f"sg{k}" for k in range(1, LOOPS + 1)} <= names
    sgs = [p for p in places if p.asset == "steam_generator"]
    radii = {round(math.hypot(p.pos[0], p.pos[1]), 9) for p in sgs}
    assert len(radii) == 1, "every SG at the same distance from the vessel"
    for k, sg in enumerate(sgs):
        assert sg.heading_deg == pytest.approx(layout.loop_angle_deg(k))
        angle = math.degrees(math.atan2(sg.pos[1], sg.pos[0])) % 360.0
        assert angle == pytest.approx(layout.loop_angle_deg(k) % 360.0)


def test_site_and_cameras() -> None:
    site = layout.site_placements()
    named = [p.name for p in site]
    assert len(named) == len(set(named)), "placement names are unique"
    assert "containment" in named and "turbine_hall" in named
    assert set(layout.CAMERAS) == set(layout.ZONES)
    for preset in layout.CAMERAS.values():
        assert preset.pos != preset.target


# --------------------------------------------------------------------------- mapping
def test_temperature_colour_is_clamped_and_monotone_in_red() -> None:
    lo, hi = mapping.LEG_COLOUR_RANGE_K
    assert mapping.temperature_rgb(lo - 50.0, lo, hi) == mapping.COLOUR_STOPS[0]
    assert mapping.temperature_rgb(hi + 50.0, lo, hi) == pytest.approx(mapping.COLOUR_STOPS[-1])
    cold, hot = mapping.temperature_rgb(lo, lo, hi), mapping.temperature_rgb(hi, lo, hi)
    assert cold[2] > cold[0] and hot[0] > hot[2], "blue when cold, red when hot"


def test_glow_scale_is_clamped() -> None:
    assert mapping.glow_scale(0.0) == (1.0, 1.0, 1.0, 1.0)
    assert mapping.glow_scale(-1.0) == mapping.glow_scale(0.0)
    assert mapping.glow_scale(99.0) == mapping.glow_scale(mapping.GLOW_MAX)


def test_visual_state_reports_the_state_values(
    plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    vis = visual_state(plant_state, plant_cfg)
    rcs, sec = plant_state.rcs, plant_state.secondary
    assert vis.time_s == plant_state.time_s
    assert len(vis.leg_rgb) == len(vis.leg_temperature_K) == LOOPS
    for k in range(LOOPS):
        hot, cross, cold, steam = vis.leg_temperature_K[k]
        assert hot == rcs.hot_leg_K[k] and cross == rcs.sg_outlet_K[k]
        assert cold == rcs.cold_leg_K[k] and steam == sec.steam_temperature_K[k]
        assert hot > cold
        area = math.pi * mapping.LEG_RADIUS_M["hot_leg"] ** 2
        expected = rcs.loop_flow_kg_s[k] / (mapping.VISUAL_COOLANT_DENSITY * area)
        assert vis.particle_speed_m_s[k][0] == pytest.approx(expected, rel=1e-12)
        assert vis.pump_rev_s[k] == pytest.approx(rcs.pump_speed[k] * mapping.RCP_REV_S)
    assert vis.turbine_rev_s == pytest.approx(sec.turbine_speed * mapping.TURBINE_REV_S)
    assert vis.rod_insertion == plant_state.rod_insertion
    assert vis.power_fraction == plant_state.power_fraction
    assert vis.pressurizer_level == plant_state.pressurizer.level_fraction
    assert vis.sg_level == sec.level_fraction
    assert len(vis.assembly_glow) == ASSEMBLIES
    shape = layout.radial_power_shape()
    assert vis.assembly_glow[0] == pytest.approx(shape[0] * plant_state.power_fraction)
    assert 0.5 < vis.plume < 1.5 and not vis.tripped


def test_tripped_state_dims_the_core_and_lights_the_beacon(
    plant_cfg: PlantConfig, plant_state: PlantState, tripped_state: PlantState
) -> None:
    full = visual_state(plant_state, plant_cfg)
    trip = visual_state(tripped_state, plant_cfg)
    assert trip.tripped and trip.beacon
    assert max(trip.assembly_glow) < 0.2 * max(full.assembly_glow)
    assert all(r > 0.9 for r in trip.rod_insertion)
    assert trip.turbine_rev_s <= full.turbine_rev_s


def test_interpolate_blends_numbers_and_switches_flags(
    plant_cfg: PlantConfig, plant_state: PlantState, tripped_state: PlantState
) -> None:
    a = visual_state(plant_state, plant_cfg)
    b = visual_state(tripped_state, plant_cfg)
    assert interpolate(a, b, 0.0) == a
    assert interpolate(a, b, 1.0) == b
    assert interpolate(a, b, -3.0) == a and interpolate(a, b, 7.0) == b
    mid = interpolate(a, b, 0.25)
    assert mid.time_s == pytest.approx(a.time_s + 0.25 * (b.time_s - a.time_s))
    assert mid.power_fraction == pytest.approx(
        a.power_fraction + 0.25 * (b.power_fraction - a.power_fraction)
    )
    assert mid.tripped == a.tripped and interpolate(a, b, 0.75).tripped == b.tripped
    for f in dataclasses.fields(VisualState):
        assert type(getattr(mid, f.name)) is type(getattr(a, f.name)), f.name
