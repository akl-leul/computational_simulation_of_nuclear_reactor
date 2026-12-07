"""Sparse assembly of the radial conduction system for many axial slices.

Owner: Mulisa T. Chali.

Unknowns per slice, ordered [fuel nodes 0..N_f−1, clad nodes 0..N_c−1]. Each node balance,
per unit length (W/m), is

    Σ_faces G (T_i − T_nb) + [G_conv (T_i − T_b) at the clad outer node] = S_i

with G the face conductances (fuel, then the gap link fuel-surface ↔ clad-inner, then cladding),
G_conv = 2π r_co h and S_i = q''' V_i in fuel nodes. The matrix of n slices is block diagonal
with symmetric tridiagonal blocks.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy import sparse

from radtherm.config.materials import Materials
from radtherm.physics.cladding_conduction import clad_face_conductances
from radtherm.physics.fuel_conduction import FloatArray, fuel_face_conductances, fuel_heat_sources
from radtherm.physics.gap_heat_transfer import gap_conductance_per_length
from radtherm.solver.spatial_grid import RadialGrid
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = [
    "RadialInputs",
    "TransientCoefficients",
    "assemble_radial_steady",
    "link_conductances",
    "prepare_inputs",
    "solid_capacities",
    "transient_matrix",
    "transient_rhs",
]

RadialInputs = tuple[FloatArray, FloatArray, FloatArray]


def prepare_inputs(q3_W_m3: ArrayLike, h_W_m2K: ArrayLike, T_bulk_K: ArrayLike) -> RadialInputs:
    """Broadcast slice inputs to 1-D arrays of a common length n and check their ranges.

    Raises:
        PhysicsRangeError: On shape mismatch, non-finite values, q''' < 0, h ≤ 0 or T_b ≤ 0.
    """
    try:
        q3, h, t_b = np.broadcast_arrays(
            np.atleast_1d(np.asarray(q3_W_m3, dtype=np.float64)),
            np.atleast_1d(np.asarray(h_W_m2K, dtype=np.float64)),
            np.atleast_1d(np.asarray(T_bulk_K, dtype=np.float64)),
        )
    except ValueError as exc:
        raise PhysicsRangeError(f"slice inputs have incompatible shapes: {exc}") from exc
    if q3.ndim != 1:
        raise PhysicsRangeError("slice inputs must be scalars or 1-D arrays")
    for name, arr in (("q'''", q3), ("h", h), ("T_bulk", t_b)):
        if not np.all(np.isfinite(arr)):
            raise PhysicsRangeError(f"{name} contains non-finite values")
    if np.any(q3 < 0.0):
        raise PhysicsRangeError("volumetric heat rate must be ≥ 0")
    if np.any(h <= 0.0):
        raise PhysicsRangeError("heat-transfer coefficient must be > 0")
    if np.any(t_b <= 0.0):
        raise PhysicsRangeError("bulk temperature must be > 0 K")
    return q3.copy(), h.copy(), t_b.copy()


def link_conductances(grid: RadialGrid, materials: Materials) -> FloatArray:
    """Conductances of the N − 1 links within one slice: fuel faces, gap, clad faces (W/(m·K))."""
    g_fuel = fuel_face_conductances(
        grid.r_fuel_m, grid.fuel_faces_m, materials.fuel.conductivity_W_mK
    )
    g_gap = gap_conductance_per_length(grid.fuel_radius_m, materials.gap.conductance_W_m2K)
    g_clad = clad_face_conductances(
        grid.r_clad_m, grid.clad_faces_m, materials.cladding.conductivity_W_mK
    )
    return np.concatenate((g_fuel, [g_gap], g_clad))


