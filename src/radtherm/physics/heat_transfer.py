"""Nusselt correlations and convective coefficient h = Nu k / D_h (eq. 6).

Owner: Imran N. Abajebal.

    turbulent (Re ≥ 10⁴):        Nu = 0.023 Re^0.8 Pr^0.4      (Dittus–Boelter, heating)
    laminar   (Re < 2 300):      Nu = 4.36                      (fully developed, uniform q'')
    transitional (in between):   linear blend in Re between 4.36 and Nu_DB(10⁴)

Dittus–Boelter validity: Re > 10⁴, 0.7 ≤ Pr ≤ 160, L/D_h ≥ 10. The laminar value is the
circular-tube value applied to the subchannel through D_h (an approximation).

Physics functions do not log. Each evaluation returns a :class:`CorrelationReport` with the
correlations used and one line per violated validity range. The caller logs each distinct line
once per run with :func:`log_correlation_report`.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from radtherm.domain._arrays import FloatArray
from radtherm.physics.fluid_dynamics import RE_LAMINAR_MAX, RE_TURBULENT_MIN, positive_array

__all__ = [
    "DB_COEFFICIENT",
    "DB_PR_EXPONENT",
    "DB_PR_MAX",
    "DB_PR_MIN",
    "DB_RE_EXPONENT",
    "NU_LAMINAR",
    "CorrelationReport",
    "dittus_boelter",
    "heat_transfer_coefficient",
    "log_correlation_report",
    "nusselt",
]

DB_COEFFICIENT = 0.023
DB_RE_EXPONENT = 0.8
DB_PR_EXPONENT = 0.4
DB_PR_MIN = 0.7
DB_PR_MAX = 160.0
#: Laminar Nusselt number, fully developed flow with uniform wall heat flux (circular tube).
NU_LAMINAR = 4.36

NAME_DB = "Nu: Dittus–Boelter 0.023 Re^0.8 Pr^0.4"
NAME_LAMINAR = "Nu: laminar 4.36 (circular tube, uniform heat flux)"
NAME_NU_BLEND = "Nu: linear blend laminar → Dittus–Boelter (transition)"


@dataclass(frozen=True)
class CorrelationReport:
    """Correlations used and validity warnings from one evaluation (no duplicates, ordered).

    Attributes:
        correlations: Names of the correlations used.
        warnings: One line per violated validity range.
    """

    correlations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def merge(self, other: CorrelationReport) -> CorrelationReport:
        """Union of two reports, keeping first-seen order and removing duplicates."""
        return CorrelationReport(
            correlations=tuple(dict.fromkeys(self.correlations + other.correlations)),
            warnings=tuple(dict.fromkeys(self.warnings + other.warnings)),
        )


def log_correlation_report(
    report: CorrelationReport, logger: logging.Logger, *, already_logged: set[str] | None = None
) -> None:
    """Log correlation choices and warnings at WARNING, each distinct line at most once.

    Args:
        report: Report to log.
        logger: Destination logger.
        already_logged: Lines logged earlier in this run; updated in place. Pass the same set on
            every call of a run so that iterations do not repeat identical lines.
    """
    seen = already_logged if already_logged is not None else set()
    for line in report.correlations:
        msg = f"correlation: {line}"
        if msg not in seen:
            logger.warning(msg)
            seen.add(msg)
    for line in report.warnings:
        msg = f"range warning: {line}"
        if msg not in seen:
            logger.warning(msg)
            seen.add(msg)


def dittus_boelter(re: ArrayLike, pr: ArrayLike) -> FloatArray:
    """Dittus–Boelter Nu = 0.023 Re^0.8 Pr^0.4 (eq. 6, heating), no range checks on Re/Pr."""
    r = positive_array("Reynolds number", re)
    p = positive_array("Prandtl number", pr)
    return np.asarray(DB_COEFFICIENT * r**DB_RE_EXPONENT * p**DB_PR_EXPONENT, dtype=np.float64)


def nusselt(re: ArrayLike, pr: ArrayLike) -> tuple[FloatArray, CorrelationReport]:
    """Nusselt number by regime, with a linear blend through the transition.

    Args:
        re: Reynolds numbers (scalar or 1-D).
        pr: Prandtl numbers (broadcast against ``re``).

    Returns:
        ``(Nu, report)``; Nu has the broadcast shape of the inputs (at least 1-D).
    """
    r, p = np.broadcast_arrays(
        np.atleast_1d(positive_array("Reynolds number", re)),
        np.atleast_1d(positive_array("Prandtl number", pr)),
    )
    lam = r < RE_LAMINAR_MAX
    turb = r >= RE_TURBULENT_MIN
    trans = ~(lam | turb)

    nu = np.empty(r.shape, dtype=np.float64)
    nu[lam] = NU_LAMINAR
    nu[turb] = dittus_boelter(r[turb], p[turb])
    if np.any(trans):
        nu_hi = dittus_boelter(np.full(int(trans.sum()), RE_TURBULENT_MIN), p[trans])
        w = (r[trans] - RE_LAMINAR_MAX) / (RE_TURBULENT_MIN - RE_LAMINAR_MAX)
        nu[trans] = (1.0 - w) * NU_LAMINAR + w * nu_hi

    names: list[str] = []
    warnings: list[str] = []
    if np.any(turb):
        names.append(NAME_DB)
    if np.any(trans):
        names.append(NAME_NU_BLEND)
        warnings.append(
            f"transitional flow ({RE_LAMINAR_MAX:g} ≤ Re < {RE_TURBULENT_MIN:g}) in "
            f"{int(trans.sum())} cell(s): Nu linearly blended, uncertain"
        )
    if np.any(lam):
        names.append(NAME_LAMINAR)
        warnings.append(
            f"laminar flow (Re < {RE_LAMINAR_MAX:g}) in {int(lam.sum())} cell(s): circular-tube "
            "Nu = 4.36 applied to the subchannel (approximation)"
        )
    used = ~lam
    if np.any(used & ((p < DB_PR_MIN) | (p > DB_PR_MAX))):
        warnings.append(
            f"Pr outside the Dittus–Boelter range [{DB_PR_MIN:g}, {DB_PR_MAX:g}] "
            f"(Pr from {float(p.min()):.4g} to {float(p.max()):.4g})"
        )
    return nu, CorrelationReport(tuple(names), tuple(warnings))


def heat_transfer_coefficient(
    nu: ArrayLike, conductivity_W_mK: ArrayLike, hydraulic_diameter_m: float
) -> FloatArray:
    """Convective coefficient h = Nu k / D_h (eq. 6), W/(m²·K)."""
    n = positive_array("Nusselt number", nu)
    k = positive_array("conductivity", conductivity_W_mK)
    d = positive_array("hydraulic diameter", hydraulic_diameter_m)
    return np.asarray(n * k / d, dtype=np.float64)
