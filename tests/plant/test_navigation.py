"""Camera navigation rules: orbit, fly, walk (collision, steps, bounds), transitions, levels."""

from __future__ import annotations

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.plant3d import layout
from radtherm.plant3d import navigation as nv
from radtherm.plant3d.assetlib import BUILDING_SIZES
from radtherm.plant3d.navigation import (
    Box,
    Cylinder,
    FlyNav,
    Navigator,
    NavInput,
    OrbitNav,
    Pose,
    Ring,
    Transition,
    WalkNav,
    WalkWorld,
)

FRAME_S = 1.0 / 60.0
OPEN = WalkWorld(bounds=(-50.0, -50.0, 50.0, 50.0))


def _run(nav: WalkNav | FlyNav | OrbitNav, inp: NavInput, seconds: float) -> Pose:
    pose = nav.pose()
    for _ in range(round(seconds / FRAME_S)):
        pose = nav.update(inp, FRAME_S)
    return pose


def _walker(world: WalkWorld, x: float = 0.0, y: float = 0.0, heading: float = 0.0) -> WalkNav:
    return WalkNav(world, np.array([x, y, 0.0]), heading)


# --------------------------------------------------------------------------- poses
@given(st.floats(-179.0, 179.0), st.floats(-80.0, 80.0))
@settings(max_examples=50)
def test_heading_pitch_inverts_forward(h: float, p: float) -> None:
    h2, p2 = nv.heading_pitch(nv.forward(h, p))
    assert h2 == pytest.approx(h, abs=1e-9) and p2 == pytest.approx(p, abs=1e-9)


def test_forward_follows_panda_convention() -> None:
    assert nv.forward(0.0, 0.0) == pytest.approx([0.0, 1.0, 0.0])
    assert nv.forward(90.0, 0.0) == pytest.approx([-1.0, 0.0, 0.0])
    assert nv.forward(0.0, 90.0) == pytest.approx([0.0, 0.0, 1.0], abs=1e-12)


# --------------------------------------------------------------------------- orbit / fly
def test_orbit_round_trips_a_pose_and_zoom_is_clamped() -> None:
    pose = Pose((10.0, -20.0, 15.0), (1.0, 2.0, 3.0))
    orbit = OrbitNav.from_pose(pose)
    back = orbit.pose()
    assert back.pos == pytest.approx(pose.pos) and back.target == pytest.approx(pose.target)
    orbit.update(NavInput(wheel=2.0), FRAME_S)
    assert orbit.distance_m == pytest.approx(pose.distance / nv.ZOOM_STEP**2)
    orbit.update(NavInput(wheel=500.0), FRAME_S)
    assert orbit.distance_m == nv.ORBIT_MIN_M
    orbit.update(NavInput(wheel=-500.0), FRAME_S)
    assert orbit.distance_m == nv.ORBIT_MAX_M


def test_orbit_rotate_keeps_the_target_and_pitch_is_limited() -> None:
    orbit = OrbitNav.from_pose(Pose((0.0, -30.0, 10.0), (0.0, 0.0, 0.0)))
    dist = orbit.distance_m
    pose = orbit.update(NavInput(dx=200.0, drag="rotate"), FRAME_S)
    assert pose.target == pytest.approx((0.0, 0.0, 0.0))
    assert pose.distance == pytest.approx(dist)
    orbit.update(NavInput(dy=-1e5, drag="rotate"), FRAME_S)
    assert abs(orbit.pitch_deg) == pytest.approx(nv.PITCH_LIMIT_DEG)


def test_orbit_pan_moves_the_target() -> None:
    orbit = OrbitNav.from_pose(Pose((0.0, -30.0, 0.0), (0.0, 0.0, 0.0)))
    pose = orbit.update(NavInput(dx=100.0, drag="pan"), FRAME_S)
    assert pose.target[0] < 0.0, "dragging right moves the scene right, the target left"
    pose = _run(orbit, NavInput(keys=frozenset({"w"})), 1.0)
    assert pose.target[1] > 0.0


def test_fly_moves_along_the_view_and_shift_is_faster() -> None:
    fly = FlyNav.from_pose(Pose((0.0, 0.0, 10.0), (0.0, 10.0, 10.0)))
    slow = _run(fly, NavInput(keys=frozenset({"w"})), 1.0)
    assert slow.pos[1] == pytest.approx(nv.FLY_SPEED_M_S, rel=0.02)
    fly2 = FlyNav.from_pose(Pose((0.0, 0.0, 10.0), (0.0, 10.0, 10.0)))
    fast = _run(fly2, NavInput(keys=frozenset({"w", "shift"})), 1.0)
    assert fast.pos[1] == pytest.approx(nv.FLY_SPEED_M_S * nv.FAST_FACTOR, rel=0.02)
    up = _run(fly2, NavInput(keys=frozenset({"e"})), 1.0)
    assert up.pos[2] > fast.pos[2]


