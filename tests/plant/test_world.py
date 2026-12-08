"""The plant world built windowless: scene contents, zones and how a visual state is applied."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d import layout
from radtherm.plant3d.mapping import glow_scale, visual_state

pytest.importorskip("panda3d")

from radtherm.plant3d import world as w

ASSEMBLIES = 193
CLUSTERS = 53
LOOPS = 4


@pytest.fixture(scope="module")
def plant_world(plant_work_dir: Path, plant_cfg: PlantConfig) -> Any:
    from direct.showbase.Loader import Loader
    from panda3d.core import NodePath

    world = w.PlantWorld(
        Loader(None),
        NodePath("render"),
        plant_work_dir / "assets",
        tuple(b.name for b in plant_cfg.rod_banks),
        plant_cfg.loops,
    )
    world.add_lights()
    yield world
    world.destroy()


def test_world_has_every_part(plant_world: Any) -> None:
    c = plant_world.counts
    assert c["fuel_assembly"] == ASSEMBLIES
    assert c["rcca"] == CLUSTERS and c["crdm"] == CLUSTERS
    assert c["steam_generator"] == c["rcp"] == c["piping"] == LOOPS
    assert c["cooling_tower"] == len(plant_world.plumes) == 2
    for name in ("containment", "vessel", "pressurizer", "turbine", "turbine_hall"):
        assert name in plant_world.nodes
    assert c["particle"] == sum(len(p.holders) for p in plant_world.particles)
    assert len(plant_world.particles) == LOOPS * 4


def test_zones_toggle_cutaways_head_and_hall(plant_world: Any) -> None:
    for zone in layout.ZONES:
        preset = plant_world.set_zone(zone)
        assert preset == layout.CAMERAS[zone]
        head_z = plant_world.head_holder().getZ()
        assert head_z == pytest.approx(w.HEAD_LIFT_M if zone in ("vessel", "assembly") else 0.0)
        assert plant_world.nodes["turbine_hall"].isHidden() == (zone == "turbine_hall")
        shells = plant_world._parts(plant_world.nodes["containment"], "shell")
        assert shells and all(s.isHidden() == (zone in w.INSIDE_ZONES) for s in shells)
    plant_world.set_zone("site")


def test_apply_maps_the_state(
    plant_world: Any, plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    vis = visual_state(plant_state, plant_cfg)
    plant_world.apply(vis, 0.0)
    a = plant_world.applied
    for k in range(LOOPS):
        assert a.leg_rgb[(k, "hot_leg")] == vis.leg_rgb[k][0]
        assert a.leg_rgb[(k, "cold_leg")] == vis.leg_rgb[k][2]
        piping = plant_world.nodes[f"loop{k + 1}_piping"]
        hot = plant_world._parts(piping, "hot_leg")[0].getColorScale()
        assert tuple(hot)[:3] == pytest.approx(vis.leg_rgb[k][0], abs=1 / 256)  # stored 8-bit
    assert a.glow == [glow_scale(g) for g in vis.assembly_glow]
    lo, hi = w.PZR_LEVEL_Z
    assert a.pzr_water_z == pytest.approx(lo + vis.pressurizer_level * (hi - lo))
    assert plant_world.pzr_water.getZ() == pytest.approx(a.pzr_water_z)
    withdrawn = w.CORE_BOTTOM_Z + w.CLUSTER_TOP_GAP_M
    for off, (_, bank) in plant_world.clusters.items():
        insertion = vis.rod_insertion[bank]
        assert a.cluster_z[off] == pytest.approx(withdrawn + (1 - insertion) * w.ACTIVE_H)
    assert all(not p.isHidden() for p in plant_world.plumes)
    assert not a.beacon_lit


def test_apply_animates_with_plant_time(
    plant_world: Any, plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    vis = visual_state(plant_state, plant_cfg)
    plant_world.apply(vis, 0.0)
    before = list(plant_world.applied.pump_heading_deg)
    roll = plant_world.applied.turbine_roll_deg
    first = plant_world.particles[0]
    pos0 = first.holders[0].getPos()
    dt = 0.01
    plant_world.apply(vis, dt)
    after = plant_world.applied.pump_heading_deg
    for k in range(LOOPS):
        expected = (before[k] + 360.0 * vis.pump_rev_s[k] * dt) % 360.0
        assert after[k] == pytest.approx(expected)
    turned = (roll + 360.0 * vis.turbine_rev_s * dt) % 360.0
    assert plant_world.applied.turbine_roll_deg == pytest.approx(turned)
    assert (first.holders[0].getPos() - pos0).length() > 0.0, "particles move with the flow"


def test_trip_hides_nothing_but_lights_the_beacon(
    plant_world: Any, plant_cfg: PlantConfig, tripped_state: PlantState
) -> None:
    vis = visual_state(tripped_state, plant_cfg)
    plant_world._beacon_phase = 0.0
    plant_world.apply(vis, 0.0)
    assert plant_world.applied.beacon_lit
    assert all(not b.isHidden() for b in plant_world.beacons)
    plant_world.apply(vis, w.BEACON_DUTY / w.BEACON_HZ)  # second half of the flash period
    assert not plant_world.applied.beacon_lit
    assert all(b.isHidden() for b in plant_world.beacons)
    # inserted rods sit low in the core
    assert max(plant_world.applied.cluster_z.values()) < w.CORE_BOTTOM_Z + 0.2 * w.ACTIVE_H


def test_plume_is_hidden_without_condenser_heat(
    plant_world: Any, plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    import dataclasses

    vis = dataclasses.replace(visual_state(plant_state, plant_cfg), plume=0.0)
    plant_world.apply(vis, 0.0)
    assert all(p.isHidden() for p in plant_world.plumes)


def test_path_point_wraps_along_the_polyline() -> None:
    import numpy as np

    pts = np.array([[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [2.0, 3.0, 0.0]])
    cum = np.array([0.0, 2.0, 5.0])
    assert w.path_point(pts, cum, 1.0).tolist() == [1.0, 0.0, 0.0]
    assert w.path_point(pts, cum, 3.5).tolist() == [2.0, 1.5, 0.0]
    assert w.path_point(pts, cum, 6.0).tolist() == [1.0, 0.0, 0.0]
