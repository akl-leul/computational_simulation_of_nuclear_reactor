"""PyVista mesh builders, temperature mapping and the 3D channel scene (master prompt §4B.1).

Geometry uses the true config radii; only the axial coordinate is scaled for display
(``display z = model z · axial_scale``). Temperatures come from the computed result only:

- fuel and clad: point data on cylindrical structured grids whose radial nodes are the solver's
  radial nodes and whose axial nodes are ``[z_faces[0], z_m…, z_faces[-1]]`` (exact at the cell
  centres; the end cells' values are held at the two ends);
- coolant: T_b on the faces for a steady result; for a transient snapshot, the inlet
  temperature at z = 0 and the cell values at the centres (the outlet holds the last cell).

The builders and mappings are pure functions. :class:`ChannelScene` is the one stateful view
object: it owns its actors on a ``pyvista.Plotter`` (pyvistaqt's ``QtInteractor`` is one too)
and never imports Qt.

Owner: Siyam S. Buzuneh (scene) · Geleta S. Jarso (fuel/clad mapping, pellet stack) ·
Imran N. Abajebal (coolant volume and T_b mapping).
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, cast

import numpy as np
import pyvista as pv
from matplotlib import colormaps
from matplotlib.colors import to_rgb
from numpy.typing import NDArray

from radtherm.config import RadthermCase
from radtherm.domain.mesh import Mesh
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.visualization.blueprint.sheets import (
    ILLUSTRATIVE_END_CAP_LENGTH_M,
    ILLUSTRATIVE_PELLET_HEIGHT_M,
    ILLUSTRATIVE_PLENUM_LENGTH_M,
)
from radtherm.visualization.blueprint.themes import BLUEPRINT, BlueprintTheme
from radtherm.visualization.camera.presets import (
    CameraPreset,
    CameraState,
    apply_camera,
    preset_state,
    transition,
)
from radtherm.visualization.lattice import SIMULATED_ROD_DEFAULT
from radtherm.visualization.scene.assembly_context import (
    ASSEMBLY_LABEL,
    AssemblyContext,
    build_assembly,
)
from radtherm.visualization.scene.lighting import environment_cubemap, three_point_lights
from radtherm.visualization.scene.materials import (
    HELIUM_GAP,
    STEEL,
    UO2,
    WATER,
    ZIRCALOY,
    MaterialLook,
    mesh_kwargs,
)
from radtherm.visualization.scene.quality import (
    DEFAULT_QUALITY,
    SETTINGS,
    GLCapabilities,
    PelletDetail,
    QualityLevel,
    apply_quality,
    choose_quality,
)
from radtherm.visualization.snapshots import Result, field_at, hottest_slice
from radtherm.visualization.style import COLORMAP, TemperatureUnit

__all__ = [
    "AXIAL_SCALE_RANGE",
    "COOLANT_COLORMAP",
    "DEFAULT_AXIAL_SCALE",
    "GLOW_START_C",
    "NOT_CFD_LABEL",
    "ChannelGeometry",
    "ChannelScene",
    "ColorMode",
    "add_time_slider",
    "build_channel",
    "coolant_axial_nodes",
    "coolant_grid",
    "coolant_values_K",
    "cylindrical_grid",
    "exploded_offsets",
    "glow_rgb",
    "grid_point_values",
    "pellet_stack",
    "solid_axial_nodes",
    "solid_values_K",
    "temperature_ranges_K",
    "theta_nodes",
]

_logger = logging.getLogger(__name__)

DEFAULT_AXIAL_SCALE = 0.05
"""Display z = model z · 0.05 (1:20 axially; radii true). Phase 10, Q2."""
AXIAL_SCALE_RANGE = (0.01, 1.0)
CUTAWAY_END_RAD = 1.5 * math.pi
"""The quarter cutaway keeps 0 ≤ θ ≤ 270°, removing the +x, −y quadrant (facing the camera)."""
COOLANT_RADIAL_NODES = 4
"""Nodes from the clad surface to the square subchannel boundary (coolant is 1D in z)."""
ILLUSTRATIVE_PELLET_CHAMFER_M = 0.0003
SPRING_TURNS = 20
SPRING_RADIUS_FRACTION = 0.8
"""Spring helix radius as a fraction of the pellet radius (illustrative)."""
GLOW_START_C = 600.0
"""Glow mode: fuel/clad points above this temperature blend towards the blackbody colour."""
GLOW_COLORMAP = "afmhot"
GLOW_COLOR_SPAN = (0.35, 0.95)
"""Part of the glow colormap used from the onset to the hottest point."""
GLOW_AMBIENT = 0.35
COOLANT_COLORMAP = "cividis"
THERMAL_SOLID_OPACITY = 1.0
THERMAL_COOLANT_OPACITY = 0.15
EXPLODE_MARGIN_PITCH = 0.5
"""Clearance between exploded layers, as a fraction of the pitch."""
NOT_CFD_LABEL = "computed 1.5D results, not CFD"
BACKGROUND = "#1C2026"
BACKGROUND_TOP = "#3E4652"
TEXT_COLOR = "#E6E6E6"
TEXT_SIZE = 10
GRID_FLOOR_RESOLUTION = 24
GRID_FLOOR_SIZE_FACTOR = 1.6
HIGHLIGHT_COLOR = "#FFD166"
SECTION_NEAR_FRACTION = 0.002
"""TOP view: the near clip plane sits this fraction of the scene diagonal above the slice."""
EXPLODED_LABEL_STEP = 0.03
"""Exploded labels sit above the heated top, staggered by this fraction of the displayed length."""


class ColorMode(StrEnum):
    """How the fuel, clad and coolant are coloured."""

    REALISTIC = "realistic"
    THERMAL = "thermal"
    GLOW = "glow"


LAYERS = ("fuel", "gap", "clad", "coolant")
"""Layer names, inside out."""


# --- Nodes and grids ----------------------------------------------------------------------
def theta_nodes(resolution: int, *, cutaway: bool) -> NDArray[np.float64]:
    """Angular nodes (rad): the full circle closed at 2π, or the 270° cutaway span.

    ``resolution`` must be a multiple of 8, so the square's corners (45°, 135°, …) are nodes.
    """
    if resolution <= 0 or resolution % 8:
        raise ValueError(f"angular resolution must be a positive multiple of 8, got {resolution}")
    if cutaway:
        n = resolution * 3 // 4
        return np.linspace(0.0, CUTAWAY_END_RAD, n + 1)
    return np.linspace(0.0, 2.0 * math.pi, resolution + 1)


def solid_axial_nodes(mesh: Mesh) -> NDArray[np.float64]:
    """Model z of the solid grids' axial nodes: both ends plus every cell centre (m)."""
    return np.concatenate(([mesh.z_faces_m[0]], mesh.z_m, [mesh.z_faces_m[-1]]))


