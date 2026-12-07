"""Friendly error reports for the GUI (Qt-free, so they are unit-tested without a window).

:func:`describe` turns any exception into an :class:`ErrorReport`: a title, a one-line summary, the
individual problems, and hints on what to try. Every ``RadthermError`` subclass has its own
wording; anything else is reported as an unexpected error. The traceback text, when given, is kept
for the dialog's "Show details" section (the log keeps it too).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import traceback
from dataclasses import dataclass

from radtherm.utils.exceptions import (
    ConfigError,
    ConvergenceError,
    ExportError,
    PhysicsRangeError,
    PlantConfigError,
    PlantError,
    PlantRangeError,
    PlantRuntimeError,
    RadthermError,
)

__all__ = ["ErrorReport", "describe", "report_for_message"]

LOG_HINT = "The full details are in the log file (Help → Run log)."


@dataclass(frozen=True)
class ErrorReport:
    """What the error dialog shows.

    Attributes:
        kind: Exception class name (e.g. ``"ConfigError"``).
        title: Short dialog title.
        summary: One sentence saying what went wrong.
        details: Individual problems (one per line), possibly empty.
        hints: What the user can try.
        traceback: Formatted traceback ("" if none), for "Show details".
    """

    kind: str
    title: str
    summary: str
    details: tuple[str, ...] = ()
    hints: tuple[str, ...] = ()
    traceback: str = ""

    @property
    def text(self) -> str:
        """Everything except the traceback, as plain text."""
        parts = [self.summary]
        if self.details:
            parts.append("\n".join(f"• {line}" for line in self.details))
        if self.hints:
            parts.append("What to try:\n" + "\n".join(f"– {hint}" for hint in self.hints))
        return "\n\n".join(parts)


def _first_line(exc: BaseException) -> str:
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


def describe(exc: BaseException, *, with_traceback: bool = True) -> ErrorReport:
    """The report for ``exc`` (specific wording per ``RadthermError`` subclass)."""
    tb = (
        "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        if with_traceback and exc.__traceback__ is not None
        else ""
    )
    kind = type(exc).__name__
    if isinstance(exc, PlantError):
        return _plant_report(exc, kind, tb)
    if isinstance(exc, ConfigError):
        problems = exc.problems or tuple(str(exc).splitlines()[1:]) or (str(exc),)
        return ErrorReport(
            kind,
            "Invalid parameters",
            "The case cannot be run: some parameters are invalid or inconsistent.",
            tuple(problems),
            (
                "Fix the highlighted fields in the Parameters panel.",
                "Load a preset (File → Load preset) to start again from valid values.",
            ),
            tb,
        )
    if isinstance(exc, PhysicsRangeError):
        return ErrorReport(
            kind,
            "Outside the model's range",
            "A physical model was evaluated outside the range it supports.",
            (_first_line(exc),),
            (
                "The model is single-phase: reduce the power or increase the mass flow.",
                "Check temperatures, pressure and flow for non-physical values.",
                LOG_HINT,
            ),
            tb,
        )
    if isinstance(exc, ConvergenceError):
        return ErrorReport(
            kind,
            "The solver did not converge",
            "The iteration stopped before reaching the requested tolerance.",
            (
                _first_line(exc),
                f"iterations: {exc.iterations}",
                f"last residual: {exc.residual:.3e} (tolerance {exc.tolerance:.3e})",
            ),
            (
                "Lower the under-relaxation factor (Numerics).",
                "Raise the maximum number of Picard iterations, or loosen the tolerance.",
                "Very high power or very low flow can make the coupling hard to converge.",
            ),
            tb,
        )
    if isinstance(exc, ExportError):
        return ErrorReport(
            kind,
            "Export failed",
            "The file could not be written.",
            (_first_line(exc),),
            (
                "The file may be open in another program (e.g. Excel): close it and retry.",
                "Choose another folder, or check that you may write to this one.",
            ),
            tb,
        )
    if isinstance(exc, RadthermError):
        return ErrorReport(kind, "RADTHERM error", _first_line(exc), (), (LOG_HINT,), tb)
    return ErrorReport(
        kind,
        "Unexpected error",
        f"Something went wrong that RADTHERM did not expect ({kind}).",
        (_first_line(exc),),
        ("Please report it, together with the log file (Help → Run log → Open folder).",),
        tb,
    )


def report_for_message(message: str, *, title: str = "RADTHERM") -> ErrorReport:
    """A report for a plain message (no exception), e.g. "this tab has nothing to save"."""
    return ErrorReport("Message", title, message)


_PLANT_HINT = "The plant model is simplified and educational; see Help → Plant model."


def _plant_report(exc: PlantError, kind: str, tb: str) -> ErrorReport:
    """Reports for the Power Plant add-on's errors (one title per class)."""
    if isinstance(exc, PlantConfigError):
        problems = exc.problems or (str(exc),)
        return ErrorReport(
            kind,
            "Invalid plant settings",
            "The plant configuration or scenario is invalid or non-physical.",
            tuple(problems),
            ("Correct the listed values in the plant TOML or the scenario.", LOG_HINT),
            tb,
        )
    if isinstance(exc, PlantRangeError):
        return ErrorReport(
            kind,
            "Plant model out of range",
            _first_line(exc),
            (),
            ("The plant left the range the simplified model covers.", _PLANT_HINT, LOG_HINT),
            tb,
        )
    if isinstance(exc, PlantRuntimeError):
        return ErrorReport(
            kind,
            "Power Plant problem",
            _first_line(exc),
            (),
            (
                "If the 3D view failed, use Plant → Open in separate window, or lower the "
                "quality preset.",
                "The plant model keeps running; the console and trends still work.",
                LOG_HINT,
            ),
            tb,
        )
    return ErrorReport(kind, "Power Plant error", _first_line(exc), (), (_PLANT_HINT, LOG_HINT), tb)
