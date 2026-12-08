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


def test_view_cards_equal_the_shown_state(
    view: PlantView3D, plant_cfg: PlantConfig, plant_state: PlantState
) -> None:
    from radtherm.plant3d.info import info_card
    from radtherm.plant3d.mapping import visual_state
    from radtherm.utils.exceptions import PlantRuntimeError

    with pytest.raises(PlantRuntimeError):
        view.card("vessel")  # nothing shown yet
    view.update(plant_state)
    vis = visual_state(plant_state, plant_cfg)
    for key in pickable_keys(plant_cfg):
        assert view.card(key) == info_card(key, plant_state, plant_cfg, vis), key
    card = view.select("sg1")
    assert card is not None and card.key == "sg1"
    view.update(plant_state)  # same time: no new sparkline point
    assert all(len(v) == 1 for v in view.card_history().values())
    assert view.select(None) is None and view.card_history() == {}


def test_view_tools_focus_xray_cutaway_labels_highlight(
    view: PlantView3D, plant_state: PlantState
) -> None:
    from radtherm.services.plant_service import SYSTEMS

    view.update(plant_state)
    view.set_zone("containment")
    assert view.show_labels(True) > 0
    assert view.interaction is not None and view.interaction.overlay is not None
    view.step()
    assert view.show_labels(False) == 0 and view.interaction.overlay is None
    pose = view.focus("pressurizer", animate=False)
    assert pose is not None and view.camera_pose() == pose
    view.set_nav_mode("walk")
    assert view.focus("sg1") is not None and view.nav_mode == "orbit"
    assert view.has_cutaway("sg1") and view.set_cutaway("sg1", True) and view.is_cut("sg1")
    view.set_zone("site")  # the zone change (which closes SGs) keeps the user's cutaway
    assert view.world is not None
    sg1 = view.interaction.nodes_of("sg1")[0]
    assert all(n.isHidden() for n in view.world._parts(sg1, "shell"))
    assert view.is_cut("sg1")
    view.set_xray(True)
    assert view.xray
    for system in SYSTEMS:
        assert view.highlight_system(system)
    assert view.highlight_system(None) == ()
    with pytest.raises(ValueError):
        view.highlight_system("plumbing")
    assert view.take_pointer() == (None, None)  # off-screen: Qt collects the pointer
    view.hover("rcp1")
    view.close()
    assert view.interaction is None and not view.xray and not view.has_cutaway("sg1")
    view.hover(None)  # no-op when closed


def test_callout_overlay_is_in_window_pixels(view: PlantView3D) -> None:
    from radtherm.plant3d.callouts import Callout

    ix = _ix(view)
    w, h = SIZE
    c = Callout(
        "vessel", "Vessel", w - 90.0, h - 30.0, 80.0, 20.0, ((w - 90.0, h - 20.0), (5.0, 5.0))
    )
    ix.draw_callouts([c])
    assert ix.overlay is not None
    lo, hi = ix.overlay.getTightBounds(view._engine.base.render2d)  # type: ignore[union-attr]
    assert lo[0] >= -1.0 - 1e-6 and hi[0] <= 1.0 + 1e-6  # the right-hand label is inside
    assert lo[2] >= -1.0 - 1e-6 and hi[2] <= 1.0 + 1e-6
    ix.destroy()
    assert ix.overlay is None