def coolant_axial_nodes(result: Result) -> NDArray[np.float64]:
    """Model z of the coolant grid's axial nodes (faces for steady; ends + centres otherwise)."""
    if isinstance(result, SteadyResult):
        return np.asarray(result.mesh.z_faces_m, dtype=np.float64)
    return solid_axial_nodes(result.mesh)


def cylindrical_grid(
    radii: NDArray[np.float64], theta: NDArray[np.float64], z_display: NDArray[np.float64]
) -> pv.StructuredGrid:
    """Structured grid on (r, θ, z) nodes; point order is r fastest, then θ, then z."""
    r, th, z = np.meshgrid(radii, theta, z_display, indexing="ij")
    return pv.StructuredGrid(r * np.cos(th), r * np.sin(th), z)


def coolant_grid(
    r_co: float, pitch: float, theta: NDArray[np.float64], z_display: NDArray[np.float64]
) -> pv.StructuredGrid:
    """Grid of the water between the clad surface (r_co) and the square boundary (±p/2)."""
    s, th, z = np.meshgrid(
        np.linspace(0.0, 1.0, COOLANT_RADIAL_NODES), theta, z_display, indexing="ij"
    )
    c, sn = np.cos(th), np.sin(th)
    r_square = (pitch / 2.0) / np.maximum(np.abs(c), np.abs(sn))
    r = (1.0 - s) * r_co + s * r_square
    return pv.StructuredGrid(r * c, r * sn, z)


def grid_point_values(values_zr: NDArray[np.float64], n_theta: int) -> NDArray[np.float64]:
    """Point values of a (r, θ, z) grid from per-(z, r) values (constant in θ)."""
    n_z, n_r = values_zr.shape
    full = np.broadcast_to(values_zr.T[:, None, :], (n_r, n_theta, n_z))
    return np.asarray(full.ravel(order="F"), dtype=np.float64)


def solid_values_K(t_cells_K: NDArray[np.float64]) -> NDArray[np.float64]:
    """(N_z + 2, N_r) node values from (N_z, N_r) cell values (end cells held at the ends)."""
    return np.vstack([t_cells_K[:1], t_cells_K, t_cells_K[-1:]])


def coolant_values_K(result: Result, index: int | None = None) -> NDArray[np.float64]:
    """Coolant temperature at :func:`coolant_axial_nodes` (K).

    Args:
        result: Steady or transient result.
        index: Transient snapshot index (default the last); ignored for steady results.
    """
    if isinstance(result, SteadyResult):
        return np.asarray(result.T_bulk_faces_K, dtype=np.float64)
    i = result.times_s.size - 1 if index is None else index
    cells = result.T_bulk_K[i]
    return np.concatenate(([result.inlet_temperature_K[i]], cells, [cells[-1]]))


def temperature_ranges_K(result: Result) -> tuple[tuple[float, float], tuple[float, float]]:
    """(solid range, coolant range) in K over the whole result (all snapshots)."""
    if isinstance(result, SteadyResult):
        lo = float(min(np.min(result.field.T_clad_K), np.min(result.field.T_fuel_K)))
        hi = float(np.max(result.field.T_fuel_K))
        c_lo = float(np.min(result.T_bulk_faces_K))
        c_hi = float(np.max(result.T_bulk_faces_K))
    else:
        lo = float(min(np.min(result.T_clad_K), np.min(result.T_fuel_K)))
        hi = float(np.max(result.T_fuel_K))
        c_lo = float(min(np.min(result.inlet_temperature_K), np.min(result.T_bulk_K)))
        c_hi = float(np.max(result.T_bulk_K))
    return (lo, max(hi, lo + 1.0)), (c_lo, max(c_hi, c_lo + 1.0))


# --- Pellets and illustrative parts ---------------------------------------------------------
def _revolve(profile_rz: list[tuple[float, float]], resolution: int, cutaway: bool) -> pv.PolyData:
    """Surface of revolution of an (r, z) polyline about the z axis (270° when cut away)."""
    points = np.array([(r, 0.0, z) for r, z in profile_rz], dtype=float)
    line = pv.MultipleLines(points)
    angle = 270.0 if cutaway else 360.0
    n = resolution * 3 // 4 if cutaway else resolution
    surface = line.extrude_rotate(resolution=n, angle=angle, capping=cutaway)
    return cast(pv.PolyData, surface.triangulate())


