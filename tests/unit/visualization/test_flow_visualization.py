"""FlowAnimation layer on an off-screen plotter (skipped with a reason when there is no GL)."""

from typing import Any

import numpy as np
import pytest

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.flow.glyphs import BAND_LABEL
from radtherm.visualization.flow.particles import JITTER_LABEL, ParticleSettings
from radtherm.visualization.flow_visualization import (
    DEFAULT_SPEED,
    FLOW_LABEL,
    FRAME_DT_S,
    SPEED_RANGE,
    FlowAnimation,
    speed_indicator,
)
from radtherm.visualization.reactor_3d import ChannelScene
from radtherm.visualization.scene.quality import QualityLevel
from radtherm.visualization.timeline import FlowState

pytestmark = pytest.mark.render3d

SETTINGS = ParticleSettings(count=300)


def _anim(plotter: Any, result: Any, **kwargs: Any) -> FlowAnimation:
    scene = ChannelScene(plotter, result, quality=QualityLevel.LOW)
    return FlowAnimation(scene, kwargs.pop("settings", SETTINGS), **kwargs)


def test_speed_indicator() -> None:
    assert speed_indicator(0.05) == "Slow motion 20×"
    assert speed_indicator(1.0) == "Real time"


def test_playback_speed(render_plotter: Any, steady: SteadyResult) -> None:
    anim = _anim(render_plotter, steady)
    assert anim.speed == DEFAULT_SPEED
    assert "Slow motion 20×" in anim.texts()
    for bad in (SPEED_RANGE[0] / 2, SPEED_RANGE[1] * 2):
        with pytest.raises(ValueError):
            anim.set_speed(bad)
    tau = anim.particles.tau_s.copy()
    phi = anim.particles.phi()
    t0 = anim.time_s
    anim.step()
    assert anim.time_s - t0 == pytest.approx(DEFAULT_SPEED * FRAME_DT_S, rel=1e-12)
    transit = anim.snapshot.transit_time_s
    expected = np.mod(tau + phi * DEFAULT_SPEED * FRAME_DT_S, transit)
    np.testing.assert_allclose(anim.particles.tau_s, expected, rtol=1e-12, atol=1e-15)
    anim.set_speed(1.0)
    assert "Real time" in anim.texts()


def test_play_pause_advance(render_plotter: Any, steady: SteadyResult) -> None:
    anim = _anim(render_plotter, steady)
    t0 = anim.time_s
    anim.advance(0.1)  # paused: nothing happens
    assert anim.time_s == t0
    anim.play()
    anim.advance(0.1)
    assert anim.time_s == pytest.approx(t0 + 0.1 * DEFAULT_SPEED)
    anim.pause()
    assert not anim.playing


def test_update_in_place(render_plotter: Any, steady: SteadyResult) -> None:
    anim = _anim(render_plotter, steady, trails=True, glyphs=True)
    mesh, trail = anim.particle_mesh, anim.trail_mesh
    actors = set(render_plotter.actors)
    anim.step(3)
    assert anim.particle_mesh is mesh and anim.trail_mesh is trail
    assert set(render_plotter.actors) == actors
    np.testing.assert_allclose(
        mesh.points, anim.particles.positions(anim.scene.axial_scale), rtol=1e-6
    )
    np.testing.assert_allclose(
        mesh.point_data["T_b"], anim.scene.unit.convert(anim.particles.bulk_temperature_K())
    )


def test_not_cfd_labels(render_plotter: Any, steady: SteadyResult) -> None:
    anim = _anim(render_plotter, steady, settings=ParticleSettings(count=300, jitter=0.1))
    texts = anim.texts()
    assert FLOW_LABEL in texts
    assert JITTER_LABEL in texts
    assert BAND_LABEL in texts
    assert any(t.startswith(FlowState.FLOWING.value) for t in texts)
    anim.set_wall_band_visible(False)
    assert BAND_LABEL not in anim.texts()
    anim.close()
    assert not any(name.startswith("flow_") for name in render_plotter.actors)
    assert anim.scene.show_coolant


def test_timeline_jumps_and_state(render_plotter: Any, flow_step: TransientResult) -> None:
    anim = _anim(render_plotter, flow_step, speed=1.0, loop=False)
    assert len(anim.events) == 1
    assert any(t.startswith("events:") for t in anim.texts())
    event = anim.jump_to_event(0)
    assert anim.time_s == event.time_s
    assert anim.scene.time_s == pytest.approx(event.time_s)
    assert anim.next_event() is None
    anim.set_time(anim.flow.end_time_s)
    assert anim.state is FlowState.REDUCED
    assert anim.previous_event() is event
    with pytest.raises(ValueError):
        anim.set_time(anim.flow.end_time_s + 1.0)
    with pytest.raises(IndexError):
        anim.jump_to_event(5)
    anim.set_time(anim.flow.end_time_s - 0.01)
    anim.play()
    anim.step(3)  # loop=False: stops at the end
    assert anim.time_s == anim.flow.end_time_s
    assert not anim.playing


def test_transient_loops(render_plotter: Any, flow_step: TransientResult) -> None:
    anim = _anim(render_plotter, flow_step, speed=1.0, loop=True)
    anim.set_time(anim.flow.end_time_s - 0.01)
    anim.step()
    assert anim.time_s < anim.flow.end_time_s - 0.01


def test_wall_band_follows_wall_temperature(render_plotter: Any, steady: SteadyResult) -> None:
    anim = _anim(render_plotter, steady, pressure=True)
    band = anim.band_mesh
    assert band is not None
    t_w = band.point_data["T_wall_K"]
    assert t_w.min() >= steady.field.T_wall_K.min() - 1e-9
    assert t_w.max() <= steady.field.T_wall_K.max() + 1e-9
    assert "flow_pressure_band" in render_plotter.actors
