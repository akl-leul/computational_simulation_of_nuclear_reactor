"""Darcy friction factor and channel pressure drop (eqs. 9, 11).

Owner: Imran N. Abajebal.

Friction factor (Darcy):
    laminar   Re < 2 300:   f = 64 / Re
    turbulent Re ≥ 4 000:   Colebrook  1/√f = −2 log₁₀(ε/(3.7 D_h) + 2.51/(Re √f)),
                            fixed-point iteration on x = 1/√f from the Haaland start
                            1/√f = −1.8 log₁₀[(ε/D_h/3.7)^1.11 + 6.9/Re]
    2 300 ≤ Re < 4 000:     linear blend in Re between 64/2300 and Colebrook(4000)

Colebrook validity: ε/D_h < 0.05 (enforced in the configuration), 4 000 ≤ Re ≤ 10⁸.

Pressure drop (Pa, positive = pressure decrease from inlet plenum to outlet plenum, upward flow):
    friction   Σ_cells f Δz/D_h · ρu²/2
    local      K_in ρ₀u₀²/2 + K_out ρ_N u_N²/2 + Σ_grids K_grid ρ_c u_c²/2 (c = containing cell)
    elevation  Σ_cells ρ g Δz
The configured system pressure is the inlet-plenum pressure. The face pressures start at
p(0) = P − ΔP_in and fall by each cell's friction, elevation and grid losses; the outlet loss is
applied after the last face.
"""

from __future__ import annotations

import math

import numpy as np
from numpy.typing import ArrayLike

from radtherm.config.constants import GRAVITY_M_S2
from radtherm.config.operating import LocalLosses
from radtherm.domain._arrays import FloatArray
from radtherm.domain.results import PressureDrop
from radtherm.physics.fluid_dynamics import RE_LAMINAR_MAX, positive_array
from radtherm.physics.heat_transfer import CorrelationReport
from radtherm.utils.exceptions import ConvergenceError, PhysicsRangeError

__all__ = [
    "COLEBROOK_MAX_ITER",
    "COLEBROOK_RE_MAX",
    "COLEBROOK_RE_MIN",
    "COLEBROOK_TOL",
    "LAMINAR_FRICTION_CONSTANT",
    "colebrook",
    "darcy_friction_factor",
    "haaland",
    "pressure_drop",
    "spacer_grid_positions",
]

#: f = 64 / Re in laminar flow.
LAMINAR_FRICTION_CONSTANT = 64.0
#: Lower Re bound of the Colebrook branch (upper end of the friction transition band).
COLEBROOK_RE_MIN = 4000.0
#: Upper Re bound of the Colebrook validity range (warning above).
COLEBROOK_RE_MAX = 1.0e8
#: Convergence tolerance on x = 1/√f (relative) and iteration limit.
COLEBROOK_TOL = 1.0e-12
COLEBROOK_MAX_ITER = 50

_CB_A = 2.0
_CB_ROUGH_DIV = 3.7
_CB_RE_COEF = 2.51
_HA_A = 1.8
_HA_EXP = 1.11
_HA_RE_COEF = 6.9

NAME_LAMINAR = "f: laminar 64/Re"
NAME_COLEBROOK = "f: Colebrook (Haaland start, fixed-point iteration)"
NAME_F_BLEND = "f: linear blend 64/Re → Colebrook (transition)"


def _check_roughness(rel_roughness: float) -> float:
    if not (math.isfinite(rel_roughness) and rel_roughness >= 0.0):
        raise PhysicsRangeError(f"relative roughness must be ≥ 0 (got {rel_roughness})")
    return float(rel_roughness)


def haaland(re: ArrayLike, rel_roughness: float) -> FloatArray:
    """Haaland explicit friction factor (Darcy), used as the Colebrook starting value."""
    r = positive_array("Reynolds number", re)
    e = _check_roughness(rel_roughness)
    x = -_HA_A * np.log10((e / _CB_ROUGH_DIV) ** _HA_EXP + _HA_RE_COEF / r)
    return np.asarray(1.0 / (x * x), dtype=np.float64)


