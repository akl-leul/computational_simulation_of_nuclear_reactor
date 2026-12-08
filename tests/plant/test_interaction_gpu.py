"""M8 interaction on the real world, off-screen (``gpu`` marker)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d.callouts import layout_callouts
from radtherm.plant3d.info import pickable_keys
from radtherm.plant3d.interaction import SELECT_TINT, XRAY_ALPHA, Interaction
from radtherm.services.plant_service import PlantView3D

pytestmark = pytest.mark.gpu

SIZE = (320, 200)
COLOUR_SCALE_STEP = 1.0 / 256.0  # Panda stores colour scales quantized


@pytest.fixture
def view(require_panda: None, plant_work_dir: Path) -> PlantView3D:
    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=plant_work_dir)
    yield v  # type: ignore[misc]
    v.close()


def _ix(view: PlantView3D) -> Interaction:
    assert view.world is not None and view._engine is not None
    return Interaction(view.world, view._engine.base)


def test_every_pickable_has_scene_nodes(view: PlantView3D, plant_cfg: PlantConfig) -> None:
    ix = _ix(view)
    for key in pickable_keys(plant_cfg):
        assert ix.nodes_of(key), key
        assert ix.bounds(key) is not None, key
    ix.destroy()


def test_pick_through_the_screen_centre_finds_the_framed_part(view: PlantView3D) -> None:
    ix = _ix(view)
    for key, zone in (("containment", "site"), ("vessel", "containment")):
        view.set_zone(zone)  # type: ignore[arg-type]
        pose = ix.focus_pose(key, view.camera_pose())
        assert pose is not None
        view.nav.jump_to(pose)  # type: ignore[union-attr]
        view.step()
        view._show_pose(view.nav.pose)  # type: ignore[union-attr]
        assert ix.pick(0.0, 0.0) == key, zone
    view.set_zone("site")
    view._show_pose(view.camera_pose())
    assert ix.pick(0.0, 0.99) is None  # the site overview has sky along its top edge
    ix.destroy()


def test_xray_lets_the_pick_through_the_shell(view: PlantView3D) -> None:
    ix = _ix(view)
    view.set_zone("containment")
    pose = ix.focus_pose("sg1", view.camera_pose())
    assert pose is not None
    view.nav.jump_to(pose)  # type: ignore[union-attr]
    view._show_pose(view.nav.pose)  # type: ignore[union-attr]
    assert ix.pick(0.0, 0.0) == "sg1"
    ix.set_xray(True)
    assert ix.pick(0.0, 0.0) != "sg1"
    node = ix.nodes_of("sg1")[0]
    assert node.getColorScale()[3] == pytest.approx(XRAY_ALPHA, abs=COLOUR_SCALE_STEP)
    ix.set_xray(False)
    alpha = node.getColorScale()[3] if node.hasColorScale() else 1.0
    assert alpha == pytest.approx(1.0, abs=COLOUR_SCALE_STEP)
    ix.destroy()


def test_select_hover_and_clear_tints(view: PlantView3D, plant_cfg: PlantConfig) -> None:
    ix = _ix(view)
    bank = f"bank:{plant_cfg.rod_banks[0].name}"
    ix.select([bank, "sg1"])
    for n in ix.nodes_of(bank) + ix.nodes_of("sg1"):
        assert tuple(n.getColorScale()) == pytest.approx(SELECT_TINT, abs=COLOUR_SCALE_STEP)
    ix.hover("rcp1")
    assert ix.nodes_of("rcp1")[0].hasColorScale()
    ix.hover(None)
    ix.select(())
    for n in ix.nodes_of(bank) + ix.nodes_of("sg1") + ix.nodes_of("rcp1"):
        assert not n.hasColorScale()
    ix.destroy()


def test_cutaway_changes_the_picture(view: PlantView3D, plant_state: PlantState) -> None:
    ix = _ix(view)
    view.set_zone("containment")
    view.update(plant_state)
    pose = ix.focus_pose("pressurizer", view.camera_pose())
    assert pose is not None
    view.nav.jump_to(pose)  # type: ignore[union-attr]
    view._show_pose(pose)
    assert ix.set_cutaway("pressurizer", False)  # the containment zone opened it: close it
    for _ in range(3):
        view.step()
    whole = view.frame_rgb().astype(np.float64)
    assert ix.set_cutaway("pressurizer", True) and "pressurizer" in ix.cut
    for _ in range(3):
        view.step()
    cut = view.frame_rgb().astype(np.float64)
    assert np.abs(whole - cut).mean() > 1.0
    assert not ix.set_cutaway("transformer", True)
    ix.destroy()
    assert not ix.cut


def test_callout_anchors_lay_out_inside_the_frame(view: PlantView3D) -> None:
    ix = _ix(view)
    view.set_zone("containment")
    view.step()
    keys = ["vessel", "pressurizer", "sg1", "sg2", "rcp1"]
    anchors = ix.anchors(keys, {k: k.upper() for k in keys})
    assert {a.key for a in anchors} == set(keys)
    assert any(a.visible for a in anchors)
    out = layout_callouts(anchors, *SIZE, 80.0, 14.0)
    assert out and all(c.left >= 0 and c.top >= 0 for c in out)
    ix.destroy()