# --------------------------------------------------------------------------- walk
def test_walk_speed_and_eye_height() -> None:
    w = _walker(OPEN)
    pose = _run(w, NavInput(keys=frozenset({"w"})), 1.0)
    assert pose.pos[1] == pytest.approx(nv.WALK_SPEED_M_S, rel=0.02)
    assert pose.pos[2] == pytest.approx(nv.EYE_HEIGHT_M)
    pose = w.update(NavInput(keys=frozenset({"c"})), FRAME_S)
    assert pose.pos[2] == pytest.approx(nv.CROUCH_EYE_HEIGHT_M)
    run = _walker(OPEN)
    pose = _run(run, NavInput(keys=frozenset({"w", "shift"})), 1.0)
    assert pose.pos[1] == pytest.approx(nv.RUN_SPEED_M_S, rel=0.02)


def test_walls_stop_the_walker_and_it_slides_along_them() -> None:
    wall = Box((-10.0, 2.0, 0.0), (10.0, 3.0, 5.0))
    w = _walker(WalkWorld(bounds=OPEN.bounds, boxes=(wall,)), heading=-45.0)  # north-east
    pose = _run(w, NavInput(keys=frozenset({"w"})), 5.0)
    assert pose.pos[1] <= 2.0 - nv.CAPSULE_RADIUS_M + 1e-9, "never inside the wall"
    assert pose.pos[0] > 3.0, "slid east along the wall"


def test_cylinders_and_rings_are_solid() -> None:
    world = WalkWorld(
        bounds=OPEN.bounds,
        cylinders=(Cylinder((0.0, 5.0), 2.0, 0.0, 10.0),),
        rings=(Ring((0.0, 0.0), 20.0, 21.0, 0.0, 30.0),),
    )
    w = _walker(world)
    pose = _run(w, NavInput(keys=frozenset({"w"})), 5.0)
    assert pose.pos[1] <= 3.0 - nv.CAPSULE_RADIUS_M + 1e-9
    w = _walker(world, heading=180.0)  # south, towards the ring wall
    pose = _run(w, NavInput(keys=frozenset({"w"})), 30.0)
    assert math.hypot(pose.pos[0], pose.pos[1]) <= 20.0 - nv.CAPSULE_RADIUS_M + 1e-9


def test_steps_are_climbed_and_tall_boxes_are_not() -> None:
    low = Box((-5.0, 2.0, 0.0), (5.0, 6.0, nv.STEP_HEIGHT_M - 0.05))
    w = _walker(WalkWorld(bounds=OPEN.bounds, boxes=(low,)))
    _run(w, NavInput(keys=frozenset({"w"})), 2.5)
    assert w.feet[2] == pytest.approx(low.hi[2]), "on top of the step"
    _run(w, NavInput(keys=frozenset({"w"})), 4.0)
    assert w.feet[2] == pytest.approx(0.0), "stepped / fell down the far side"
    tall = Box((-5.0, 2.0, 0.0), (5.0, 6.0, nv.STEP_HEIGHT_M + 0.2))
    w = _walker(WalkWorld(bounds=OPEN.bounds, boxes=(tall,)))
    pose = _run(w, NavInput(keys=frozenset({"w"})), 3.0)
    assert w.feet[2] == 0.0 and pose.pos[1] < 2.0


def test_stairs_lead_up() -> None:
    rise = nv.STEP_HEIGHT_M * 0.8
    stairs = tuple(Box((-2.0, 1.0 + 0.5 * k, 0.0), (2.0, 20.0, rise * (k + 1))) for k in range(5))
    w = _walker(WalkWorld(bounds=OPEN.bounds, boxes=stairs))
    _run(w, NavInput(keys=frozenset({"w"})), 4.0)
    assert w.feet[2] == pytest.approx(5 * rise)


def test_bounds_hold_the_walker() -> None:
    world = WalkWorld(bounds=(-5.0, -5.0, 5.0, 5.0))
    w = _walker(world, heading=90.0)  # west
    pose = _run(w, NavInput(keys=frozenset({"w", "shift"})), 10.0)
    assert pose.pos[0] >= -5.0 + nv.CAPSULE_RADIUS_M - 1e-9


def test_jump_rises_and_lands() -> None:
    w = _walker(OPEN)
    w.update(NavInput(jump=True), FRAME_S)
    peak = 0.0
    for _ in range(120):
        w.update(NavInput(), FRAME_S)
        peak = max(peak, float(w.feet[2]))
    expected = nv.JUMP_SPEED_M_S**2 / (2.0 * nv.GRAVITY_M_S2)
    assert peak == pytest.approx(expected, rel=0.05)
    assert w.feet[2] == 0.0 and w.on_ground
    w.update(NavInput(jump=True), FRAME_S)
    w.update(NavInput(jump=True), FRAME_S)  # no double jump in the air
    assert w.vz_m_s < nv.JUMP_SPEED_M_S


def test_a_stalled_frame_does_not_tunnel_through_walls() -> None:
    thin = Box((-10.0, 1.0, 0.0), (10.0, 1.2, 5.0))
    w = _walker(WalkWorld(bounds=OPEN.bounds, boxes=(thin,)))
    w.update(NavInput(keys=frozenset({"w", "shift"})), 10.0)
    assert w.feet[1] < 1.0


