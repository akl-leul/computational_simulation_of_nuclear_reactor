"""Pure figure factories: result object → matplotlib Figure (2D engineering plots).

Every function takes a result plus keyword options and returns a new
:class:`matplotlib.figure.Figure`; nothing is shown or saved. Temperatures are converted to the
display unit (default °C) at this boundary; all other quantities use the units stated in the axis
labels. Steady-only figures reject transient results, which do not store pressure, velocity or
Reynolds number per step (plan Q6).

Owner: Siyam S. Buzuneh (figures) · Mulisa T. Chali (data selection).
"""

from __future__ import annotations

import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.physics.fluid_dynamics import RE_LAMINAR_MAX, RE_TURBULENT_MIN
from radtherm.physics.heat_generation import axial_peaking_factor, axial_shape
from radtherm.physics.pressure_drop import COLEBROOK_RE_MIN
from radtherm.visualization.snapshots import Result, axial_index, field_at, hottest_slice
from radtherm.visualization.style import (
    FONT_SIZES,
    GREY,
    ROLES,
    TemperatureUnit,
    line_style,
    new_figure,
    style_axes,
)

__all__ = [
    "REGIME_BOUNDARIES",
    "axial_temperature_figure",
    "flow_summary_figure",
    "heat_generation_figure",
    "pressure_figure",
    "radial_profile_figure",
    "transient_history_figure",
]

M_TO_MM = 1.0e3
W_TO_KW = 1.0e-3
W_M2_TO_MW_M2 = 1.0e-6
PA_TO_MPA = 1.0e-6
PA_TO_KPA = 1.0e-3
DENSE_POINTS = 200
COOLANT_STUB_MM = 0.4  # length of the T_b line drawn beyond the clad outer radius
GAP_ALPHA = 0.25
REGIME_BOUNDARIES: tuple[tuple[float, str], ...] = (
    (RE_LAMINAR_MAX, "Re = 2 300 (laminar limit)"),
    (COLEBROOK_RE_MIN, "Re = 4 000 (Colebrook from here)"),
    (RE_TURBULENT_MIN, "Re = 10 000 (Dittus–Boelter from here)"),
)
REGIME_VISIBLE_FACTOR = 2.0  # draw a boundary line only within ×/÷ this factor of the data


def _time_suffix(result: Result, time_s: float) -> str:
    return f", t = {time_s:g} s" if isinstance(result, TransientResult) else ""


def _require_steady(result: object, what: str) -> SteadyResult:
    if not isinstance(result, SteadyResult):
        raise TypeError(
            f"{what} needs a SteadyResult (transient results do not store pressure, velocity "
            f"or Re per step); got {type(result).__name__}"
        )
    return result