def pellet_stack(
    fuel_radius_m: float,
    length_m: float,
    *,
    axial_scale: float,
    detail: PelletDetail,
    resolution: int,
    cutaway: bool = False,
) -> pv.PolyData:
    """The UO₂ pellet stack (display coordinates).

    ``SINGLE`` draws one body; ``SEGMENTED`` and ``CHAMFERED`` draw ceil(L / h) pellets of the
    illustrative height h (the last one shortened to end at L).
    """
    rf = fuel_radius_m
    if detail is PelletDetail.SINGLE:
        top = length_m * axial_scale
        return _revolve([(0.0, 0.0), (rf, 0.0), (rf, top), (0.0, top)], resolution, cutaway)
    h = ILLUSTRATIVE_PELLET_HEIGHT_M
    n = math.ceil(length_m / h - 1e-9)

    def one(height_m: float) -> pv.PolyData:
        hz = height_m * axial_scale
        if detail is PelletDetail.CHAMFERED:
            c = min(ILLUSTRATIVE_PELLET_CHAMFER_M, 0.25 * rf)
            cz = min(c * axial_scale, 0.25 * hz)
            profile = [(0.0, 0.0), (rf - c, 0.0), (rf, cz), (rf, hz - cz), (rf - c, hz), (0.0, hz)]
        else:
            profile = [(0.0, 0.0), (rf, 0.0), (rf, hz), (0.0, hz)]
        return _revolve(profile, resolution, cutaway)

    regular = one(h)
    last_height = length_m - (n - 1) * h
    last = one(last_height) if not math.isclose(last_height, h) else regular
    pieces = [
        regular.translate((0.0, 0.0, k * h * axial_scale), inplace=False) for k in range(n - 1)
    ]
    pieces.append(last.translate((0.0, 0.0, (n - 1) * h * axial_scale), inplace=False))
    stack = pv.merge(pieces, merge_points=False)
    stack.field_data["pellet_count"] = np.array([n])
    return cast(pv.PolyData, stack)


def _spring(case: RadthermCase, axial_scale: float) -> pv.PolyData:
    g = case.geometry
    z0 = g.heated_length_m * axial_scale
    z1 = (g.heated_length_m + ILLUSTRATIVE_PLENUM_LENGTH_M) * axial_scale
    t = np.linspace(0.0, 2.0 * math.pi * SPRING_TURNS, SPRING_TURNS * 24)
    r = SPRING_RADIUS_FRACTION * g.fuel_radius_m
    pts = np.column_stack([r * np.cos(t), r * np.sin(t), z0 + (z1 - z0) * t / t[-1]])
    tube = pv.Spline(pts, len(pts)).tube(radius=0.06 * g.fuel_radius_m, n_sides=8)
    return cast(pv.PolyData, tube)


@dataclass(frozen=True)
class ChannelGeometry:
    """Channel meshes in display coordinates.

    Attributes:
        fuel, gap, clad, coolant: Structured grids (fuel/clad/coolant carry ``temperature_K``).
        pellets: Pellet stack surface (realistic mode).
        end_caps: Bottom and top end caps (illustrative length).
        plenum: Clad tube above the heated length (illustrative length).
        spring: Plenum spring (illustrative).
        axial_scale: Display z per model z.
        theta: Angular nodes used (rad).
    """

    fuel: pv.StructuredGrid
    gap: pv.StructuredGrid
    clad: pv.StructuredGrid
    coolant: pv.StructuredGrid
    pellets: pv.PolyData
    end_caps: pv.PolyData
    plenum: pv.PolyData
    spring: pv.PolyData
    axial_scale: float
    theta: NDArray[np.float64]


def build_channel(
    result: Result,
    *,
    axial_scale: float = DEFAULT_AXIAL_SCALE,
    resolution: int = 64,
    cutaway: bool = False,
    pellets: PelletDetail = PelletDetail.SEGMENTED,
    time_s: float | None = None,
) -> ChannelGeometry:
    """Build the channel meshes and map the temperatures of ``result`` (at ``time_s``)."""
    _check_axial_scale(axial_scale)
    case, mesh = result.case, result.mesh
    g = case.geometry
    theta = theta_nodes(resolution, cutaway=cutaway)
    z_solid = solid_axial_nodes(mesh) * axial_scale
    field = field_at(result, time_s)

    fuel = cylindrical_grid(mesh.r_fuel_m, theta, z_solid)
    fuel.point_data["temperature_K"] = grid_point_values(solid_values_K(field.T_fuel_K), theta.size)
    clad = cylindrical_grid(mesh.r_clad_m, theta, z_solid)
    clad.point_data["temperature_K"] = grid_point_values(solid_values_K(field.T_clad_K), theta.size)
    gap = cylindrical_grid(
        np.array([g.fuel_radius_m, g.clad_inner_radius_m]),
        theta,
        np.array([z_solid[0], z_solid[-1]]),
    )
    z_cool = coolant_axial_nodes(result) * axial_scale
    coolant = coolant_grid(g.clad_outer_radius_m, g.rod_pitch_m, theta, z_cool)
    coolant.point_data["temperature_K"] = grid_point_values(
        np.repeat(_coolant_now(result, time_s)[:, None], COOLANT_RADIAL_NODES, axis=1),
        theta.size,
    )

    length = g.heated_length_m
    cap = ILLUSTRATIVE_END_CAP_LENGTH_M * axial_scale
    plenum_top = (length + ILLUSTRATIVE_PLENUM_LENGTH_M) * axial_scale
    rco, rci = g.clad_outer_radius_m, g.clad_inner_radius_m
    bottom = _revolve([(0.0, -cap), (rco, -cap), (rco, 0.0), (0.0, 0.0)], resolution, cutaway)
    top = _revolve(
        [(0.0, plenum_top), (rco, plenum_top), (rco, plenum_top + cap), (0.0, plenum_top + cap)],
        resolution,
        cutaway,
    )
    plenum = _revolve(
        [
            (rci, length * axial_scale),
            (rco, length * axial_scale),
            (rco, plenum_top),
            (rci, plenum_top),
            (rci, length * axial_scale),
        ],
        resolution,
        cutaway,
    )
    return ChannelGeometry(
        fuel=fuel,
        gap=gap,
        clad=clad,
        coolant=coolant,
        pellets=pellet_stack(
            g.fuel_radius_m,
            length,
            axial_scale=axial_scale,
            detail=pellets,
            resolution=resolution,
            cutaway=cutaway,
        ),
        end_caps=pv.merge([bottom, top], merge_points=False),
        plenum=plenum,
        spring=_spring(case, axial_scale),
        axial_scale=axial_scale,
        theta=theta,
    )