def test_walk_starts_at_the_start_point_when_the_camera_is_inside_a_wall() -> None:
    block = Box((-5.0, -5.0, 0.0), (5.0, 5.0, 50.0))
    world = WalkWorld(bounds=OPEN.bounds, boxes=(block,), start=(20.0, 0.0, 0.0))
    w = WalkNav.from_pose(Pose((0.0, 0.0, 1.7), (0.0, 10.0, 1.7)), world)
    assert w.feet == pytest.approx([20.0, 0.0, 0.0])


# --------------------------------------------------------------------------- transitions & levels
def test_transition_eases_between_the_poses() -> None:
    a = Pose((0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    b = Pose((10.0, 0.0, 0.0), (10.0, 1.0, 0.0))
    t = Transition(a, b, 2.0)
    assert t.at(0.0) == a and t.at(2.0) == b and t.at(5.0) == b
    assert t.at(1.0).pos[0] == pytest.approx(5.0)
    assert t.at(0.2).pos[0] < 0.1 * 10.0, "slow start"
    assert not t.done(1.9) and t.done(2.0)
    assert Transition(a, b, 0.0).at(0.0) == b


def test_levels_and_breadcrumbs() -> None:
    assert nv.LEVELS == ("site", "containment", "vessel", "assembly", "rod")
    assert nv.breadcrumbs("assembly") == ("site", "containment", "vessel", "assembly")
    assert nv.breadcrumbs("turbine_hall") == ("site", "turbine_hall")
    assert nv.parent_level("site") is None
    assert nv.parent_level("rod") == "assembly"


def test_navigator_modes_keep_the_view() -> None:
    pose = Pose((0.0, -30.0, 10.0), (0.0, 0.0, 5.0))
    nav = Navigator(pose, OPEN)
    fly = nav.set_mode("fly")
    assert fly.pos == pytest.approx(pose.pos)
    assert np.allclose(fly.direction, pose.direction)
    walk = nav.set_mode("walk")
    assert walk.pos[2] == pytest.approx(nv.EYE_HEIGHT_M)
    assert isinstance(nav.controller, WalkNav)


def test_navigator_transition_ignores_input_then_hands_back() -> None:
    nav = Navigator(Pose((0.0, -30.0, 10.0), (0.0, 0.0, 0.0)), OPEN, mode="walk")
    end = Pose((5.0, -10.0, 4.0), (5.0, 0.0, 0.0))
    nav.go_to(end, duration_s=0.5)
    assert nav.moving and nav.mode == "orbit"
    busy = NavInput(keys=frozenset({"w"}), wheel=3.0)
    while nav.moving:
        pose = nav.update(busy, FRAME_S)  # input ignored while moving
    assert pose.pos == pytest.approx(end.pos) and pose.target == pytest.approx(end.target)
    assert isinstance(nav.controller, OrbitNav)
    moved = nav.update(busy, FRAME_S)  # control is back
    assert moved.pos != pytest.approx(end.pos)
    nav.jump_to(end)
    assert nav.pose.pos == pytest.approx(end.pos) and nav.pose.target == pytest.approx(end.target)


# --------------------------------------------------------------------------- zone worlds
@pytest.mark.parametrize("zone", layout.ZONES)
def test_every_zone_has_a_free_start(zone: str) -> None:
    world = layout.walk_world(zone)  # type: ignore[arg-type]
    x, y, z = world.start
    assert not world.blocked(x, y, z)


def test_walk_teleports_are_free_spots() -> None:
    walks = {n: t for n, t in layout.TELEPORTS.items() if t.mode == "walk"}
    assert len(walks) >= 3
    for name, t in walks.items():
        world = layout.walk_world(t.zone)
        assert not world.blocked(t.pose.pos[0], t.pose.pos[1], 0.0), name


def test_site_colliders_match_the_building_sizes() -> None:
    world = layout.walk_world("site")
    aux = next(b for b in world.boxes if b.name == "auxiliary_building")
    length, width, height = BUILDING_SIZES["auxiliary_building"]
    assert aux.hi[0] - aux.lo[0] == pytest.approx(length)
    assert aux.hi[1] - aux.lo[1] == pytest.approx(width) and aux.hi[2] == height
    fuel = next(b for b in world.boxes if b.name == "fuel_building")
    assert fuel.hi[0] - fuel.lo[0] == pytest.approx(BUILDING_SIZES["fuel_building"][1])
    assert any(b.name == "turbine_hall" for b in world.boxes)
    hall_zone = layout.walk_world("turbine_hall")
    assert not any(b.name == "turbine_hall" for b in hall_zone.boxes)
    assert any(b.name == "condenser" for b in hall_zone.boxes)


def test_inside_the_containment_the_wall_and_vessel_block() -> None:
    world = layout.walk_world("containment")
    assert world.blocked(0.0, 0.0, 0.0), "the vessel"
    assert world.blocked(21.0, 0.0, 0.0), "the wall"
    assert not world.blocked(0.0, -10.0, 0.0)
