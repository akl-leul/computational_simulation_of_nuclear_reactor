"""Ride the Flow, fly-through and guided tour cameras."""

from typing import Any

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.domain.results import SteadyResult
from radtherm.visualization.camera.fly_through import FlyThroughCamera
from radtherm.visualization.camera.guided_tour import GuidedTour, guided_tour
from radtherm.visualization.camera.ride_the_flow import (
    LOOK_LIMIT_DEG,
    RIDE_AXIAL_SCALE,
    RideTheFlow,
)
from radtherm.visualization.flow.particles import ParticleSettings
from radtherm.visualization.flow_visualization import FlowAnimation
from radtherm.visualization.hud import hud_lines
from radtherm.visualization.reactor_3d import ChannelScene
from radtherm.visualization.scene.quality import QualityLevel
from radtherm.visualization.snapshots import field_at

SETTINGS = ParticleSettings(count=300)


def _scene(plotter: Any, result: Any) -> ChannelScene:
    return ChannelScene(plotter, result, quality=QualityLevel.LOW)


@pytest.mark.render3d
def test_ride_camera(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    anim = FlowAnimation(scene, SETTINGS)
    scale0 = scene.axial_scale
    ride = RideTheFlow(anim)
    ride.attach()
    assert scene.axial_scale == RIDE_AXIAL_SCALE
    anim.step(2)
    ps = anim.particles
    pose = ride.camera_state()
    # the camera sits on the particle (true axial scale) and looks up the channel
    np.testing.assert_allclose(pose.position, ps.positions(RIDE_AXIAL_SCALE)[ride.index], atol=1e-9)
    assert pose.focal_point[2] > pose.position[2]
    np.testing.assert_allclose(render_plotter.camera.position, pose.position, atol=1e-9)
    assert ride.hud_text() == "\n".join(hud_lines(ride.hud(), scene.unit))
    ride.look(0.0, 10 * LOOK_LIMIT_DEG)
    assert ride.pitch_deg == LOOK_LIMIT_DEG
    ride.jump_to(1.0)
    assert ps.z_m[ride.index] == pytest.approx(1.0)
    assert ride.hud().z_m == pytest.approx(1.0)
    ride.release()
    assert scene.axial_scale == scale0
    assert ride.hud_text() == ""
    assert "ride_hud" not in render_plotter.actors
    with pytest.raises(IndexError):
        RideTheFlow(anim, particle=10_000)


@settings(max_examples=40, deadline=None)
@given(
    moves=st.lists(
        st.tuples(
            st.floats(-50, 50, allow_nan=False),
            st.floats(-360, 360, allow_nan=False),
            st.floats(-180, 180, allow_nan=False),
        ),
        max_size=25,
    )
)
def test_fly_through_bounds(steady: SteadyResult, moves: list[tuple[float, float, float]]) -> None:
    cam = FlyThroughCamera(steady.case, 0.05)
    assert cam.contains(cam.position)
    for steps, yaw, pitch in moves:
        cam.turn(yaw, pitch)
        cam.move(steps)
        assert cam.contains(cam.position)
        assert abs(cam.pitch_deg) <= 85.0
        assert np.linalg.norm(cam.direction()) == pytest.approx(1.0)
    state = cam.state()
    assert np.dot(state.view_up, np.subtract(state.focal_point, state.position)) == pytest.approx(
        0.0, abs=1e-12
    )


@pytest.mark.render3d
def test_guided_tour_captions(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    stops = guided_tour(scene)
    assert [s.name for s in stops] == ["inlet", "hottest fuel region", "gap close-up", "outlet"]
    field = field_at(steady, None)
    k = int(np.argmax(field.T_fuel_K[:, 0]))
    z_hot = float(steady.mesh.z_m[k])
    assert stops[1].z_m == pytest.approx(z_hot)
    assert f"{field.T_fuel_K[k, 0] - 273.15:.0f} °C" in stops[1].caption
    assert f"z = {z_hot:.2f} m" in stops[1].caption
    t_in, t_out = steady.T_bulk_faces_K[0], steady.T_bulk_faces_K[-1]
    assert f"{t_in - 273.15:.1f} °C" in stops[0].caption
    assert f"{t_out - 273.15:.1f} °C" in stops[3].caption
    assert f"+{t_out - t_in:.1f} K" in stops[3].caption
    dp = (steady.pressure_Pa[0] - steady.pressure_Pa[-1]) / 1e3
    assert f"{dp:.1f} kPa" in stops[3].caption
    gap_dt = field.T_fuel_K[k, -1] - field.T_clad_K[k, 0]
    assert f"drops {gap_dt:.0f} K" in stops[2].caption

    tour = GuidedTour(scene, stops)
    tour.show(1)
    assert "tour_caption" in render_plotter.actors
    np.testing.assert_allclose(render_plotter.camera.position, stops[1].camera.position)
    frames = tour.frames(hold=2, transition_frames=5)
    assert len(frames) == 4 * 2 + 3 * 3
    assert frames[0][1] == stops[0].caption and frames[-1][1] == stops[-1].caption
    tour.apply_frame(frames[-1])
    assert tour.caption == stops[-1].caption
    tour.close()
    assert "tour_caption" not in render_plotter.actors


class _Iren:
    """Stub interactor: records observers and reports a settable event position."""

    def __init__(self) -> None:
        self.observers: dict[str, Any] = {}
        self.removed: list[int] = []
        self.pos = (0, 0)

    def add_observer(self, event: str, fn: Any) -> int:
        self.observers[event] = fn
        return len(self.observers)

    def remove_observer(self, tag: int) -> None:
        self.removed.append(tag)

    def get_event_position(self) -> tuple[int, int]:
        return self.pos


class _Keys:
    """Wraps a plotter: records key callbacks and exposes a stub interactor."""

    def __init__(self, plotter: Any) -> None:
        self._plotter = plotter
        self.keys: dict[str, Any] = {}
        self.iren = _Iren()

    def add_key_event(self, key: str, fn: Any) -> None:
        self.keys[key] = fn

    def __getattr__(self, name: str) -> Any:
        return getattr(self._plotter, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {"_plotter", "keys", "iren"}:
            object.__setattr__(self, name, value)
        else:  # e.g. camera_position: set it on the real plotter
            setattr(self._plotter, name, value)


@pytest.mark.render3d
def test_ride_controls(render_plotter: Any, steady: SteadyResult) -> None:
    anim = FlowAnimation(_scene(render_plotter, steady), SETTINGS)
    ride = RideTheFlow(anim)
    stub = _Keys(render_plotter)
    ride.plotter = stub
    ride.attach()
    ride.bind_controls()
    assert set(stub.keys) == {"r", "Left", "Right", "Up", "Down"}
    stub.keys["Left"]()
    stub.keys["Up"]()
    assert (ride.yaw_deg, ride.pitch_deg) == (5.0, -5.0)
    iren = stub.iren
    iren.observers["MouseMoveEvent"]()  # no button down: ignored
    iren.observers["LeftButtonPressEvent"]()
    iren.pos = (8, 4)
    iren.observers["MouseMoveEvent"]()
    assert ride.yaw_deg == pytest.approx(5.0 - 8 * 0.25)
    assert ride.pitch_deg == pytest.approx(-5.0 - 4 * 0.25)
    iren.observers["LeftButtonReleaseEvent"]()
    stub.keys["r"]()
    assert not ride.attached
    assert len(iren.removed) == 3


@pytest.mark.render3d
def test_fly_through_keys(render_plotter: Any, steady: SteadyResult) -> None:
    scene = _scene(render_plotter, steady)
    cam = FlyThroughCamera(steady.case, scene.axial_scale)
    stub = _Keys(render_plotter)
    cam.bind_keys(stub)
    assert set(stub.keys) == set("wsadqe")
    z0 = cam.position[2]
    stub.keys["w"]()
    assert cam.position[2] > z0
    np.testing.assert_allclose(render_plotter.camera.position, cam.position, atol=1e-12)
    assert render_plotter.camera.clipping_range[0] == pytest.approx(1e-5)
    stub.keys["a"]()
    stub.keys["e"]()
    assert (cam.yaw_deg, cam.pitch_deg) == (95.0, 55.0)
    stub.keys["d"]()
    stub.keys["q"]()
    stub.keys["s"]()
    assert cam.contains(cam.position)
