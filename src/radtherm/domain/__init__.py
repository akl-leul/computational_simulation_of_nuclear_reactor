"""Pure, immutable result and state containers (frozen dataclasses with read-only arrays).

Owner: Mulisa T. Chali (arrays/layout) · Leul A. Kassahun (integration).
"""

from radtherm.domain.fields import FieldState
from radtherm.domain.mesh import Mesh
from radtherm.domain.results import (
    ConvergenceHistory,
    PressureDrop,
    ResultSummary,
    SteadyResult,
    TransientResult,
)

__all__ = [
    "ConvergenceHistory",
    "FieldState",
    "Mesh",
    "PressureDrop",
    "ResultSummary",
    "SteadyResult",
    "TransientResult",
]
