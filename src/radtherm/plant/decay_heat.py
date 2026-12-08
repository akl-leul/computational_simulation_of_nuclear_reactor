"""Decay heat (eq. P4): exponential groups fitted to the Way–Wigner correlation.

Correlation (infinite operation, t in s after shutdown):

    P_d(t)/P_0 = A t^−a          (Way–Wigner; A = 0.0622, a = 0.2 in the reference file)

and, after a finite operating time T, P_d/P_0 = A [t^−a − (t + T)^−a].

Group model: with fixed decay constants λ_j, the amplitudes a_j ≥ 0 are fitted (NNLS, relative
error) so that Σ a_j e^{−λ_j t} ≈ A t^−a over the fit window. Each group obeys

    dD_j/dt = λ_j (a_j n − D_j),          P_th/P_0 = (1 − Σ a_j) n + Σ D_j

so D_j = a_j at full-power equilibrium (P_th = P_0) and, after a trip with n → 0,
P_th/P_0 → Σ a_j e^{−λ_j t}: the fitted curve. The backward-Euler step is
D_j⁺ = (D_j + Δt λ_j a_j n⁺) / (1 + Δt λ_j).

Validity: the correlation is approximate (about ±20 %), and the fit is checked over its window
only (PV5 uses 10 s – 1 h). Shortly after a trip (t < 1 s) the fitted groups stay finite while
t^−a diverges.

Owner: Geleta S. Jarso.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import nnls

from radtherm.plant.config import DecayHeatConfig

__all__ = ["DecayGroups", "decay_heat_step", "fit_decay_groups", "way_wigner"]

FloatArray = NDArray[np.float64]

_FIT_POINTS = 400


def way_wigner(
    t_s: float | FloatArray, coefficient: float, exponent: float, operating_s: float | None = None
) -> float | FloatArray:
    """Way–Wigner decay-heat fraction P_d/P_0 at time ``t_s`` > 0 after shutdown."""
    t = np.asarray(t_s, dtype=np.float64)
    out = coefficient * t ** (-exponent)
    if operating_s is not None:
        out = out - coefficient * (t + operating_s) ** (-exponent)
    return float(out) if out.ndim == 0 else out


@dataclass(frozen=True)
class DecayGroups:
    """Fitted groups: decay constants λ_j (1/s) and amplitudes a_j (fractions of P_0)."""

    lambdas_per_s: FloatArray
    amplitudes: FloatArray
    max_relative_fit_error: float

    @property
    def total(self) -> float:
        """Σ a_j: the decay-heat fraction at full-power equilibrium."""
        return float(self.amplitudes.sum())

    def after_shutdown(self, t_s: float | FloatArray) -> float | FloatArray:
        """Σ a_j e^{−λ_j t}: the group model after an instant shutdown from equilibrium."""
        t = np.asarray(t_s, dtype=np.float64)
        out = np.exp(-np.multiply.outer(t, self.lambdas_per_s)) @ self.amplitudes
        return float(out) if np.ndim(out) == 0 else np.asarray(out)


@lru_cache(maxsize=8)
def _fit(
    lambdas: tuple[float, ...], coefficient: float, exponent: float, window: tuple[float, float]
) -> DecayGroups:
    lam = np.asarray(lambdas, dtype=np.float64)
    t = np.geomspace(window[0], window[1], _FIT_POINTS)
    target = coefficient * t ** (-exponent)
    # relative least squares: divide every row by the target value
    basis = np.exp(-np.outer(t, lam)) / target[:, None]
    amps, _ = nnls(basis, np.ones_like(t))
    model = np.exp(-np.outer(t, lam)) @ amps
    err = float(np.max(np.abs(model / target - 1.0)))
    return DecayGroups(lam, np.asarray(amps, dtype=np.float64), err)


def fit_decay_groups(cfg: DecayHeatConfig) -> DecayGroups:
    """Fit the group amplitudes to the configured correlation (cached per configuration)."""
    return _fit(cfg.group_lambdas_per_s, cfg.coefficient, cfg.exponent, cfg.fit_window_s)


def decay_heat_step(d: FloatArray, n_new: float, groups: DecayGroups, dt_s: float) -> FloatArray:
    """One backward-Euler step of dD_j/dt = λ_j (a_j n − D_j) with n = n⁺."""
    lam = groups.lambdas_per_s
    return (d + dt_s * lam * groups.amplitudes * n_new) / (1.0 + dt_s * lam)
