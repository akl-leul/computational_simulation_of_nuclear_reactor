"""Figures for the numerical verification report (V1–V10 overlays, convergence, sensitivity).

Pure factories: data object → :class:`matplotlib.figure.Figure` built with the object-oriented
API (no ``pyplot``, no global backend state, nothing is shown). :func:`save_figure` writes a PNG
through the Agg canvas with fixed dpi and no software metadata, so regenerated files differ only
when the data does.

Owner: Siyam S. Buzuneh (layout) · Mulisa T. Chali (content).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import NullFormatter

from radtherm.physics.fluid_dynamics import RE_LAMINAR_MAX
from radtherm.physics.pressure_drop import COLEBROOK_RE_MIN
from radtherm.validation.sensitivity import SensitivityParameter, SensitivitySweep
from radtherm.validation.suite import ProfileOverlay, RefinementStudy, TimeSeries

__all__ = [
    "DPI",
    "convergence_figure",
    "friction_figure",
    "overlay_figure",
    "save_figure",
    "sensitivity_figure",
    "time_series_figure",
]

DPI = 120
SINGLE_SIZE_IN = (6.4, 4.8)
WIDE_SIZE_IN = (11.0, 4.6)
GRID_SIZE_IN = (10.0, 8.0)
MAX_PANELS_PER_ROW = 3
NUMERICAL_STYLE: dict[str, Any] = {
    "marker": "o",
    "linestyle": "none",
    "markersize": 4,
    "label": "numerical",
}
ANALYTICAL_STYLE: dict[str, Any] = {"linestyle": "-", "linewidth": 1.2, "label": "analytical"}
GUIDE_STYLE: dict[str, Any] = {"linestyle": ":", "linewidth": 1.0, "color": "0.4"}
BAND_ALPHA = 0.15


def save_figure(fig: Figure, path: Path) -> Path:
    """Write ``fig`` as PNG (fixed dpi, no software metadata) and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    FigureCanvasAgg(fig)
    fig.savefig(path, dpi=DPI, metadata={"Software": None})
    return path


def overlay_figure(overlay: ProfileOverlay) -> Figure:
    """Numerical points and analytical curve (top) and their difference (bottom)."""
    fig = Figure(figsize=SINGLE_SIZE_IN, layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True, height_ratios=(3, 1))
    top.plot(overlay.x, overlay.numerical, **NUMERICAL_STYLE)
    if overlay.analytical is not None:
        x_ana = overlay.analytical_x if overlay.analytical_x is not None else overlay.x
        top.plot(x_ana, overlay.analytical, **ANALYTICAL_STYLE)
        ana_at_nodes = (
            overlay.analytical_at_x
            if overlay.analytical_at_x is not None
            else np.interp(overlay.x, x_ana, overlay.analytical)
        )
        bottom.plot(overlay.x, overlay.numerical - ana_at_nodes, marker=".", linestyle="-")
    bottom.axhline(0.0, **GUIDE_STYLE)
    top.set_ylabel(overlay.y_label)
    top.set_title(overlay.title)
    top.legend()
    top.grid(True, alpha=0.3)
    bottom.set_xlabel(overlay.x_label)
    bottom.set_ylabel("num. − ana. (K)")
    bottom.grid(True, alpha=0.3)
    return fig


def _slope_guide(ax: Axes, h: np.ndarray, e: np.ndarray, order: float) -> None:
    """Dotted reference line of slope ``order`` through the finest point."""
    hh = np.array([h.min(), h.max()])
    ax.loglog(hh, e[-1] * (hh / h[-1]) ** order, **GUIDE_STYLE)
    ax.annotate(f"slope {order:g}", (hh[1], e[-1] * (hh[1] / h[-1]) ** order), fontsize=8)