def colebrook(
    re: ArrayLike,
    rel_roughness: float,
    *,
    tol: float = COLEBROOK_TOL,
    max_iter: int = COLEBROOK_MAX_ITER,
) -> FloatArray:
    """Colebrook–White friction factor (Darcy) by fixed-point iteration on x = 1/√f.

    Args:
        re: Reynolds numbers (> 0).
        rel_roughness: ε / D_h (≥ 0).
        tol: Relative tolerance on x.
        max_iter: Maximum number of iterations.

    Raises:
        ConvergenceError: If the iteration has not converged after ``max_iter`` steps.
    """
    r = positive_array("Reynolds number", re)
    e = _check_roughness(rel_roughness)
    x = 1.0 / np.sqrt(haaland(r, e))
    residual = math.inf
    for _ in range(max_iter):
        x_new = -_CB_A * np.log10(e / _CB_ROUGH_DIV + _CB_RE_COEF * x / r)
        residual = float(np.max(np.abs(x_new - x) / np.abs(x_new)))
        x = x_new
        if residual <= tol:
            return np.asarray(1.0 / (x * x), dtype=np.float64)
    raise ConvergenceError(
        "Colebrook iteration did not converge",
        iterations=max_iter,
        residual=residual,
        tolerance=tol,
    )


def darcy_friction_factor(
    re: ArrayLike, rel_roughness: float
) -> tuple[FloatArray, CorrelationReport]:
    """Darcy friction factor by regime, continuous through the 2 300–4 000 band.

    Returns:
        ``(f, report)`` with f at least 1-D.
    """
    r = np.atleast_1d(positive_array("Reynolds number", re))
    e = _check_roughness(rel_roughness)
    lam = r < RE_LAMINAR_MAX
    turb = r >= COLEBROOK_RE_MIN
    trans = ~(lam | turb)

    f = np.empty(r.shape, dtype=np.float64)
    f[lam] = LAMINAR_FRICTION_CONSTANT / r[lam]
    if np.any(turb):
        f[turb] = colebrook(r[turb], e)
    names: list[str] = []
    warnings: list[str] = []
    if np.any(lam):
        names.append(NAME_LAMINAR)
    if np.any(turb):
        names.append(NAME_COLEBROOK)
    if np.any(trans):
        f_lo = LAMINAR_FRICTION_CONSTANT / RE_LAMINAR_MAX
        f_hi = float(colebrook(COLEBROOK_RE_MIN, e))
        w = (r[trans] - RE_LAMINAR_MAX) / (COLEBROOK_RE_MIN - RE_LAMINAR_MAX)
        f[trans] = (1.0 - w) * f_lo + w * f_hi
        names.append(NAME_F_BLEND)
        warnings.append(
            f"transitional flow ({RE_LAMINAR_MAX:g} ≤ Re < {COLEBROOK_RE_MIN:g}) in "
            f"{int(trans.sum())} cell(s): friction factor linearly blended, uncertain"
        )
    if np.any(r > COLEBROOK_RE_MAX):
        warnings.append(
            f"Re above the Colebrook range ({COLEBROOK_RE_MAX:g}): max Re = {float(np.max(r)):.4g}"
        )
    return f, CorrelationReport(tuple(names), tuple(warnings))


def spacer_grid_positions(losses: LocalLosses, heated_length_m: float) -> tuple[float, ...]:
    """Spacer-grid axial positions: the configured ones, or evenly at (i + ½) L / n."""
    if losses.spacer_grid_positions_m:
        return tuple(losses.spacer_grid_positions_m)
    n = losses.spacer_grid_count
    return tuple((i + 0.5) * heated_length_m / n for i in range(n))


