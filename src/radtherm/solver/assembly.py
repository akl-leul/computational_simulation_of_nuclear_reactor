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

import numpy as np
from numpy.typing import ArrayLike
from scipy import sparse

from radtherm.config.materials import Materials
from radtherm.physics.cladding_conduction import clad_face_conductances
from radtherm.physics.fuel_conduction import FloatArray, fuel_face_conductances, fuel_heat_sources
from radtherm.physics.gap_heat_transfer import gap_conductance_per_length
from radtherm.solver.spatial_grid import RadialGrid
from radtherm.utils.exceptions import PhysicsRangeError

__all__ = ["RadialInputs", "assemble_radial_steady", "link_conductances", "prepare_inputs"]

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
