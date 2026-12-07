"""Camera presets and eased transitions."""

import itertools

import numpy as np
import pytest
from hypothesis import given
from hypothesis import strategies as st

from radtherm.visualization.camera import (
    CameraPreset,
    CameraState,
    interpolate,
    preset_state,
    transition,
)
from radtherm.visualization.camera.presets import smoothstep

BOUNDS = (-0.0063, 0.0063, -0.0063, 0.0063, -0.0006, 0.193)
GAP = (0.004096, 0.00475)


def _view(state: CameraState) -> np.ndarray:
    return np.subtract(state.focal_point, state.position)


@pytest.mark.parametrize("preset", list(CameraPreset))
def test_camera_presets(preset: CameraPreset) -> None:
    state = preset_state(preset, BOUNDS, hot_z=0.1, gap_radii=GAP)
    lo, hi = np.array(BOUNDS[0::2]), np.array(BOUNDS[1::2])
    focal = np.array(state.focal_point)
    assert np.all(focal >= lo - 1e-12) and np.all(focal <= hi + 1e-12)  # looks at the scene
    view = _view(state)
    assert np.linalg.norm(view) > 0.0
    assert abs(np.dot(view / np.linalg.norm(view), state.view_up)) < 1e-9  # up ⟂ view
    assert np.linalg.norm(state.view_up) == pytest.approx(1.0, abs=1e-12)
    assert state.as_pyvista() == [state.position, state.focal_point, state.view_up]


def test_preset_specifics() -> None:
    top = preset_state(CameraPreset.TOP, BOUNDS, hot_z=0.1)
    assert top.focal_point[2] == pytest.approx(0.1)
    assert _view(top)[2] < 0.0 and np.allclose(_view(top)[:2], 0.0)  # straight down
    side = preset_state(CameraPreset.SIDE, BOUNDS)
    assert _view(side)[1] > 0.0 and _view(side)[2] == pytest.approx(0.0)
    gap = preset_state(CameraPreset.GAP_CLOSE_UP, BOUNDS, hot_z=0.1, gap_radii=GAP)
    assert gap.focal_point == pytest.approx(((GAP[0] + GAP[1]) / 2.0, 0.0, 0.1))
    assert gap.position[1] < 0.0  # looks at the θ = 0 cut face from the removed quarter
    iso = preset_state(CameraPreset.ISOMETRIC, BOUNDS)
    assert np.linalg.norm(_view(gap)) < np.linalg.norm(_view(iso))  # closer than the overview
    with pytest.raises(ValueError, match="gap_radii"):
        preset_state(CameraPreset.GAP_CLOSE_UP, BOUNDS)


def test_camera_transition() -> None:
    a = preset_state(CameraPreset.ISOMETRIC, BOUNDS)
    b = preset_state(CameraPreset.TOP, BOUNDS, hot_z=0.05)
    frames = transition(a, b, 12)
    assert len(frames) == 12
    assert frames[0] == a and frames[-1] == b  # endpoints exact
    for state in frames:
        assert np.linalg.norm(state.view_up) == pytest.approx(1.0, abs=1e-12)
    distances = [np.linalg.norm(np.subtract(s.focal_point, a.focal_point)) for s in frames]
    assert all(d1 <= d2 + 1e-15 for d1, d2 in itertools.pairwise(distances))
    with pytest.raises(ValueError, match="at least 2"):
        transition(a, b, 1)


def test_interpolate_degenerate_view() -> None:
    """Halfway between opposite cameras the view vector may vanish; the target's is used."""
    a = CameraState((0.0, 0.0, 1.0), (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    b = CameraState((0.0, 0.0, -1.0), (0.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    mid = interpolate(a, b, 0.5)
    assert np.linalg.norm(mid.view_up) == pytest.approx(1.0)
    up_parallel = CameraState((0.0, 0.0, 1.0), (0.0, 0.0, 0.0), (0.0, 0.0, 1.0))
    fixed = interpolate(up_parallel, up_parallel, 0.5)
    assert abs(np.dot(fixed.view_up, (0.0, 0.0, 1.0))) < 1e-12


@given(st.floats(-1.0, 2.0), st.floats(-1.0, 2.0))
def test_smoothstep_monotone_and_clamped(t1: float, t2: float) -> None:
    lo, hi = sorted((t1, t2))
    assert smoothstep(lo) <= smoothstep(hi)
    assert 0.0 <= smoothstep(lo) <= 1.0
    assert smoothstep(0.0) == 0.0 and smoothstep(1.0) == 1.0 and smoothstep(0.5) == 0.5
