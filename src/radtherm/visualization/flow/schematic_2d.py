"""Animated 2D P&ID-style flow schematic (master prompt §4B.3).

A vertical channel drawn as a colour gradient from T_in (bottom) to T_out (top), a pump symbol
at the inlet with the flow state, and dashes that move up the channel. The dash speed in figure
units per second is proportional to the mean coolant velocity, so a flow step visibly slows the
dashes. Matplotlib object-oriented API only (no pyplot): the Phase 12 dashboard embeds the Figure.
This is a schematic of the 1D model, not CFD.

Owner: Siyam S. Buzuneh · Leul A. Kassahun (Flow tab API).
"""

from __future__ import annotations

import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Polygon, Rectangle
from numpy.typing import NDArray

from radtherm.visualization.flow.field import FlowField
from radtherm.visualization.reactor_3d import COOLANT_COLORMAP
from radtherm.visualization.snapshots import Result
from radtherm.visualization.style import FONT_SIZES, TemperatureUnit, new_figure
from radtherm.visualization.timeline import FlowState, flow_state

__all__ = [
    "CHANNEL_BOTTOM",
    "CHANNEL_TOP",
    "DASH_SPACING",
    "DASH_SPEED_PER_M_S",
    "FlowSchematic",
]

CHANNEL_X = (0.22, 0.38)
"""Channel left / right edge; left of centre so the value labels fit on the right."""
CHANNEL_BOTTOM = 0.18
CHANNEL_TOP = 0.88
DASH_SPACING = 0.07
"""Distance between dashes (figure units)."""
DASH_LENGTH = 0.035
DASH_SPEED_PER_M_S = 0.03
"""Dash speed in figure units per second of animation phase per m/s of mean velocity."""
GRADIENT_ROWS = 256
PUMP_CENTRE = (0.30, 0.08)
PUMP_RADIUS = 0.05
NORM_EPS = 1e-9
"""Colour-range width used when T_in = T_out."""
SCHEMATIC_LABEL = "Schematic of the 1D model, not CFD"
_STATE_COLOURS = {
    FlowState.FLOWING: "#009E73",
    FlowState.REDUCED: "#E69F00",
    FlowState.STARTING: "#56B4E9",
    FlowState.STOPPED: "#D55E00",
}


