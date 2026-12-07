"""services.errors: a specific, friendly report for every RadthermError."""

from __future__ import annotations

import pytest

from radtherm.services.errors import ErrorReport, describe, report_for_message
from radtherm.utils.exceptions import (
    ConfigError,
    ConvergenceError,
    ExportError,
    PhysicsRangeError,
    RadthermError,
)

GENERIC_TITLES = {"RADTHERM error", "Unexpected error"}


def _all_subclasses(cls: type[RadthermError]) -> set[type[RadthermError]]:
    found: set[type[RadthermError]] = set()
    for sub in cls.__subclasses__():
        found |= {sub} | _all_subclasses(sub)
    return found


def _instance(cls: type[RadthermError]) -> RadthermError:
    if issubclass(cls, ConvergenceError):
        return cls("Picard did not converge", iterations=50, residual=0.3, tolerance=1e-6)
    if issubclass(cls, ConfigError):
        return cls("bad case", problems=("geometry: r_ci must exceed R_f", "mass flow > 0"))
    return cls(f"{cls.__name__} happened\nsecond line")


def _raised(exc: BaseException) -> BaseException:
    try:
        raise exc
    except BaseException as caught:
        return caught


def test_describe_every_radtherm_error() -> None:
    subclasses = _all_subclasses(RadthermError)
    assert {ConfigError, ConvergenceError, ExportError, PhysicsRangeError} <= subclasses
    titles = set()
    for cls in subclasses:
        report = describe(_raised(_instance(cls)))
        assert report.kind == cls.__name__
        assert report.title not in GENERIC_TITLES, cls
        assert report.hints, cls
        assert "Traceback" in report.traceback
        titles.add(report.title)
    assert len(titles) == len(subclasses), "each error type has its own title"


def test_config_error_lists_every_problem() -> None:
    report = describe(_instance(ConfigError))
    assert report.title == "Invalid parameters"
    assert report.details == ("geometry: r_ci must exceed R_f", "mass flow > 0")
    assert "• mass flow > 0" in report.text


def test_config_error_without_problems_uses_message_lines() -> None:
    report = describe(ConfigError("invalid case\nline a\nline b"))
    assert report.details == ("line a", "line b")


def test_convergence_error_shows_numbers() -> None:
    report = describe(_instance(ConvergenceError))
    assert report.title == "The solver did not converge"
    assert "iterations: 50" in report.details
    assert "last residual: 3.000e-01 (tolerance 1.000e-06)" in report.details
    assert any("under-relaxation" in h for h in report.hints)


def test_export_and_range_errors_use_first_line() -> None:
    assert describe(ExportError("cannot write x.xlsx\nmore")).details == ("cannot write x.xlsx",)
    assert describe(PhysicsRangeError("Re out of range")).title == "Outside the model's range"


def test_describe_base_and_unexpected() -> None:
    base = describe(RadthermError("something"))
    assert base.title == "RADTHERM error" and base.summary == "something"
    unexpected = describe(_raised(ValueError("boom")))
    assert unexpected.title == "Unexpected error"
    assert "ValueError" in unexpected.summary and unexpected.details == ("boom",)
    assert describe(ValueError("x"), with_traceback=False).traceback == ""
    assert describe(ValueError("")).details == ("ValueError",)


@pytest.mark.parametrize("message", ["This tab has nothing to save."])
def test_report_for_message(message: str) -> None:
    report = report_for_message(message)
    assert isinstance(report, ErrorReport)
    assert report.text == message and report.hints == ()
