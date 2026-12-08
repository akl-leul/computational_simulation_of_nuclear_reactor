"""Reactivity (eq. P3): rod banks, Doppler and moderator feedback, external.

    ρ = ρ_rods + α_D (T_f − T_f,0) + α_M (T_m − T_m,0) + ρ_ext

Rod banks: the integral worth follows the S-curve

    S(x) = x − sin(2πx) / (2π),   0 ≤ x ≤ 1 inserted fraction (S(0) = 0, S(1) = 1),

and the reactivity is measured from the reference (critical, full power) positions:
ρ_rods = −Σ_b W_b [S(x_b) − S(x_b,0)]. The full-power reference state is therefore critical
by construction (ρ = 0); a real core reaches that with boron, which this model does not have.

Owner: Geleta S. Jarso.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from radtherm.plant.config import PCM, FeedbackConfig, RodBank

__all__ = ["Reactivity", "bank_worth_fraction", "reactivity", "rod_reactivity"]

_TWO_PI = 2.0 * math.pi


def bank_worth_fraction(x: float) -> float:
    """S(x) = x − sin(2πx)/(2π), the integral-worth fraction at insertion ``x`` (clipped 0…1)."""
    xc = min(1.0, max(0.0, x))
    return xc - math.sin(_TWO_PI * xc) / _TWO_PI


def rod_reactivity(banks: Sequence[RodBank], insertion: Sequence[float]) -> float:
    """ρ_rods relative to the reference positions (Δk/k)."""
    return -sum(
        b.worth_pcm * PCM * (bank_worth_fraction(x) - bank_worth_fraction(b.initial_insertion))
        for b, x in zip(banks, insertion, strict=True)
    )


@dataclass(frozen=True)
class Reactivity:
    """Reactivity components (Δk/k)."""

    rods: float
    doppler: float
    moderator: float
    external: float

    @property
    def total(self) -> float:
        """Sum of the components."""
        return self.rods + self.doppler + self.moderator + self.external


def reactivity(
    banks: Sequence[RodBank],
    insertion: Sequence[float],
    feedback: FeedbackConfig,
    fuel_K: float,
    fuel_ref_K: float,
    moderator_K: float,
    moderator_ref_K: float,
    external: float = 0.0,
) -> Reactivity:
    """All reactivity components for the given state (eq. P3)."""
    return Reactivity(
        rods=rod_reactivity(banks, insertion),
        doppler=feedback.doppler_pcm_per_K * PCM * (fuel_K - fuel_ref_K),
        moderator=feedback.moderator_pcm_per_K * PCM * (moderator_K - moderator_ref_K),
        external=external,
    )