# ------------------------------------------------------------------------------- radial profile
def radial_profile_figure(
    result: Result,
    *,
    z_m: float | None = None,
    time_s: float | None = None,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
    size_in: tuple[float, float] | None = None,
) -> Figure:
    """T(r) in fuel and cladding at one axial slice, with the gap and the coolant T_b.

    Args:
        result: Steady or transient result.
        z_m: Axial position (m); the nearest slice is drawn. Default: the hottest slice.
        time_s: Snapshot time for transient results (default: last snapshot).
        unit: Display temperature unit.
        size_in: Optional figure size (inches).
    """
    field = field_at(result, time_s)
    mesh = field.mesh
    k = hottest_slice(field) if z_m is None else axial_index(mesh, z_m)
    g = result.case.geometry
    r_f = mesh.r_fuel_m * M_TO_MM
    r_c = mesh.r_clad_m * M_TO_MM
    t_f = unit.convert(field.T_fuel_K[k])
    t_c = unit.convert(field.T_clad_K[k])
    t_b = float(unit.convert(field.T_bulk_K[k]))

    fig = new_figure("single", size_in)
    ax = fig.subplots()
    ax.plot(r_f, t_f, label="fuel", **line_style("fuel", markevery=None))
    ax.plot(r_c, t_c, label="cladding", **line_style("clad", markevery=None))
    gap0, gap1 = g.fuel_radius_m * M_TO_MM, g.clad_inner_radius_m * M_TO_MM
    ax.axvspan(gap0, gap1, color=GREY, alpha=GAP_ALPHA, label="gap")
    ax.plot([gap0, gap1], [t_f[-1], t_c[0]], color=GREY, linestyle=":")
    gap_dt = float(field.T_fuel_K[k, -1] - field.T_clad_K[k, 0])
    ax.annotate(
        f"gap ΔT = {gap_dt:.1f} K",
        xy=(gap1, 0.5 * (t_f[-1] + t_c[0])),
        xytext=(5, 0),
        textcoords="offset points",
        fontsize=FONT_SIZES["legend"],
    )
    r_out = g.clad_outer_radius_m * M_TO_MM
    ax.plot(
        [r_out, r_out + COOLANT_STUB_MM],
        [t_b, t_b],
        label=f"coolant T_b = {t_b:.1f} {unit.value}",
        **line_style("coolant", markevery=None, marker=""),
    )
    title = f"Radial temperature at z = {mesh.z_m[k]:.3f} m{_time_suffix(result, field.time_s)}"
    style_axes(ax, xlabel="r (mm)", ylabel=unit.label(), title=title, legend=True)
    return fig


# -------------------------------------------------------------------------- axial temperatures
def axial_temperature_figure(
    result: Result,
    *,
    time_s: float | None = None,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
    size_in: tuple[float, float] | None = None,
) -> Figure:
    """T_fuel,max (centreline), T_clad,max (inner clad), T_w and T_b against z, with T_sat."""
    field = field_at(result, time_s)
    z = field.mesh.z_m
    curves = (
        ("fuel", "fuel centreline (T_fuel,max)", field.T_fuel_K[:, 0]),
        ("clad", "clad inner (T_clad,max)", field.T_clad_K[:, 0]),
        ("wall", "clad outer wall T_w", field.T_wall_K),
        ("coolant", "coolant bulk T_b", field.T_bulk_K),
    )
    fig = new_figure("single", size_in)
    ax = fig.subplots()
    for role, label, data in curves:
        ax.plot(z, unit.convert(data), label=label, **line_style(role))
    t_sat = float(unit.convert(result.case.saturation_temperature_K()))
    ax.axhline(t_sat, label=f"T_sat = {t_sat:.1f} {unit.value}", **line_style("saturation"))
    for role, _, data in curves[:2]:
        i = int(np.argmax(data))
        peak = float(unit.convert(data[i]))
        ax.annotate(
            f"{peak:.1f} {unit.value}",
            xy=(z[i], peak),
            xytext=(4, 4),
            textcoords="offset points",
            color=ROLES[role]["color"],
            fontsize=FONT_SIZES["legend"],
        )
    title = f"Axial temperatures{_time_suffix(result, field.time_s)}"
    style_axes(ax, xlabel="z (m)", ylabel=unit.label(), title=title, legend=True)
    return fig


