"""M9 in the 3D view: the control-room zone, the tour and its MP4 export (``gpu`` marker)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from radtherm.plant.state import PlantState
from radtherm.plant3d.layout import TELEPORTS, walk_world
from radtherm.plant3d.mapping import visual_state, wall_display_text
from radtherm.plant3d.tour import DEFAULT_TOUR, TourStop, TourTimeline, caption
from radtherm.services.plant_service import PlantView3D

pytestmark = pytest.mark.gpu

SIZE = (320, 200)
FPS = 10


@pytest.fixture
def view(require_panda: None, plant_work_dir: Path) -> PlantView3D:
    v = PlantView3D()
    v.open("offscreen", SIZE, work_dir=plant_work_dir)
    yield v  # type: ignore[misc]
    v.close()


def test_wall_display_text_follows_the_state(
    plant_state: PlantState, tripped_state: PlantState, plant_cfg: object
) -> None:
    text = wall_display_text(visual_state(plant_state, plant_cfg))  # type: ignore[arg-type]
    assert f"{100.0 * plant_state.power_fraction:6.1f} %" in text and "AT POWER" in text
    tripped = wall_display_text(visual_state(tripped_state, plant_cfg))  # type: ignore[arg-type]
    assert "REACTOR TRIPPED" in tripped and len(tripped.splitlines()) == 4


def test_control_room_walk_world_and_teleports() -> None:
    world = walk_world("control_room")
    x, y, z = world.start
    assert z > 0.0 and world.floor_at(x, y, z) == pytest.approx(z)  # on the room floor
    assert not world.blocked(x, y, z)  # the start is free
    assert world.boxes and {b.name for b in world.boxes} >= {"console", "supervisor desk"}
    assert {"Main control room", "Control room floor (walk)"} <= set(TELEPORTS)


def test_control_room_zone_shows_the_live_wall(
    view: PlantView3D, plant_state: PlantState, tripped_state: PlantState
) -> None:
    assert view.world is not None
    view.set_zone("site")
    view.update(plant_state)
    assert not view.world.nodes["auxiliary_building"].isHidden()
    view.set_zone("control_room")
    assert view.world.nodes["auxiliary_building"].isHidden()
    assert view.world.applied.wall_text == wall_display_text(view.visual)  # type: ignore[arg-type]
    view.update(tripped_state)
    assert "TRIPPED" in view.world.wall_text.getText()
    for _ in range(4):
        view.step()
    assert view.frame_rgb().std() > 5.0
    view.teleport("Control room floor (walk)")
    assert view.zone == "control_room" and view.nav_mode == "walk"


def test_tour_shows_each_stop_with_its_caption(view: PlantView3D, plant_state: PlantState) -> None:
    tl = TourTimeline()
    view.update(plant_state)
    poses = view.tour_poses(tl)
    assert len(poses) == len(DEFAULT_TOUR)
    for i, stop in enumerate(tl.stops):
        t = tl.start_of(i) + (stop.travel_s if i else 0.0) + 0.5 * stop.dwell_s
        text = view.show_tour(tl, poses, t)
        assert view.zone == stop.zone and text == caption(stop, plant_state)
        assert view.interaction is not None and view.interaction.caption == text
    view.end_tour()
    assert view.interaction.caption == "" and view.interaction.caption_node is None


def test_tour_mp4_has_duration_times_fps_frames(
    view: PlantView3D, plant_state: PlantState, tmp_path: Path
) -> None:
    import imageio.v2 as imageio

    tl = TourTimeline(
        (
            TourStop("site", None, 0.0, 0.6, "Site at {power_pct:.0f} % power."),
            TourStop("containment", "vessel", 0.6, 0.8, "Core inlet {t_in_C:.0f} °C."),
        )
    )
    view.set_zone("vessel")
    before = view.save_view()
    seen: list[tuple[int, int]] = []
    out = tmp_path / "tour.mp4"
    frames = view.export_tour(
        out, lambda _t: plant_state, fps=FPS, timeline=tl, progress=lambda i, n: seen.append((i, n))
    )
    assert frames == tl.frame_count(FPS) == round(tl.duration_s * FPS)
    assert seen[-1] == (frames, frames)
    reader = imageio.get_reader(str(out))
    assert reader.count_frames() == frames
    first = np.asarray(reader.get_data(0))
    reader.close()
    assert first.shape[:2] == (SIZE[1], SIZE[0]) and first.std() > 5.0
    assert view.save_view() == before  # the user's view is restored
    assert view.interaction is not None and view.interaction.caption == ""