def _snapshot_index(result: TransientResult, time_s: float | None) -> int:
    if time_s is None:
        return int(result.times_s.size - 1)
    return int(np.argmin(np.abs(result.times_s - time_s)))


def _coolant_now(result: Result, time_s: float | None) -> NDArray[np.float64]:
    if isinstance(result, SteadyResult):
        return coolant_values_K(result)
    field_at(result, time_s)  # validates the time range
    return coolant_values_K(result, _snapshot_index(result, time_s))


def exploded_offsets(case: RadthermCase) -> dict[str, tuple[float, float, float]]:
    """Per-layer translation for the exploded view: side by side along x = y.

    The layers keep their quarter cut facing the isometric camera (+x, −y) and are laid out
    across the screen, inside out. Each layer's bounding circle (its outer radius; the square
    subchannel's circumradius p/√2 for the coolant) clears the previous one by
    ``EXPLODE_MARGIN_PITCH · p``.
    """
    g = case.geometry
    outer = (
        g.fuel_radius_m,
        g.clad_inner_radius_m,
        g.clad_outer_radius_m,
        g.rod_pitch_m / math.sqrt(2.0),
    )
    margin = EXPLODE_MARGIN_PITCH * g.rod_pitch_m
    shifts = [0.0]
    for k in range(1, len(outer)):
        shifts.append(shifts[-1] + outer[k - 1] + outer[k] + margin)
    unit = 1.0 / math.sqrt(2.0)
    return {name: (s * unit, s * unit, 0.0) for name, s in zip(LAYERS, shifts, strict=True)}


def glow_rgb(
    temps_C: NDArray[np.float64],
    base_color: str,
    hottest_C: float,
    start_C: float = GLOW_START_C,
) -> NDArray[np.uint8]:
    """Blend ``base_color`` towards the blackbody-like glow colour above ``start_C``.

    The weight is w = clip((T − start)/(T_max − start), 0, 1); the glow colour runs over
    ``GLOW_COLOR_SPAN`` of the ``afmhot`` colormap with w.
    """
    t = np.asarray(temps_C, dtype=np.float64)
    span = hottest_C - start_C
    w = np.clip((t - start_C) / span, 0.0, 1.0) if span > 0.0 else np.zeros_like(t)
    lo, hi = GLOW_COLOR_SPAN
    glow = colormaps[GLOW_COLORMAP](lo + (hi - lo) * w)[:, :3]
    base = np.array(to_rgb(base_color))
    rgb = (1.0 - w)[:, None] * base + w[:, None] * glow
    return np.asarray(np.round(rgb * 255.0), dtype=np.uint8)


def _check_axial_scale(axial_scale: float) -> None:
    lo, hi = AXIAL_SCALE_RANGE
    if not lo <= axial_scale <= hi:
        raise ValueError(f"axial_scale must be in [{lo}, {hi}], got {axial_scale}")


# --- The scene ------------------------------------------------------------------------------
_THERMAL_LOOK = MaterialLook("thermal", "#FFFFFF", metallic=0.0, roughness=0.55, specular=0.2)
"""Non-metallic look for scalar-coloured surfaces, so the colours stay readable."""