def convergence_figure(studies: Sequence[RefinementStudy], title: str) -> Figure:
    """Log-log error vs step size, one panel per study, with formal-order guides."""
    plotted = [s for s in studies if np.any(s.errors > 0.0)]
    n = max(len(plotted), 1)
    cols = n if n <= MAX_PANELS_PER_ROW else math.ceil(n / 2)
    rows = math.ceil(n / cols)
    fig = Figure(figsize=(WIDE_SIZE_IN[0], WIDE_SIZE_IN[1] * rows), layout="constrained")
    axes = fig.subplots(rows, cols, squeeze=False).ravel()
    for ax, s in zip(axes, plotted, strict=False):
        positive = s.errors > 0.0
        h, e = s.error_steps[positive], s.errors[positive]
        ax.loglog(h, e, marker="o", label=s.reference)
        order = s.expected_order
        if order is not None and e.size:
            _slope_guide(ax, h, e, order)
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.set_xlabel(s.step_label)
        ax.set_ylabel("error" if s.reference == "analytical" else "|f_i − f_i+1|")
        ax.set_title(s.quantity.replace(": ", ":\n"), fontsize=9)
        ax.grid(True, which="both", alpha=0.3)
        ax.legend(fontsize=8)
    for ax in axes[len(plotted) :]:
        ax.set_visible(False)
    fig.suptitle(title)
    return fig


def time_series_figure(series: TimeSeries) -> Figure:
    """Semilog history (e.g. V8 decay to the steady state)."""
    fig = Figure(figsize=SINGLE_SIZE_IN, layout="constrained")
    ax = fig.subplots()
    positive = series.values > 0.0
    ax.semilogy(series.time_s[positive], series.values[positive])
    ax.set_xlabel("t (s)")
    ax.set_ylabel(series.y_label)
    ax.set_title(series.title)
    ax.grid(True, which="both", alpha=0.3)
    return fig


def friction_figure(overlay: ProfileOverlay) -> Figure:
    """Darcy f vs Re across the laminar / transition / turbulent switches (V10)."""
    fig = Figure(figsize=SINGLE_SIZE_IN, layout="constrained")
    ax = fig.subplots()
    ax.loglog(overlay.x, overlay.numerical, label="f_D used by RADTHERM")
    ax.axvspan(RE_LAMINAR_MAX, COLEBROOK_RE_MIN, alpha=BAND_ALPHA, label="transition band")
    for re_switch in (RE_LAMINAR_MAX, COLEBROOK_RE_MIN):
        ax.axvline(re_switch, **GUIDE_STYLE)
    ax.set_xlabel(overlay.x_label)
    ax.set_ylabel(overlay.y_label)
    ax.set_title(overlay.title)
    ax.grid(True, which="both", alpha=0.3)
    ax.legend()
    return fig


def sensitivity_figure(sweeps: Sequence[SensitivitySweep]) -> Figure:
    """One panel per parameter: change of peak fuel T and peak clad T from the nominal point."""
    fig = Figure(figsize=GRID_SIZE_IN, layout="constrained")
    n = len(sweeps)
    cols = 2 if n > 1 else 1
    rows = max(math.ceil(n / cols), 1)
    axes = fig.subplots(rows, cols, squeeze=False).ravel()
    for ax, sweep in zip(axes, sweeps, strict=False):
        x = sweep.values
        nominal = x == sweep.nominal_value
        for quantity, label, marker in (
            ("peak_fuel_K", "peak fuel T", "o"),
            ("peak_clad_K", "peak clad T", "s"),
        ):
            y = sweep.series(quantity)
            base = y[nominal][0] if np.any(nominal) else np.nan
            ax.plot(x, y - base, marker=marker, label=f"{label} (nominal {base:.1f} K)")
        ax.axvline(sweep.nominal_value, **GUIDE_STYLE)
        ax.axhline(0.0, **GUIDE_STYLE)
        ax.set_xlabel(SensitivityParameter(sweep.parameter).label)
        ax.set_ylabel("change from nominal (K)")
        title = sweep.parameter.name.replace("_", " ").lower()
        if sweep.rejected:
            title += f" ({len(sweep.rejected)} point(s) outside the model)"
        ax.set_title(title, fontsize=9)
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=8)
    for ax in axes[n:]:
        ax.set_visible(False)
    fig.suptitle("Sensitivity of the steady peak temperatures (dotted: nominal point)")
    return fig
