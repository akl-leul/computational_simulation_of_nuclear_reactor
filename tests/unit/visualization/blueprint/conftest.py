"""Shared sheets for the blueprint tests (reference case, fixed issue date)."""

from datetime import date

import pytest
from matplotlib.figure import Figure
from matplotlib.text import Text

from radtherm.config import RadthermCase
from radtherm.domain.results import SteadyResult
from radtherm.visualization.blueprint import BLUEPRINT, all_sheets

ISSUED = date(2026, 12, 7)


def texts(fig: Figure) -> list[str]:
    """Every text string on a figure (all axes, including the paper axes)."""
    return [t.get_text() for t in fig.findobj(Text) if t.get_text()]


@pytest.fixture(scope="session")
def case(steady: SteadyResult) -> RadthermCase:
    return steady.case


@pytest.fixture(scope="session")
def sheets(case: RadthermCase, steady: SteadyResult) -> list[Figure]:
    return all_sheets(case, theme=BLUEPRINT, result=steady, issued=ISSUED)