def pressure_drop(
    z_faces_m: ArrayLike,
    density_kg_m3: ArrayLike,
    velocity_m_s: ArrayLike,
    friction_factor: ArrayLike,
    hydraulic_diameter_m: float,
    losses: LocalLosses,
    system_pressure_Pa: float,
    *,
    gravity_m_s2: float = GRAVITY_M_S2,
) -> tuple[PressureDrop, FloatArray]:
    """Channel pressure drop split into friction, local and elevation terms (eq. 11).

    Args:
        z_faces_m: Axial cell faces (n + 1,), strictly ascending, from the channel inlet.
        density_kg_m3: Cell densities (n,).
        velocity_m_s: Cell velocities (n,).
        friction_factor: Cell Darcy friction factors (n,).
        hydraulic_diameter_m: D_h (m).
        losses: Local loss coefficients and spacer-grid layout.
        system_pressure_Pa: Inlet-plenum pressure P (Pa).
        gravity_m_s2: Gravitational acceleration (upward flow).

    Returns:
        ``(PressureDrop, p_faces)``; ``p_faces`` (n + 1,) is the pressure at each face (Pa).

    Raises:
        PhysicsRangeError: On inconsistent shapes, non-physical inputs, a grid outside the
            channel or a non-positive pressure anywhere in the profile.
    """
    z = np.asarray(z_faces_m, dtype=np.float64)
    if z.ndim != 1 or z.size < 2 or not np.all(np.isfinite(z)) or np.any(np.diff(z) <= 0.0):
        raise PhysicsRangeError("z_faces_m must be a strictly ascending 1-D array of ≥ 2 faces")
    n = z.size - 1
    rho = positive_array("density", density_kg_m3)
    u = positive_array("velocity", velocity_m_s)
    f = positive_array("friction factor", friction_factor)
    for name, arr in (("density", rho), ("velocity", u), ("friction factor", f)):
        if arr.shape != (n,):
            raise PhysicsRangeError(f"{name} has shape {arr.shape}, expected ({n},)")
    d_h = float(positive_array("hydraulic diameter", hydraulic_diameter_m))
    p_sys = float(positive_array("system pressure", system_pressure_Pa))
    g = float(positive_array("gravity", gravity_m_s2))

    dz = np.diff(z)
    dyn = 0.5 * rho * u * u
    friction = f * dz / d_h * dyn
    elevation = rho * g * dz
    grids = np.zeros(n)
    k_grid = losses.spacer_grid_loss_coefficient
    if losses.spacer_grid_count > 0 and k_grid > 0.0:
        length = float(z[-1] - z[0])
        for pos in spacer_grid_positions(losses, length):
            z_abs = z[0] + pos
            if not (z[0] <= z_abs <= z[-1]):
                raise PhysicsRangeError(
                    f"spacer grid at {pos} m lies outside the channel [0, {length}] m"
                )
            cell = min(int(np.searchsorted(z, z_abs, side="right")) - 1, n - 1)
            grids[cell] += k_grid * dyn[cell]
    inlet = losses.inlet_loss_coefficient * dyn[0]
    outlet = losses.outlet_loss_coefficient * dyn[-1]

    p_faces = np.empty(n + 1)
    p_faces[0] = p_sys - inlet
    p_faces[1:] = p_faces[0] - np.cumsum(friction + elevation + grids)
    if p_faces[-1] - outlet <= 0.0:  # the profile is monotonically decreasing
        raise PhysicsRangeError(
            "pressure drop exceeds the system pressure (non-positive pressure in the channel)"
        )

    fric_total = float(friction.sum())
    local_total = float(inlet + outlet + grids.sum())
    elev_total = float(elevation.sum())
    drop = PressureDrop(
        friction_Pa=fric_total,
        local_Pa=local_total,
        elevation_Pa=elev_total,
        total_Pa=fric_total + local_total + elev_total,
    )
    p_faces.setflags(write=False)
    return drop, p_faces
