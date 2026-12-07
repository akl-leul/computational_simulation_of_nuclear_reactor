"""Flow cue meshes: velocity arrows on a z-slice, near-wall T_w band, wall pressure band.

All are visual cues built from computed 1D values (labelled as such in the scene):

- arrows: speed φ(η)·u(z) on a polar sample of the cross-section (prescribed profile);
- near-wall band: a thin shell just outside the clad coloured by T_w(z) ("thermal boundary
  layer", a visual cue: the model has no resolved boundary layer);
- pressure band: the square subchannel boundary coloured by p(z).

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import numpy as np
import pyvista as pv
from numpy.typing import NDArray

from radtherm.visualization.flow.field import FlowField, FlowSnapshot
from radtherm.visualization.flow.velocity_profile import (
    ProfileConstants,
    box_radius,
    profile_factor,
)
from radtherm.visualization.reactor_3d import cylindrical_grid

__all__ = [
    "BAND_LABEL",
    "GLYPH_ETA",
    "WALL_BAND_FRACTION",
    "pressure_band",
    "update_wall_band",
    "velocity_glyphs",
    "wall_band",
]

WALL_BAND_FRACTION = 0.12
"""Band thickness as a fraction of the smallest water gap (p/2 − r_co)."""
GLYPH_ETA = (0.2, 0.6, 1.0)
"""Wall coordinates of the arrow rings."""
GLYPH_PER_RING = 8
BAND_LABEL = "near-wall band = T_w(z): visual cue, not a resolved boundary layer"


def _axial_nodes(flow: FlowField) -> NDArray[np.float64]:
    z = flow.z_faces_m
    return np.concatenate(([z[0]], flow.z_cells_m, [z[-1]]))


def _cell_to_nodes(values: NDArray[np.float64]) -> NDArray[np.float64]:
    """Per-cell values at [z₀, centres, L] (end cells held)."""
    return np.concatenate(([values[0]], values, [values[-1]]))


def wall_band(
    flow: FlowField,
    snapshot: FlowSnapshot,
    theta: NDArray[np.float64],
    axial_scale: float,
) -> pv.PolyData:
    """Thin shell r_co … r_co + δ coloured by T_w(z) (point data ``T_wall_K``)."""
    g = flow.case.geometry
    r_co = g.clad_outer_radius_m
    delta = WALL_BAND_FRACTION * (g.rod_pitch_m / 2.0 - r_co)
    z_nodes = _axial_nodes(flow)
    grid = cylindrical_grid(np.array([r_co, r_co + delta]), theta, z_nodes * axial_scale)
    t_w = _cell_to_nodes(snapshot.T_wall_K)
    # Point order is r fastest, then θ, then z: each z plane holds 2·nθ points.
    grid.point_data["T_wall_K"] = np.repeat(t_w, 2 * theta.size)
    return grid.extract_surface(pass_pointid=False, algorithm="dataset_surface")


def update_wall_band(
    band: pv.PolyData, flow: FlowField, snapshot: FlowSnapshot, axial_scale: float
) -> None:
    """Recolour a band from :func:`wall_band` for a new snapshot (in place)."""
    z_model = np.asarray(band.points[:, 2], dtype=np.float64) / axial_scale
    band.point_data["T_wall_K"] = np.interp(
        z_model, _axial_nodes(flow), _cell_to_nodes(snapshot.T_wall_K)
    )


def pressure_band(
    flow: FlowField,
    snapshot: FlowSnapshot,
    theta: NDArray[np.float64],
    axial_scale: float,
) -> pv.PolyData:
    """The square subchannel boundary as a surface coloured by p(z) (point data ``pressure_Pa``)."""
    z = flow.z_faces_m
    th, zz = np.meshgrid(theta, z, indexing="ij")
    rb = box_radius(th, flow.case.geometry.rod_pitch_m)
    grid = pv.StructuredGrid(rb * np.cos(th), rb * np.sin(th), zz * axial_scale)
    grid.point_data["pressure_Pa"] = np.repeat(snapshot.pressure_faces_Pa, theta.size)
    return grid.extract_surface(pass_pointid=False, algorithm="dataset_surface")


def velocity_glyphs(
    flow: FlowField,
    snapshot: FlowSnapshot,
    constants: ProfileConstants,
    z_m: float,
    axial_scale: float,
    *,
    arrow_length_m: float,
) -> pv.PolyData:
    """Upward arrows on the z-slice; length ∝ φ(η)·u(z) (point data ``speed_m_s``).

    ``arrow_length_m`` is the display length of an arrow at the largest speed on the slice.
    """
    g = flow.case.geometry
    i = int(flow.cell_index(np.array([z_m]))[0])
    eta = np.repeat(np.asarray(GLYPH_ETA), GLYPH_PER_RING)
    theta = np.tile(np.linspace(0.0, 2.0 * np.pi, GLYPH_PER_RING, endpoint=False), len(GLYPH_ETA))
    rb = box_radius(theta, g.rod_pitch_m)
    r = g.clad_outer_radius_m + eta * (rb - g.clad_outer_radius_m)
    speed = profile_factor(eta, bool(snapshot.power_law[i]), constants) * snapshot.velocity_m_s[i]
    points = np.column_stack(
        [r * np.cos(theta), r * np.sin(theta), np.full(r.size, z_m * axial_scale)]
    )
    cloud = pv.PolyData(points)
    cloud.point_data["speed_m_s"] = speed
    cloud.point_data["vectors"] = np.column_stack(
        [np.zeros_like(speed), np.zeros_like(speed), speed]
    )
    arrows: pv.PolyData = cloud.glyph(
        orient="vectors",
        scale="speed_m_s",
        factor=arrow_length_m / float(np.max(speed)),
        geom=pv.Arrow(tip_length=0.25, tip_radius=0.06, shaft_radius=0.02),
    )
    return arrows