# ----------------------------------------------------------------------------- heat generation
def heat_generation_figure(
    result: SteadyResult, *, size_in: tuple[float, float] | None = None
) -> Figure:
    """q'(z) per cell (kW/m) with the continuous q'_avg·F(z), and the wall heat flux q''(z)."""
    res = _require_steady(result, "heat_generation_figure")
    case = res.case
    length = case.geometry.heated_length_m
    profile = case.operating.axial_profile
    q_avg = case.operating.linear_heat_rate_avg_W_m
    fig = new_figure("single", size_in)
    ax = fig.subplots()
    ax.stairs(
        res.linear_heat_rate_W_m * W_TO_KW,
        res.mesh.z_faces_m,
        label="q' per cell",
        color=ROLES["power"]["color"],
        linewidth=1.5,
    )
    z_dense = np.linspace(0.0, length, DENSE_POINTS)
    ax.plot(
        z_dense,
        q_avg * axial_shape(z_dense, length, profile) * W_TO_KW,
        label="q'_avg · F(z)",
        **line_style("reference"),
    )
    twin = ax.twinx()
    twin.plot(
        res.mesh.z_m,
        res.heat_flux_W_m2 * W_M2_TO_MW_M2,
        label="wall heat flux q''",
        **line_style("wall"),
    )
    twin.set_ylabel("q'' (MW/m²)", fontsize=FONT_SIZES["label"])
    twin.tick_params(labelsize=FONT_SIZES["tick"])
    peaking = axial_peaking_factor(length, profile)
    title = (
        f"Axial heat generation: Q = {res.summary.power_W * W_TO_KW:.2f} kW, "
        f"peaking factor {peaking:.3f}"
    )
    style_axes(ax, xlabel="z (m)", ylabel="q' (kW/m)", title=title)
    lines = ax.get_legend_handles_labels()
    lines_twin = twin.get_legend_handles_labels()
    ax.legend(lines[0] + lines_twin[0], lines[1] + lines_twin[1], fontsize=FONT_SIZES["legend"])
    return fig


# ------------------------------------------------------------------------------------ pressure
def pressure_figure(result: SteadyResult, *, size_in: tuple[float, float] | None = None) -> Figure:
    """Left: p(z) at the faces (MPa) from the inlet plenum; right: ΔP terms (kPa)."""
    res = _require_steady(result, "pressure_figure")
    fig = new_figure("wide", size_in)
    left, right = fig.subplots(1, 2, width_ratios=(3, 2))
    p_plenum = res.case.operating.pressure_Pa * PA_TO_MPA
    left.plot(
        res.mesh.z_faces_m,
        res.pressure_Pa * PA_TO_MPA,
        label="channel pressure p(z)",
        **line_style("flow"),
    )
    left.plot(
        [0.0, 0.0],
        [p_plenum, res.pressure_Pa[0] * PA_TO_MPA],
        label="inlet loss",
        **line_style("reference", marker="_", markersize=10),
    )
    style_axes(
        left, xlabel="z (m)", ylabel="p (MPa)", title="Pressure along the channel", legend=True
    )
    dp = res.pressure_drop
    names = ("friction", "local", "elevation", "total")
    values = np.array([dp.friction_Pa, dp.local_Pa, dp.elevation_Pa, dp.total_Pa]) * PA_TO_KPA
    colors = [ROLES["flow"]["color"], ROLES["power"]["color"], ROLES["coolant"]["color"], GREY]
    bars = right.bar(names, values, color=colors)
    right.bar_label(bars, fmt="%.1f", fontsize=FONT_SIZES["legend"])
    style_axes(right, xlabel="term (–)", ylabel="ΔP (kPa)", title="Pressure-drop terms")
    return fig


# -------------------------------------------------------------------------------- flow summary
def flow_summary_figure(
    result: SteadyResult, *, size_in: tuple[float, float] | None = None
) -> Figure:
    """u(z) and Re(z) with the visible regime boundaries and a summary text box."""
    res = _require_steady(result, "flow_summary_figure")
    fig = new_figure("wide", size_in)
    left, right = fig.subplots(1, 2)
    z = res.mesh.z_m
    left.plot(z, res.velocity_m_s, label="velocity u", **line_style("flow"))
    style_axes(left, xlabel="z (m)", ylabel="u (m/s)", title="Coolant velocity", legend=True)
    right.plot(z, res.reynolds, label="Re", **line_style("flow"))
    for value, label in _visible_regime_boundaries(res.reynolds):
        right.axhline(value, label=label, **line_style("reference"))
    s = res.summary
    regimes = sorted(set(res.regimes))
    text = "\n".join(
        [
            f"ṁ = {s.mass_flow_kg_s:.3f} kg/s",
            f"Re inlet / outlet = {s.reynolds_inlet:,.0f} / {s.reynolds_outlet:,.0f}",
            f"Re average = {s.reynolds_avg:,.0f}",
            f"Pr = {np.min(res.prandtl):.3f} – {np.max(res.prandtl):.3f}",
            "regime: " + ", ".join(regimes),
        ]
    )
    right.text(
        0.02,
        0.98,
        text,
        transform=right.transAxes,
        va="top",
        fontsize=FONT_SIZES["legend"],
        bbox={"boxstyle": "round", "facecolor": "white", "alpha": 0.8},
    )
    style_axes(right, xlabel="z (m)", ylabel="Re (–)", title="Reynolds number", legend=True)
    return fig


