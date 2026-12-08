"""Guided tour: timeline, frame count and captions from live values."""

from __future__ import annotations

import pytest

from radtherm.plant.config import PlantConfig
from radtherm.plant.state import PlantState
from radtherm.plant3d.info import pickable_keys
from radtherm.plant3d.layout import CAMERAS
from radtherm.plant3d.tour import (
    DEFAULT_TOUR,
    TourStop,
    TourTimeline,
    caption,
    caption_values,
    ease,
)


def test_stops_name_real_zones_and_parts(plant_cfg: PlantConfig) -> None:
    keys = set(pickable_keys(plant_cfg))
    for stop in DEFAULT_TOUR:
        assert stop.zone in CAMERAS
        assert stop.key is None or stop.key in keys


def test_captions_are_filled_from_the_state(
    plant_state: PlantState, tripped_state: PlantState
) -> None:
    v = caption_values(plant_state)
    assert v["power_pct"] == pytest.approx(100.0 * plant_state.power_fraction)
    assert v["t_in_C"] == pytest.approx(plant_state.core_inlet_K - 273.15)
    assert v["pressure_MPa"] == pytest.approx(plant_state.pressurizer.pressure_Pa / 1e6)
    assert v["status"] == "at power"
    for stop in DEFAULT_TOUR:
        text = caption(stop, plant_state)
        assert "{" not in text and text.endswith(".")
    first = caption(DEFAULT_TOUR[0], plant_state)
    assert f"{v['electric_MW']:.0f} MW of electricity" in first
    assert "tripped" in caption(DEFAULT_TOUR[0], tripped_state)
    assert caption(DEFAULT_TOUR[0], tripped_state) != first


def test_timeline_phases_and_duration() -> None:
    stops = (
        TourStop("site", None, 5.0, 2.0, "a."),  # first travel is skipped
        TourStop("containment", None, 1.0, 3.0, "b."),
    )
    tl = TourTimeline(stops)
    assert tl.duration_s == pytest.approx(6.0)
    assert tl.at(-1.0) == tl.at(0.0)
    p = tl.at(1.0)
    assert (p.index, p.phase, p.fraction) == (0, "dwell", pytest.approx(0.5))
    p = tl.at(2.5)
    assert (p.index, p.phase, p.fraction) == (1, "travel", pytest.approx(0.5))
    p = tl.at(4.5)
    assert (p.index, p.phase, p.fraction) == (1, "dwell", pytest.approx(0.5))
    p = tl.at(99.0)
    assert (p.index, p.phase, p.fraction) == (1, "dwell", 1.0)
    assert tl.start_of(1) == pytest.approx(2.0)


def test_frame_count_is_duration_times_fps() -> None:
    tl = TourTimeline()
    for fps in (10.0, 24.0, 30.0):
        assert tl.frame_count(fps) == round(tl.duration_s * fps)
        times = tl.frame_times(fps)
        assert len(times) == tl.frame_count(fps) and times[1] == pytest.approx(1 / fps)
    with pytest.raises(ValueError):
        tl.frame_count(0.0)


def test_bad_tours_are_rejected() -> None:
    with pytest.raises(ValueError):
        TourTimeline(())
    with pytest.raises(ValueError):
        TourStop("site", None, 0.0, 0.0, "x")
    with pytest.raises(ValueError):
        TourStop("site", None, -1.0, 1.0, "x")


def test_ease_is_smooth_and_clamped() -> None:
    assert ease(-1.0) == 0.0 and ease(0.0) == 0.0
    assert ease(0.5) == pytest.approx(0.5) and ease(1.0) == pytest.approx(1.0)
    assert ease(2.0) == pytest.approx(1.0)


def test_tour_camera_is_continuous() -> None:
    import math

    from radtherm.plant3d.navigation import Pose
    from radtherm.plant3d.tour import DWELL_ORBIT_DEG, drift, tour_pose

    tl = TourTimeline()
    poses = [Pose((10.0 * i, -50.0, 20.0), (10.0 * i, 0.0, 5.0)) for i in range(len(tl.stops))]
    step = 0.05
    last = tour_pose(tl, poses, 0.0)[1]
    assert last == poses[0]
    t = step
    while t <= tl.duration_s:
        _, pose = tour_pose(tl, poses, t)
        assert math.dist(pose.pos, last.pos) < 2.5, t  # no jumps between frames
        last = pose
        t += step
    i, end = tour_pose(tl, poses, tl.duration_s)
    assert i == len(poses) - 1 and end == drift(poses[-1], 1.0)
    turned = drift(poses[0], 1.0)
    r0 = math.dist(poses[0].pos[:2], poses[0].target[:2])
    assert math.dist(turned.pos[:2], turned.target[:2]) == pytest.approx(r0)
    v0 = [poses[0].pos[k] - poses[0].target[k] for k in range(2)]
    v1 = [turned.pos[k] - turned.target[k] for k in range(2)]
    angle = math.degrees(math.atan2(v1[1], v1[0]) - math.atan2(v0[1], v0[0]))
    assert angle == pytest.approx(DWELL_ORBIT_DEG)
    with pytest.raises(ValueError):
        tour_pose(tl, poses[:-1], 0.0)