class FlowSchematic:
    """The schematic Figure and its animated artists.

    Args:
        result: Steady or transient result.
        unit: Temperature display unit.
        time_s: Snapshot time for a transient (default the first).
    """

    def __init__(
        self,
        result: Result,
        *,
        unit: TemperatureUnit = TemperatureUnit.CELSIUS,
        time_s: float = 0.0,
    ) -> None:
        self.flow = FlowField(result)
        self.unit = unit
        self.figure: Figure = new_figure("single", (4.4, 5.0))
        self.figure.set_layout_engine("none")
        self.ax = self.figure.add_axes((0.0, 0.0, 1.0, 1.0))
        self.ax.set_xlim(0.0, 1.0)
        self.ax.set_ylim(0.0, 1.0)
        self.ax.set_axis_off()
        self.cmap = COOLANT_COLORMAP
        self.phase = 0.0
        self._build()
        self.set_time(time_s)

    # -- state --------------------------------------------------------------------------------
    @property
    def mean_velocity_m_s(self) -> float:
        """Length-weighted mean coolant velocity of the current snapshot (m/s)."""
        dz = np.diff(self.flow.z_faces_m)
        return float(np.sum(self.snapshot.velocity_m_s * dz) / np.sum(dz))

    @property
    def dash_speed(self) -> float:
        """Dash speed in figure units per unit phase (∝ mean velocity)."""
        return DASH_SPEED_PER_M_S * self.mean_velocity_m_s

    def dash_offset(self, phase: float) -> float:
        """Dash offset (figure units, in [0, DASH_SPACING)) at animation ``phase`` (s)."""
        return float(np.mod(phase * self.dash_speed, DASH_SPACING))

    def set_time(self, time_s: float) -> None:
        """Select the snapshot at ``time_s``: colours, labels and flow state."""
        index = self.flow.index_at(time_s)
        self.snapshot = self.flow.snapshots[index]
        previous = self.flow.snapshots[max(index - 1, 0)]
        self.state = flow_state(
            self.snapshot.mass_flow_kg_s,
            self.flow.nominal_mass_flow_kg_s,
            previous.mass_flow_kg_s,
        )
        t_in = float(self.unit.convert(self.snapshot.T_bulk_nodes_K[0]))
        t_out = float(self.unit.convert(self.snapshot.T_bulk_nodes_K[-1]))
        lo, hi = min(t_in, t_out), max(t_in, t_out)
        self.norm = Normalize(vmin=lo, vmax=hi if hi > lo else lo + NORM_EPS)
        z_frac = (self.snapshot.bulk_z_m - self.flow.z_faces_m[0]) / self.flow.length_m
        rows = np.linspace(0.0, 1.0, GRADIENT_ROWS)
        temps = self.unit.convert(np.interp(rows, z_frac, self.snapshot.T_bulk_nodes_K))
        self.gradient.set_data(np.asarray(temps, dtype=np.float64)[:, None])
        self.gradient.set_norm(self.norm)
        sym = self.unit.value
        self.inlet_text.set_text(f"inlet {t_in:.1f} {sym}")
        self.outlet_text.set_text(f"outlet {t_out:.1f} {sym}")
        pct = 100.0 * self.snapshot.mass_flow_kg_s / self.flow.nominal_mass_flow_kg_s
        self.state_text.set_text(f"pump: {self.state.value} ({pct:.0f} %)")
        self.pump.set_edgecolor(_STATE_COLOURS[self.state])
        self.draw_frame(self.phase)

    def end_colours(self) -> tuple[tuple[float, ...], tuple[float, ...]]:
        """RGBA of the gradient at the inlet and the outlet."""
        data = np.asarray(self.gradient.get_array())
        return (
            tuple(float(c) for c in self.gradient.cmap(self.norm(data[0, 0]))),
            tuple(float(c) for c in self.gradient.cmap(self.norm(data[-1, 0]))),
        )

    # -- drawing ------------------------------------------------------------------------------
    def _build(self) -> None:
        x0, x1 = CHANNEL_X
        self.gradient = self.ax.imshow(
            np.zeros((GRADIENT_ROWS, 1)),
            extent=(x0, x1, CHANNEL_BOTTOM, CHANNEL_TOP),
            origin="lower",
            aspect="auto",
            cmap=self.cmap,
            interpolation="bilinear",
        )
        self.ax.add_patch(
            Rectangle(
                (x0, CHANNEL_BOTTOM),
                x1 - x0,
                CHANNEL_TOP - CHANNEL_BOTTOM,
                fill=False,
                linewidth=2.0,
                edgecolor="black",
            )
        )
        cx, cy = PUMP_CENTRE
        self.ax.plot([cx, cx], [cy + PUMP_RADIUS, CHANNEL_BOTTOM], color="black", linewidth=2.0)
        self.ax.plot([cx, cx], [CHANNEL_TOP, 0.97], color="black", linewidth=2.0)
        self.pump = Circle(PUMP_CENTRE, PUMP_RADIUS, facecolor="white", linewidth=2.5)
        self.ax.add_patch(self.pump)
        r = PUMP_RADIUS * 0.6
        self.ax.add_patch(
            Polygon([(cx - r, cy - r * 0.8), (cx + r, cy - r * 0.8), (cx, cy + r)], color="black")
        )
        font = FONT_SIZES["label"]
        self.inlet_text = self.ax.text(x1 + 0.04, CHANNEL_BOTTOM, "", fontsize=font, va="center")
        self.outlet_text = self.ax.text(x1 + 0.04, CHANNEL_TOP, "", fontsize=font, va="center")
        self.state_text = self.ax.text(cx + PUMP_RADIUS + 0.03, cy, "", fontsize=font, va="center")
        self.ax.text(
            0.5, 0.995, SCHEMATIC_LABEL, fontsize=FONT_SIZES["legend"], ha="center", va="top"
        )
        self.ax.annotate(
            "",
            xy=(cx, 0.975),
            xytext=(cx, 0.93),
            arrowprops={"arrowstyle": "->", "color": "black"},
        )
        self.dashes = LineCollection([], colors="white", linewidths=2.0, alpha=0.9)
        self.ax.add_collection(self.dashes)

    def dash_segments(self, phase: float) -> NDArray[np.float64]:
        """Dash segments (n, 2, 2) in figure units at animation ``phase``."""
        start = CHANNEL_BOTTOM + self.dash_offset(phase) - DASH_SPACING
        y0 = np.arange(start, CHANNEL_TOP, DASH_SPACING)
        y1 = np.minimum(y0 + DASH_LENGTH, CHANNEL_TOP)
        y0 = np.maximum(y0, CHANNEL_BOTTOM)
        keep = y1 > y0
        x = 0.5 * (CHANNEL_X[0] + CHANNEL_X[1])
        segs = np.empty((int(keep.sum()), 2, 2))
        segs[:, :, 0] = x
        segs[:, 0, 1] = y0[keep]
        segs[:, 1, 1] = y1[keep]
        return segs

    def draw_frame(self, phase: float) -> None:
        """Move the dashes to animation ``phase`` (s); updates artists only."""
        self.phase = phase
        self.dashes.set_segments(list(self.dash_segments(phase)))