class ChannelScene:
    """The 3D channel view on a PyVista plotter (no Qt; the GUI passes a ``QtInteractor``).

    Args:
        plotter: Target plotter (off-screen or interactive).
        result: Steady or transient result to display.
        quality: Requested quality; detection may only lower it.
        detect_quality: Probe the OpenGL capabilities (off in tests with stub plotters).
        mode: Initial colour mode.
        axial_scale: Display z per model z.
        unit: Temperature display unit.
        time_s: Transient snapshot time (default the last snapshot).
        simulated_rod: Lattice position of the simulated rod in the assembly context.
    """

    def __init__(
        self,
        plotter: pv.Plotter,
        result: Result,
        *,
        quality: QualityLevel = DEFAULT_QUALITY,
        detect_quality: bool = True,
        mode: ColorMode = ColorMode.THERMAL,
        axial_scale: float = DEFAULT_AXIAL_SCALE,
        unit: TemperatureUnit = TemperatureUnit.CELSIUS,
        time_s: float | None = None,
        simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
    ) -> None:
        _check_axial_scale(axial_scale)
        self.plotter: Any = plotter  # PyVista's decorated methods have broken stubs
        self.result = result
        self.case = result.case
        self.unit = unit
        self.mode = mode
        self.axial_scale = axial_scale
        self.simulated_rod = simulated_rod
        self.cutaway = False
        self.exploded = False
        self.assembly = False
        self.blueprint = False
        self.show_coolant = True
        self.slice_z_m: float | None = None
        self.theme: BlueprintTheme = BLUEPRINT
        self.time_s: float | None = None
        if isinstance(result, TransientResult):
            self.time_s = float(field_at(result, time_s).time_s)
        (s_lo, s_hi), (c_lo, c_hi) = temperature_ranges_K(result)
        self._solid_range_K = (s_lo, s_hi)
        self.solid_range = (float(unit.convert(s_lo)), float(unit.convert(s_hi)))
        self.coolant_range = (float(unit.convert(c_lo)), float(unit.convert(c_hi)))
        requested = quality
        if detect_quality:
            requested = choose_quality(quality, GLCapabilities.from_plotter(plotter))
        self.quality = requested
        self._actors: list[str] = []
        self._scalar_bars: list[str] = []
        self._live: list[tuple[pv.DataSet, str]] = []
        self._labels: dict[str, list[str]] = {}
        self._meshes: dict[str, pv.DataSet] = {}
        self.geometry: ChannelGeometry | None = None
        self.assembly_context: AssemblyContext | None = None
        self._rebuild()
        self.plotter.remove_all_lights()
        for light in three_point_lights(self.plotter.bounds):
            self.plotter.add_light(light)
        self.quality = apply_quality(
            self.plotter,
            self.quality,
            environment=environment_cubemap,
            scene_diagonal=self._diagonal(),
        )
        self.camera_to(CameraPreset.ISOMETRIC)

    # -- public API --------------------------------------------------------------------------
    @property
    def settings(self) -> Any:
        """The :class:`QualitySettings` in use."""
        return SETTINGS[self.quality]

    def set_mode(self, mode: ColorMode) -> None:
        """Switch the colour mode."""
        self.mode = mode
        self._rebuild()

    def set_cutaway(self, on: bool) -> None:
        """Quarter-section cutaway on or off."""
        self.cutaway = on
        self._rebuild()

    def set_exploded(self, on: bool) -> None:
        """Exploded view on or off (implies the cutaway)."""
        self.exploded = on
        self._rebuild()

    def set_assembly(self, on: bool) -> None:
        """17×17 assembly context on or off."""
        self.assembly = on
        self._rebuild()

    def set_blueprint(self, on: bool) -> None:
        """Blueprint 3D (wireframe + feature edges on blueprint blue) on or off."""
        self.blueprint = on
        self._rebuild()

    def set_coolant_visible(self, on: bool) -> None:
        """Show or hide the coolant volume (the flow animation hides it to show the particles).

        The coolant scalar bar stays: particles use the same colormap and range.
        """
        self.show_coolant = on
        if "coolant" in self.plotter.actors:
            self.plotter.actors["coolant"].SetVisibility(on)

    def set_axial_scale(self, axial_scale: float) -> None:
        """Change the display axial scale (rebuilds the geometry)."""
        _check_axial_scale(axial_scale)
        self.axial_scale = axial_scale
        self._rebuild()

    def set_slice(self, z_m: float | None) -> None:
        """Show the z-normal temperature slice at model height ``z_m`` (None hides it)."""
        if z_m is not None:
            length = self.case.geometry.heated_length_m
            if not 0.0 <= z_m <= length:
                raise ValueError(f"slice z = {z_m:g} m is outside the heated length [0, {length}]")
        self.slice_z_m = z_m
        self._draw_slice()

    def set_time(self, time_s: float) -> None:
        """Show the transient snapshot nearest ``time_s`` (arrays updated in place)."""
        if not isinstance(self.result, TransientResult):
            raise ValueError("set_time needs a transient result")
        field = field_at(self.result, time_s)
        self.time_s = float(field.time_s)
        geometry = self.geometry
        assert geometry is not None
        n_theta = geometry.theta.size
        geometry.fuel.point_data["temperature_K"] = grid_point_values(
            solid_values_K(field.T_fuel_K), n_theta
        )
        geometry.clad.point_data["temperature_K"] = grid_point_values(
            solid_values_K(field.T_clad_K), n_theta
        )
        geometry.coolant.point_data["temperature_K"] = grid_point_values(
            np.repeat(
                _coolant_now(self.result, self.time_s)[:, None], COOLANT_RADIAL_NODES, axis=1
            ),
            n_theta,
        )
        sources = {"fuel": geometry.fuel, "clad": geometry.clad, "coolant": geometry.coolant}
        for mesh, layer in self._live:
            self._paint(mesh, sources[layer], layer)
        self._draw_slice()
        self._draw_texts()

    def on_time_slider(self, value: float) -> None:
        """Slider callback: show the snapshot nearest ``value``."""
        self.set_time(float(value))

    def camera_to(self, preset: CameraPreset, *, frames: int = 0) -> list[CameraState]:
        """Move the camera to ``preset``.

        With ``frames = 0`` the camera jumps and the target state is returned; with
        ``frames > 1`` the eased transition states are returned for the caller's timer and the
        camera is not moved.
        """
        focus_z = self._hot_z()
        if preset is CameraPreset.TOP and self.slice_z_m is not None:
            focus_z = self.slice_z_m * self.axial_scale
        target = preset_state(
            preset,
            self.plotter.bounds,
            hot_z=focus_z,
            gap_radii=(self.case.geometry.fuel_radius_m, self.case.geometry.clad_outer_radius_m),
        )
        if frames <= 0:
            apply_camera(self.plotter, target)
            if preset is CameraPreset.TOP:
                self._section_clip(target)
            return [target]
        position, focal, up = self.plotter.camera_position
        current = CameraState(
            tuple(position), tuple(focal), tuple(up), float(self.plotter.camera.view_angle)
        )
        return transition(current, target, max(frames, 2))

    def _section_clip(self, state: CameraState) -> None:
        """Cut away everything above the focal plane, so the TOP view is a true section."""
        distance = float(np.linalg.norm(np.subtract(state.position, state.focal_point)))
        near = max(distance - SECTION_NEAR_FRACTION * self._diagonal(), 1e-6)
        _, far = self.plotter.camera.clipping_range
        self.plotter.camera.clipping_range = (near, max(far, distance * 2.0))

    def screenshot(self, path: Path | str, *, scale: int = 1) -> NDArray[np.uint8]:
        """Render and save a PNG at ``scale`` × the window size; return the image."""
        # Before show(), Plotter.render() is a no-op and screenshot() would reuse the last
        # frame; render the window directly so camera and data changes are captured.
        self.plotter.ren_win.Render()
        image = self.plotter.screenshot(str(path), scale=scale)
        return np.asarray(image, dtype=np.uint8)

    # -- building ----------------------------------------------------------------------------
    def _diagonal(self) -> float:
        b = np.asarray(self.plotter.bounds, dtype=float)
        return float(np.linalg.norm(b[1::2] - b[0::2])) or 1.0

    def _hot_z(self) -> float:
        field = field_at(self.result, self.time_s)
        return float(self.result.mesh.z_m[hottest_slice(field)]) * self.axial_scale

    def _add(self, name: str, mesh: pv.DataSet, **kwargs: Any) -> Any:
        actor = self.plotter.add_mesh(mesh, name=name, reset_camera=False, **kwargs)
        self._meshes[name] = mesh
        if name not in self._actors:
            self._actors.append(name)
        return actor

    def _clear(self) -> None:
        for name in self._actors:
            self.plotter.remove_actor(name, reset_camera=False, render=False)
        for title in self._scalar_bars:
            try:
                self.plotter.remove_scalar_bar(title, render=False)
            except (KeyError, StopIteration):
                _logger.debug("scalar bar %s already removed", title)
        self._actors = []
        self._scalar_bars = []
        self._live = []
        self._labels = {}
        self._meshes = {}

    def _rebuild(self) -> None:
        self._clear()
        settings = SETTINGS[self.quality]
        cut = self.cutaway or self.exploded
        self.geometry = build_channel(
            self.result,
            axial_scale=self.axial_scale,
            resolution=settings.angular_resolution,
            cutaway=cut,
            pellets=settings.pellets,
            time_s=self.time_s,
        )
        offsets = self._offsets()
        if self.blueprint:
            self._draw_blueprint(offsets)
        else:
            self.plotter.set_background(BACKGROUND, top=BACKGROUND_TOP)
            self._draw_layers(offsets)
        if self.assembly:
            self._draw_assembly()
        if self.exploded:
            self._draw_exploded_labels(offsets)
        self._draw_slice()
        self._draw_texts()
        if "coolant" in self.plotter.actors:
            self.plotter.actors["coolant"].SetVisibility(self.show_coolant)

    def _offsets(self) -> dict[str, tuple[float, float, float]]:
        if self.exploded:
            return exploded_offsets(self.case)
        return dict.fromkeys(LAYERS, (0.0, 0.0, 0.0))

    def _surface(self, grid: pv.DataSet, offset: tuple[float, float, float]) -> pv.PolyData:
        surface = grid.extract_surface(pass_pointid=True, algorithm="dataset_surface")
        if offset != (0.0, 0.0, 0.0):
            surface = surface.translate(offset, inplace=False)
        return surface

    def _paint(self, mesh: pv.DataSet, source: pv.DataSet, layer: str) -> None:
        """Copy the source grid's temperatures onto a rendered mesh (display unit / glow RGB)."""
        ids = np.asarray(mesh.point_data["vtkOriginalPointIds"])
        temps_K = np.asarray(source.point_data["temperature_K"])[ids]
        if self.mode is ColorMode.GLOW and layer in ("fuel", "clad"):
            base = UO2.color if layer == "fuel" else ZIRCALOY.color
            celsius = TemperatureUnit.CELSIUS
            hottest_C = float(celsius.convert(self._solid_range_K[1]))
            mesh.point_data["rgb"] = glow_rgb(celsius.convert(temps_K), base, hottest_C)
            mesh.set_active_scalars("rgb")
        else:
            mesh.point_data["temperature"] = self.unit.convert(temps_K)
            mesh.set_active_scalars("temperature")

    def _look(self, look: MaterialLook) -> dict[str, Any]:
        return mesh_kwargs(look, pbr=SETTINGS[self.quality].pbr)

    def _draw_layers(self, offsets: dict[str, tuple[float, float, float]]) -> None:
        g = self.geometry
        assert g is not None
        gap = self._surface(g.gap, offsets["gap"])
        self._add("gap", gap, **self._look(HELIUM_GAP))
        clad_shift = offsets["clad"]
        for name, part, look in (
            ("end_caps", g.end_caps, ZIRCALOY),
            ("plenum", g.plenum, ZIRCALOY),
            ("spring", g.spring, STEEL),
        ):
            self._add(name, part.translate(clad_shift, inplace=False), **self._look(look))
        if self.mode is ColorMode.REALISTIC:
            self._add(
                "fuel", g.pellets.translate(offsets["fuel"], inplace=False), **self._look(UO2)
            )
            self._add("clad", self._surface(g.clad, clad_shift), **self._look(ZIRCALOY))
            self._add("coolant", self._surface(g.coolant, offsets["coolant"]), **self._look(WATER))
            return
        for layer, grid, look in (("fuel", g.fuel, UO2), ("clad", g.clad, ZIRCALOY)):
            surface = self._surface(grid, offsets[layer])
            self._paint(surface, grid, layer)
            self._live.append((surface, layer))
            if self.mode is ColorMode.GLOW:
                kwargs = self._look(look)
                kwargs.pop("color")
                self._add(layer, surface, rgb=True, ambient=GLOW_AMBIENT, **kwargs)
            else:
                self._add(
                    layer,
                    surface,
                    cmap=COLORMAP,
                    clim=self.solid_range,
                    show_scalar_bar=False,
                    **self._look(_THERMAL_LOOK) | {"color": None},
                )
        if self.mode is ColorMode.THERMAL:
            self._bar("fuel", self.unit.label("T"))
        coolant = self._surface(g.coolant, offsets["coolant"])
        self._paint(coolant, g.coolant, "coolant")
        self._live.append((coolant, "coolant"))
        self._add(
            "coolant",
            coolant,
            cmap=COOLANT_COLORMAP,
            clim=self.coolant_range,
            show_scalar_bar=False,
            **self._look(_THERMAL_LOOK) | {"color": None, "opacity": THERMAL_COOLANT_OPACITY},
        )
        self._bar("coolant", self.unit.label("T_b"), position_y=0.55)

    def _bar(self, actor_name: str, title: str, *, position_y: float = 0.12) -> None:
        actor = self.plotter.actors[actor_name]
        self.plotter.add_scalar_bar(
            title=title,
            mapper=actor.mapper,
            vertical=True,
            position_x=0.88,
            position_y=position_y,
            height=0.35,
            width=0.06,
            color=TEXT_COLOR,
            title_font_size=TEXT_SIZE + 2,
            label_font_size=TEXT_SIZE,
            fmt="%.0f",
        )
        self._scalar_bars.append(title)

    def _draw_blueprint(self, offsets: dict[str, tuple[float, float, float]]) -> None:
        g = self.geometry
        assert g is not None
        theme = self.theme
        self.plotter.set_background(theme.background)
        parts: list[tuple[str, pv.DataSet]] = [
            ("fuel", self._surface(g.fuel, offsets["fuel"])),
            ("gap", self._surface(g.gap, offsets["gap"])),
            ("clad", self._surface(g.clad, offsets["clad"])),
            ("coolant", self._surface(g.coolant, offsets["coolant"])),
            ("end_caps", g.end_caps.translate(offsets["clad"], inplace=False)),
            ("plenum", g.plenum.translate(offsets["clad"], inplace=False)),
        ]
        for name, surface in parts:
            self._add(
                name,
                surface,
                style="wireframe",
                color=theme.dimension,
                opacity=0.25,
                lighting=False,
                line_width=0.5,
            )
            edges = surface.extract_feature_edges(feature_angle=30.0)
            self._add(f"{name}_edges", edges, color=theme.line, lighting=False, line_width=1.5)
        b = np.asarray(self.plotter.bounds, dtype=float)
        size = GRID_FLOOR_SIZE_FACTOR * float(max(b[1] - b[0], b[3] - b[2], b[5] - b[4]))
        floor = pv.Plane(
            center=((b[0] + b[1]) / 2.0, (b[2] + b[3]) / 2.0, b[4] - 0.02 * (b[5] - b[4])),
            direction=(0.0, 0.0, 1.0),
            i_size=size,
            j_size=size,
            i_resolution=GRID_FLOOR_RESOLUTION,
            j_resolution=GRID_FLOOR_RESOLUTION,
        )
        self._add(
            "grid_floor",
            floor,
            style="wireframe",
            color=theme.grid_color,
            lighting=False,
            line_width=0.5,
        )

    def _draw_assembly(self) -> None:
        context = build_assembly(
            self.case,
            axial_scale=self.axial_scale,
            simulated_rod=self.simulated_rod,
            resolution=max(SETTINGS[self.quality].angular_resolution // 3, 8),
        )
        self.assembly_context = context
        ghost = {"opacity": 0.22}
        if self.blueprint:
            for name, mesh in (
                ("assembly_rods", context.fuel_rods),
                ("assembly_guides", context.guide_tubes),
                ("assembly_instrument", context.instrument_tube),
                ("assembly_grids", context.spacer_grids),
                ("assembly_nozzles", context.nozzles),
            ):
                self._add(
                    name,
                    mesh.extract_feature_edges(feature_angle=30.0),
                    color=self.theme.line,
                    lighting=False,
                    opacity=0.5,
                )
        else:
            self._add("assembly_rods", context.fuel_rods, **self._look(ZIRCALOY) | ghost)
            self._add(
                "assembly_guides", context.guide_tubes, **self._look(STEEL) | {"opacity": 0.35}
            )
            self._add(
                "assembly_instrument",
                context.instrument_tube,
                **self._look(STEEL) | {"opacity": 0.35},
            )
            self._add(
                "assembly_grids", context.spacer_grids, **self._look(STEEL) | {"opacity": 0.5}
            )
            self._add("assembly_nozzles", context.nozzles, **self._look(STEEL) | {"opacity": 0.4})
        g = self.case.geometry
        half = g.rod_pitch_m / 2.0
        top = (g.heated_length_m + ILLUSTRATIVE_PLENUM_LENGTH_M) * self.axial_scale
        ring = pv.Box((-half, half, -half, half, top, top + 0.002 * half)).extract_feature_edges()
        self._add(
            "simulated_highlight", ring, color=HIGHLIGHT_COLOR, lighting=False, line_width=3.0
        )
        label_point = np.array([[0.0, 0.0, top + 2.0 * half]])
        self.plotter.add_point_labels(
            label_point,
            ["simulated rod (this model)"],
            name="simulated_label",
            text_color=HIGHLIGHT_COLOR,
            font_size=TEXT_SIZE,
            shape_opacity=0.0,
            show_points=False,
            always_visible=True,
        )
        self._actors.append("simulated_label")
        self._labels["simulated_label"] = ["simulated rod (this model)"]

    def _draw_exploded_labels(self, offsets: dict[str, tuple[float, float, float]]) -> None:
        g = self.case.geometry
        top = g.heated_length_m * self.axial_scale
        outer = {
            "fuel": g.fuel_radius_m,
            "gap": g.clad_inner_radius_m,
            "clad": g.clad_outer_radius_m,
            "coolant": g.rod_pitch_m / 2.0,
        }
        names = {
            "fuel": "UO2 fuel",
            "gap": "He gap",
            "clad": "Zircaloy cladding",
            "coolant": "coolant (water)",
        }
        points = np.array(
            [
                [
                    offsets[k][0],
                    offsets[k][1] - outer[k],
                    top * (1.0 + (i + 1) * EXPLODED_LABEL_STEP),
                ]
                for i, k in enumerate(LAYERS)
            ]
        )
        color = self.theme.line if self.blueprint else TEXT_COLOR
        self.plotter.add_point_labels(
            points,
            [names[k] for k in LAYERS],
            name="exploded_labels",
            text_color=color,
            font_size=TEXT_SIZE,
            shape_opacity=0.0,
            show_points=False,
            always_visible=True,
        )
        self._actors.append("exploded_labels")
        self._labels["exploded_labels"] = [names[k] for k in LAYERS]

    def _draw_slice(self) -> None:
        if "slice" in self._actors:
            self.plotter.remove_actor("slice", reset_camera=False, render=False)
            self._actors.remove("slice")
            self._meshes.pop("slice", None)
        if self.slice_z_m is None or self.geometry is None:
            return
        g = self.geometry
        z = self.slice_z_m * self.axial_scale
        offsets = self._offsets()
        pieces = []
        for layer, grid in (("fuel", g.fuel), ("clad", g.clad), ("coolant", g.coolant)):
            cut = grid.slice(normal="z", origin=(0.0, 0.0, z))
            values = np.asarray(cut.point_data["temperature_K"])
            cut.point_data["temperature"] = self.unit.convert(values)
            pieces.append(cut.translate(offsets[layer], inplace=False))
        merged = pv.merge(pieces, merge_points=False)
        self._add(
            "slice",
            merged,
            scalars="temperature",
            cmap=COLORMAP,
            clim=self.solid_range,
            show_scalar_bar=False,
            lighting=False,
        )

    def slice_mesh(self) -> pv.DataSet | None:
        """The current slice mesh (None when no slice is shown)."""
        return self._meshes.get("slice")

    def mesh(self, name: str) -> pv.DataSet:
        """The mesh shown by actor ``name`` (the scene's own object, updated in place).

        Raises:
            KeyError: If no such actor is shown.
        """
        return self._meshes[name]

    def _draw_texts(self) -> None:
        color = self.theme.line if self.blueprint else TEXT_COLOR
        self.plotter.add_text(
            NOT_CFD_LABEL,
            position="lower_left",
            font_size=TEXT_SIZE,
            color=color,
            name="not_cfd_label",
        )
        ratio = 1.0 / self.axial_scale
        scale_note = (
            "axial scale 1:1 (true)"
            if math.isclose(ratio, 1.0)
            else f"axial scale 1:{ratio:g} (radii true)"
        )
        self.plotter.add_text(
            scale_note,
            position="lower_right",
            font_size=TEXT_SIZE,
            color=color,
            name="axial_scale_label",
        )
        self._labels["not_cfd_label"] = [NOT_CFD_LABEL]
        self._labels["axial_scale_label"] = [scale_note]
        names = ["not_cfd_label", "axial_scale_label"]
        if self.time_s is not None:
            self.plotter.add_text(
                f"t = {self.time_s:.2f} s",
                position="upper_left",
                font_size=TEXT_SIZE + 2,
                color=color,
                name="time_label",
            )
            names.append("time_label")
            self._labels["time_label"] = [f"t = {self.time_s:.2f} s"]
        if self.assembly:
            self.plotter.add_text(
                ASSEMBLY_LABEL,
                position="upper_right",
                font_size=TEXT_SIZE,
                color=color,
                name="assembly_label",
            )
            names.append("assembly_label")
            self._labels["assembly_label"] = [ASSEMBLY_LABEL]
        elif "assembly_label" in self.plotter.actors:
            self.plotter.remove_actor("assembly_label", reset_camera=False, render=False)
            self._labels.pop("assembly_label", None)
        for name in names:
            if name not in self._actors:
                self._actors.append(name)

    def texts(self) -> list[str]:
        """Text of every on-screen label (for tests and accessibility)."""
        return [text for name in self._actors for text in self._labels.get(name, [])]


def add_time_slider(scene: ChannelScene) -> Any:
    """Add a VTK slider over the transient's snapshot times that calls ``scene.set_time``."""
    if not isinstance(scene.result, TransientResult):
        raise ValueError("a time slider needs a transient result")
    times = scene.result.times_s
    return scene.plotter.add_slider_widget(
        scene.on_time_slider,
        rng=(float(times[0]), float(times[-1])),
        value=scene.time_s,
        title="t (s)",
        pointa=(0.25, 0.92),
        pointb=(0.75, 0.92),
        style="modern",
        color=TEXT_COLOR,
        fmt="%.1f",
    )