def assemble_radial_steady(
    grid: RadialGrid,
    materials: Materials,
    q3_W_m3: ArrayLike,
    h_W_m2K: ArrayLike,
    T_bulk_K: ArrayLike,
) -> tuple[sparse.csr_matrix, FloatArray]:
    """Assemble the steady radial system A T = b for n slices.

    Args:
        grid: Radial grid.
        materials: Material properties (k_f, k_c, h_gap are used).
        q3_W_m3: Volumetric heat rate per slice (scalar or (n,)), W/m³.
        h_W_m2K: Convective coefficient per slice, W/(m²·K).
        T_bulk_K: Coolant bulk temperature per slice, K.

    Returns:
        (A, b) with A in CSR format, shape (n·N, n·N), and b of length n·N.
    """
    q3, h, t_b = prepare_inputs(q3_W_m3, h_W_m2K, T_bulk_K)
    n_slices = q3.size
    n = grid.n_nodes
    links = link_conductances(grid, materials)

    diag_block = np.zeros(n)
    diag_block[:-1] += links
    diag_block[1:] += links
    g_conv = 2.0 * math.pi * grid.clad_outer_radius_m * h  # (n_slices,)

    diag = np.tile(diag_block, n_slices)
    outer = np.arange(n_slices) * n + (n - 1)
    diag[outer] += g_conv

    off = np.tile(np.concatenate((-links, [0.0])), n_slices)[:-1]
    matrix = sparse.diags([off, diag, off], [-1, 0, 1], format="csr")

    rhs = np.zeros((n_slices, n))
    rhs[:, : grid.n_fuel] = fuel_heat_sources(grid.fuel_volumes_m2, q3)
    rhs[:, -1] += g_conv * t_b
    return matrix, rhs.ravel()


# --------------------------------------------------------------------------- transient (Phase 06)
@dataclass(frozen=True, eq=False)
class TransientCoefficients:
    """Per-cell coefficients of one backward-Euler step ((N_z,) arrays, per unit length).

    Attributes:
        h_W_m2K: Convective coefficient h_i.
        coolant_capacity_J_mK: ρ A c_p of the coolant in cell i (J/(m·K)).
        flow_capacity_W_K: ṁ c_p,i (W/K).
        dz_m: Axial cell lengths Δz_i.
        dt_s: Time step Δt.
    """

    h_W_m2K: FloatArray
    coolant_capacity_J_mK: FloatArray
    flow_capacity_W_K: FloatArray
    dz_m: FloatArray
    dt_s: float

    def key(self) -> tuple[float, bytes, bytes, bytes, bytes]:
        """Hashable identity of the matrix these coefficients produce (for LU reuse)."""
        return (
            self.dt_s,
            np.ascontiguousarray(self.h_W_m2K, dtype=np.float64).tobytes(),
            np.ascontiguousarray(self.coolant_capacity_J_mK, dtype=np.float64).tobytes(),
            np.ascontiguousarray(self.flow_capacity_W_K, dtype=np.float64).tobytes(),
            np.ascontiguousarray(self.dz_m, dtype=np.float64).tobytes(),
        )


def solid_capacities(grid: RadialGrid, materials: Materials) -> FloatArray:
    """ρ c_p V per unit length of each solid node of a slice (J/(m·K)), fuel then cladding."""
    fuel = materials.fuel.density_kg_m3 * materials.fuel.specific_heat_J_kgK * grid.fuel_volumes_m2
    clad = (
        materials.cladding.density_kg_m3
        * materials.cladding.specific_heat_J_kgK
        * grid.clad_volumes_m2
    )
    return np.concatenate((fuel, clad))


def _checked(coef: TransientCoefficients) -> tuple[FloatArray, FloatArray, FloatArray, FloatArray]:
    h = np.asarray(coef.h_W_m2K, dtype=np.float64)
    nz = h.size
    out = []
    for name, values in (
        ("h", h),
        ("coolant capacity", coef.coolant_capacity_J_mK),
        ("flow capacity", coef.flow_capacity_W_K),
        ("dz", coef.dz_m),
    ):
        arr = np.asarray(values, dtype=np.float64)
        if arr.shape != (nz,) or not np.all(np.isfinite(arr)) or np.any(arr <= 0.0):
            raise PhysicsRangeError(f"{name} must be a positive finite ({nz},) array")
        out.append(arr)
    if not (math.isfinite(coef.dt_s) and coef.dt_s > 0.0):
        raise PhysicsRangeError(f"time step must be > 0 (got {coef.dt_s} s)")
    return out[0], out[1], out[2], out[3]