def _visible_regime_boundaries(re: np.ndarray) -> list[tuple[float, str]]:
    """Regime boundaries within ×/÷ REGIME_VISIBLE_FACTOR of the plotted Re range."""
    lo = float(np.min(re)) / REGIME_VISIBLE_FACTOR
    hi = float(np.max(re)) * REGIME_VISIBLE_FACTOR
    return [(v, label) for v, label in REGIME_BOUNDARIES if lo <= v <= hi]


# --------------------------------------------------------------------------- transient history
def transient_history_figure(
    result: TransientResult,
    *,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
    size_in: tuple[float, float] | None = None,
) -> Figure:
    """Three panels on a shared time axis: temperatures, drivers, per-step energy error."""
    if not isinstance(result, TransientResult):
        raise TypeError(
            f"transient_history_figure needs a TransientResult; got {type(result).__name__}"
        )
    t = result.times_s
    fig = new_figure("tall", size_in)
    top, mid, bottom = fig.subplots(3, 1, sharex=True, height_ratios=(3, 2, 1.5))
    temps = (
        ("fuel", "peak fuel centreline", np.max(result.T_fuel_K[:, :, 0], axis=1)),
        ("clad", "peak clad (inner)", np.max(result.T_clad_K[:, :, 0], axis=1)),
        ("coolant", "outlet T_b", result.T_bulk_K[:, -1]),
    )
    for role, label, data in temps:
        start = float(unit.convert(data[0]))
        top.plot(
            t,
            data - data[0],
            label=f"{label} (t = 0: {start:.1f} {unit.value})",
            **line_style(role, markevery=None, marker=""),
        )
    top.axhline(0.0, **line_style("reference"))
    kind = result.case.scenario.kind
    status = "" if result.completed else " (cancelled — partial result)"
    style_axes(
        top,
        xlabel="",
        ylabel="ΔT from t = 0 (K)",
        title=f"Transient history: {kind}{status}",
        legend=True,
    )
    mid.plot(
        t,
        result.power_W / result.power_W[0],
        label="P / P₀",
        **line_style("power", markevery=None, marker=""),
    )
    mid.plot(
        t,
        result.mass_flow_kg_s / result.mass_flow_kg_s[0],
        label="ṁ / ṁ₀",
        **line_style("flow", markevery=None, marker=""),
    )
    twin = mid.twinx()
    twin.plot(
        t,
        unit.convert(result.inlet_temperature_K),
        label="T_in",
        **line_style("coolant", markevery=None, marker=""),
    )
    twin.set_ylabel(unit.label("T_in"), fontsize=FONT_SIZES["label"])
    twin.tick_params(labelsize=FONT_SIZES["tick"])
    style_axes(mid, xlabel="", ylabel="relative to t = 0 (–)")
    h1, l1 = mid.get_legend_handles_labels()
    h2, l2 = twin.get_legend_handles_labels()
    mid.legend(h1 + h2, l1 + l2, fontsize=FONT_SIZES["legend"])
    _energy_panel(bottom, t, result.energy_balance_rel_error)
    return fig


def _energy_panel(ax: Axes, t: np.ndarray, err: np.ndarray) -> None:
    positive = err > 0.0
    if np.any(positive):
        ax.semilogy(
            t[positive], err[positive], **line_style("reference", marker=".", linestyle="none")
        )
    style_axes(ax, xlabel="t (s)", ylabel="energy error (–)")
