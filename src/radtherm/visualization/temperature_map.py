"""r–z temperature heat map of the fuel and cladding.

Each node is drawn over its control volume: fuel and cladding radial faces are the midpoints
between nodes (plus the region boundaries), axial edges are the cell faces. The gap between
R_f and r_ci carries no node and stays blank. r is in millimetres and z in metres, so the axes
are deliberately not to scale (stated in the title).

Owner: Siyam S. Buzuneh (figure) · Geleta S. Jarso (physics review).
"""

from __future__ import annotations

import numpy as np
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from numpy.typing import NDArray

from radtherm.domain.results import TransientResult
from radtherm.visualization.snapshots import Result, field_at, hottest_slice
from radtherm.visualization.style import (
    COLORMAP,
    FONT_SIZES,
    OKABE_ITO,
    TemperatureUnit,
    new_figure,
    style_axes,
)

__all__ = ["CONTOUR_LEVELS", "control_volume_edges", "rz_temperature_map"]

FloatArray = NDArray[np.float64]

M_TO_MM = 1.0e3
CONTOUR_LEVELS = 8
CONTOUR_ALPHA = 0.6


def control_volume_edges(nodes: FloatArray, lower: float, upper: float) -> FloatArray:
    """Edges of the control volumes around ``nodes``: [lower, midpoints…, upper]."""
    mids = 0.5 * (nodes[:-1] + nodes[1:])
    return np.concatenate(([lower], mids, [upper]))


def rz_temperature_map(
    result: Result,
    *,
    time_s: float | None = None,
    unit: TemperatureUnit = TemperatureUnit.CELSIUS,
    contours: bool = True,
    size_in: tuple[float, float] | None = None,
) -> Figure:
    """Heat map of T(r, z) in fuel and cladding with a colorbar, isotherms and the hot spot.

    Args:
        result: Steady or transient result.
        time_s: Snapshot time for transient results (default: last snapshot).
        unit: Display temperature unit.
        contours: Draw isotherms (one set per region, shared levels).
        size_in: Optional figure size (inches).
    """
    field = field_at(result, time_s)
    mesh = field.mesh
    g = result.case.geometry
    t_f = unit.convert(field.T_fuel_K)
    t_c = unit.convert(field.T_clad_K)
    t_min = float(min(np.min(t_f), np.min(t_c)))
    t_max = float(max(np.max(t_f), np.max(t_c)))
    norm = Normalize(vmin=t_min, vmax=t_max)

    r_f_edges = control_volume_edges(mesh.r_fuel_m, 0.0, g.fuel_radius_m) * M_TO_MM
    r_c_edges = (
        control_volume_edges(mesh.r_clad_m, g.clad_inner_radius_m, g.clad_outer_radius_m) * M_TO_MM
    )
    z_edges = mesh.z_faces_m

    fig = new_figure("map", size_in)
    ax = fig.subplots()
    mesh_f = ax.pcolormesh(r_f_edges, z_edges, t_f, cmap=COLORMAP, norm=norm, shading="flat")
    ax.pcolormesh(r_c_edges, z_edges, t_c, cmap=COLORMAP, norm=norm, shading="flat")
    if contours:
        levels = np.linspace(t_min, t_max, CONTOUR_LEVELS + 2)[1:-1]
        for r_nodes, data in ((mesh.r_fuel_m, t_f), (mesh.r_clad_m, t_c)):
            if r_nodes.size > 1 and mesh.n_axial > 1:
                ax.contour(
                    r_nodes * M_TO_MM,
                    mesh.z_m,
                    data,
                    levels=levels,
                    colors="white",
                    linewidths=0.6,
                    alpha=CONTOUR_ALPHA,
                )
    k = hottest_slice(field)
    peak = float(t_f[k, 0])
    ax.plot(
        mesh.r_fuel_m[0] * M_TO_MM,
        mesh.z_m[k],
        marker="X",
        markersize=9,
        color=OKABE_ITO["sky_blue"],
        markeredgecolor="black",
        linestyle="none",
        label=f"hot spot {peak:.1f} {unit.value} at z = {mesh.z_m[k]:.3f} m",
    )
    ax.set_xlim(0.0, g.clad_outer_radius_m * M_TO_MM)
    colorbar = fig.colorbar(mesh_f, ax=ax)
    colorbar.set_label(unit.label(), fontsize=FONT_SIZES["label"])
    suffix = f", t = {field.time_s:g} s" if isinstance(result, TransientResult) else ""
    style_axes(
        ax,
        xlabel="r (mm)",
        ylabel="z (m)",
        title=f"Fuel and cladding temperature{suffix}\n(r and z not to scale; gap left blank)",
        legend=True,
    )
    ax.grid(False)  # a grid over a heat map hides the colour field
    return fig
