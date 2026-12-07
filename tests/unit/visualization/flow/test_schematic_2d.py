"""Animated 2D flow schematic (matplotlib OO API, no pyplot)."""

import ast
from pathlib import Path

import numpy as np
import pytest
from matplotlib import colormaps

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.flow.schematic_2d import (
    CHANNEL_BOTTOM,
    CHANNEL_TOP,
    DASH_SPACING,
    DASH_SPEED_PER_M_S,
    SCHEMATIC_LABEL,
    FlowSchematic,
)
from radtherm.visualization.style import TemperatureUnit
from radtherm.visualization.timeline import FlowState


def test_schematic_2d(steady: SteadyResult) -> None:
    s = FlowSchematic(steady)
    u_mean = float(np.average(steady.velocity_m_s, weights=np.diff(steady.mesh.z_faces_m)))
    assert s.mean_velocity_m_s == pytest.approx(u_mean, rel=1e-12)
    assert s.dash_speed == pytest.approx(DASH_SPEED_PER_M_S * u_mean, rel=1e-12)
    phase = 0.37
    assert s.dash_offset(phase) == pytest.approx(np.mod(phase * s.dash_speed, DASH_SPACING))
    s.draw_frame(phase)
    segs = s.dash_segments(phase)
    assert np.all(segs[:, :, 1] >= CHANNEL_BOTTOM) and np.all(segs[:, :, 1] <= CHANNEL_TOP)
    assert len(s.dashes.get_segments()) == len(segs)
    cmap = colormaps[s.cmap]
    bottom, top = s.end_colours()
    assert bottom == pytest.approx(cmap(0.0))
    assert top == pytest.approx(cmap(1.0))
    assert s.inlet_text.get_text() == f"inlet {steady.T_bulk_faces_K[0] - 273.15:.1f} °C"
    assert s.outlet_text.get_text() == f"outlet {steady.T_bulk_faces_K[-1] - 273.15:.1f} °C"
    assert s.state is FlowState.FLOWING
    texts = [t.get_text() for t in s.ax.texts]
    assert SCHEMATIC_LABEL in texts


def test_schematic_does_not_import_pyplot() -> None:
    import radtherm.visualization.flow.schematic_2d as mod

    tree = ast.parse(Path(mod.__file__).read_text(encoding="utf-8"))
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names]
    names += [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert names and not any("pyplot" in name for name in names)


def test_schematic_flow_step(flow_step: TransientResult) -> None:
    s = FlowSchematic(flow_step, unit=TemperatureUnit.KELVIN)
    fast = s.dash_speed
    s.set_time(float(flow_step.times_s[-1]))
    assert s.state is FlowState.REDUCED
    assert "REDUCED" in s.state_text.get_text()
    assert s.dash_speed < fast
    assert s.inlet_text.get_text().endswith(" K")


@pytest.mark.parametrize("width_in", [4.4, 3.8])
def test_schematic_labels_fit_in_the_figure(steady: SteadyResult, width_in: float) -> None:
    """Phase 13 polish: inlet / outlet / pump labels are not clipped at the right edge."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg

    schematic = FlowSchematic(steady)
    schematic.draw_frame(0.0)
    schematic.figure.set_size_inches(width_in, 5.0)
    canvas = FigureCanvasAgg(schematic.figure)
    canvas.draw()
    renderer = canvas.get_renderer()
    right = schematic.figure.bbox.width
    for text in (schematic.inlet_text, schematic.outlet_text, schematic.state_text):
        assert text.get_text()
        assert text.get_window_extent(renderer).x1 <= right, text.get_text()