def transient_matrix(
    grid: RadialGrid, materials: Materials, coef: TransientCoefficients
) -> sparse.csc_matrix:
    """Backward-Euler matrix of the coupled channel (solids of every slice + coolant cells).

    Unknowns per slice i: N_f fuel nodes, N_c cladding nodes, then the coolant cell T_b,i
    (block size B = N_f + N_c + 1). Equations are per unit length (W/m):

    * solids: C_j/Δt T_j + Σ G (T_j − T_nb) + [outer] G_conv (T_co − T_b,i)
      = q''' V_j [fuel] + C_j/Δt T_j^n
    * coolant: (ρAc_p/Δt + ṁc_p/Δz + G_conv) T_b,i − G_conv T_co,i − ṁc_p/Δz T_b,i−1
      = ρAc_p/Δt T_b,i^n, plus ṁc_p/Δz T_in in the first cell

    Raises:
        PhysicsRangeError: For non-positive Δt, h, capacities, flow capacity or cell lengths.
    """
    h, cap_b, mcp, dz = _checked(coef)
    nz = h.size
    n = grid.n_nodes
    block = n + 1
    size = nz * block
    links = link_conductances(grid, materials)
    g_conv = 2.0 * math.pi * grid.clad_outer_radius_m * h

    diag = np.zeros((nz, block))
    diag[:, :n] = solid_capacities(grid, materials) / coef.dt_s
    diag[:, : n - 1] += links
    diag[:, 1:n] += links
    diag[:, n - 1] += g_conv
    diag[:, n] = cap_b / coef.dt_s + mcp / dz + g_conv

    base = np.arange(nz)[:, None] * block
    link_rows = (base + np.arange(n - 1)).ravel()
    outer = base[:, 0] + n - 1
    coolant = base[:, 0] + n
    rows = [np.arange(size), link_rows, link_rows + 1, outer, coolant, coolant[1:]]
    cols = [np.arange(size), link_rows + 1, link_rows, coolant, outer, coolant[:-1]]
    vals = [
        diag.ravel(),
        np.tile(-links, nz),
        np.tile(-links, nz),
        -g_conv,
        -g_conv,
        -(mcp / dz)[1:],
    ]
    matrix = sparse.coo_matrix(
        (np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(size, size)
    )
    return sparse.csc_matrix(matrix)


def transient_rhs(
    grid: RadialGrid,
    materials: Materials,
    coef: TransientCoefficients,
    q3_W_m3: ArrayLike,
    inlet_temperature_K: float,
    T_old: ArrayLike,
) -> FloatArray:
    """Right-hand side of :func:`transient_matrix` for sources at t^{n+1} and state T^n.

    Args:
        grid: Radial grid.
        materials: Materials (solid ρ, c_p).
        coef: Step coefficients.
        q3_W_m3: Cell volumetric heat rate at t^{n+1} (N_z,).
        inlet_temperature_K: T_in(t^{n+1}).
        T_old: State at t^n, shape (N_z, N_f + N_c + 1).
    """
    _, cap_b, mcp, dz = _checked(coef)
    q3 = np.asarray(q3_W_m3, dtype=np.float64)
    nz = cap_b.size
    n = grid.n_nodes
    old = np.asarray(T_old, dtype=np.float64)
    if old.shape != (nz, n + 1) or q3.shape != (nz,):
        raise PhysicsRangeError(
            f"T_old {old.shape} / q''' {q3.shape} do not match ({nz}, {n + 1}) / ({nz},)"
        )
    rhs = np.zeros((nz, n + 1))
    rhs[:, :n] = solid_capacities(grid, materials) / coef.dt_s * old[:, :n]
    rhs[:, : grid.n_fuel] += fuel_heat_sources(grid.fuel_volumes_m2, q3)
    rhs[:, n] = cap_b / coef.dt_s * old[:, n]
    rhs[0, n] += mcp[0] / dz[0] * inlet_temperature_K
    return np.asarray(rhs.ravel(), dtype=np.float64)
