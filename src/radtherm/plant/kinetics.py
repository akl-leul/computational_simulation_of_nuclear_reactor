"""Point kinetics (eq. P1–P2), one backward-Euler step, and analytical references.

    dn/dt   = ((ρ − β)/Λ) n + Σ λ_i c_i
    dc_i/dt = (β_i/Λ) n − λ_i c_i                         (i = 1…G, G = 6 or 1)

n is the fission power relative to full power; c_i are normalised so the equilibrium at n = 1
is c_i = β_i/(Λ λ_i). One implicit Euler step with ρ held over the step is exact to solve: c_i
is eliminated, which leaves one linear equation for n (no matrix needed):

    c_i⁺ = (c_i + Δt β_i/Λ n⁺) / (1 + Δt λ_i)
    n⁺ [1 − Δt(ρ − β)/Λ − Σ Δt² λ_i β_i / (Λ (1 + Δt λ_i))] = n + Σ Δt λ_i c_i / (1 + Δt λ_i)

The scheme is L-stable for decaying modes, so the prompt mode (Λ/β ≈ 3 ms ≪ Δt = 20 ms) is
damped, not resolved. A *growing* mode needs ω Δt < 1 (ω the inhour root): at the runtime step of
20 ms this holds up to ρ = 0.95 $ (tested). A longer step for a fast power rise would give a
negative n⁺, which is reported as a range error, never returned. First order in time (PV7).
Valid while n ≥ 0 and ρ < β (below prompt critical).

Owner: Geleta S. Jarso.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq

from radtherm.utils.exceptions import PlantRangeError

__all__ = [
    "equilibrium_precursors",
    "inhour_omega_per_s",
    "kinetics_step",
    "one_group_solution",
    "prompt_jump_ratio",
]

FloatArray = NDArray[np.float64]

_PROMPT_CRITICAL_MARGIN = 1.0e-9
_INHOUR_BRACKET_SCALE = 1.0e-12


def equilibrium_precursors(
    n: float, beta_i: Sequence[float], lambda_i: Sequence[float], generation_time_s: float
) -> FloatArray:
    """c_i = β_i n / (Λ λ_i): the precursors in equilibrium with a constant n."""
    return np.asarray(beta_i) * n / (generation_time_s * np.asarray(lambda_i))


def kinetics_step(
    n: float,
    c: FloatArray,
    rho: float,
    dt_s: float,
    beta_i: Sequence[float],
    lambda_i: Sequence[float],
    generation_time_s: float,
) -> tuple[float, FloatArray]:
    """One backward-Euler step of eq. P1–P2 with ρ constant over the step.

    Args:
        n: Relative fission power at the start of the step (-).
        c: Precursors at the start (normalised, see the module docstring).
        rho: Reactivity over the step (Δk/k).
        dt_s: Step (s).
        beta_i: Delayed-neutron group fractions (-).
        lambda_i: Group decay constants (1/s).
        generation_time_s: Λ (s).

    Returns:
        (n⁺, c⁺).

    Raises:
        PlantRangeError: If ρ reaches β (prompt critical) or n would turn negative.
    """
    b = np.asarray(beta_i, dtype=np.float64)
    lam = np.asarray(lambda_i, dtype=np.float64)
    beta = float(b.sum())
    if rho >= beta - _PROMPT_CRITICAL_MARGIN:
        raise PlantRangeError(
            f"reactivity {rho / beta:.3f} $ reaches prompt critical: outside the point-kinetics "
            "model of this plant"
        )
    lam_c = dt_s * lam / (1.0 + dt_s * lam)
    lhs = (
        1.0
        - dt_s * (rho - beta) / generation_time_s
        - float(np.sum(lam_c * dt_s * b / generation_time_s))
    )
    rhs = n + float(np.sum(lam_c * c))
    n_new = rhs / lhs
    if not n_new >= 0.0:
        raise PlantRangeError(f"fission power turned negative ({n_new:.3e})")
    c_new = (c + dt_s * b / generation_time_s * n_new) / (1.0 + dt_s * lam)
    return n_new, c_new


def prompt_jump_ratio(rho: float, beta: float) -> float:
    """One-group prompt jump n⁺/n₀ = β/(β − ρ)."""
    return beta / (beta - rho)


def one_group_solution(
    t_s: float | FloatArray, rho: float, beta: float, lam: float, generation_time_s: float
) -> float | FloatArray:
    """Exact one-group response to a reactivity step ρ at t = 0 from equilibrium (n₀ = 1).

    The two exponents are the roots of Λ ω² + (Λ λ + β − ρ) ω − ρ λ = 0; the amplitudes follow
    from n(0) = 1 and, with the precursor in equilibrium, dn/dt(0) = ρ/Λ.
    """
    a = generation_time_s
    bq = generation_time_s * lam + beta - rho
    cq = -rho * lam
    disc = np.sqrt(bq * bq - 4.0 * a * cq)
    w1 = (-bq + disc) / (2.0 * a)
    w2 = (-bq - disc) / (2.0 * a)
    # n = A1 e^{w1 t} + A2 e^{w2 t}; A1 + A2 = 1; A1 w1 + A2 w2 = ρ/Λ
    a1 = (rho / generation_time_s - w2) / (w1 - w2)
    a2 = 1.0 - a1
    t = np.asarray(t_s, dtype=np.float64)
    out = a1 * np.exp(w1 * t) + a2 * np.exp(w2 * t)
    return float(out) if out.ndim == 0 else out


def inhour_omega_per_s(
    rho: float, beta_i: Sequence[float], lambda_i: Sequence[float], generation_time_s: float
) -> float:
    """Largest root ω of the inhour equation ρ = ω Λ + Σ β_i ω / (ω + λ_i).

    For 0 < ρ < β the root is positive (stable period T = 1/ω); for ρ < 0 it lies in
    (−λ_min, 0).

    Raises:
        PlantRangeError: If ρ ≥ β (no delayed-critical root) or ρ = 0.
    """
    b = np.asarray(beta_i, dtype=np.float64)
    lam = np.asarray(lambda_i, dtype=np.float64)
    beta = float(b.sum())
    if rho >= beta or rho == 0.0:
        raise PlantRangeError("the inhour root needs 0 < |ρ| and ρ < β")

    def f(w: float) -> float:
        return float(w * generation_time_s + np.sum(b * w / (w + lam)) - rho)

    if rho > 0.0:
        hi = 1.0
        while f(hi) < 0.0:
            hi *= 2.0
        return float(brentq(f, _INHOUR_BRACKET_SCALE, hi, xtol=1e-14, rtol=1e-12))
    lo = -float(np.min(lam)) * (1.0 - _INHOUR_BRACKET_SCALE)
    return float(brentq(f, lo, -_INHOUR_BRACKET_SCALE, xtol=1e-16, rtol=1e-12))
