"""Markdown rendering of the numerical verification report (``docs/verification_report.md``).

Pure text: takes the suite result, the sensitivity sweeps and the figure paths, returns the
Markdown document. No plotting, no file I/O except :func:`write_verification_report`.

Owner: Mulisa T. Chali (content) · Leul A. Kassahun (I/O).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

from radtherm.validation.sensitivity import (
    QUANTITIES,
    PointStatus,
    SensitivityParameter,
    SensitivitySweep,
)
from radtherm.validation.suite import CheckResult, RefinementStudy, VerificationSuiteResult
from radtherm.version import __version__

__all__ = ["FAIL_MARK", "PASS_MARK", "render_verification_report", "write_verification_report"]

PASS_MARK = "✅ pass"
FAIL_MARK = "❌ FAIL"
INFO_MARK = "reported only"

_QUANTITY_LABELS = {"peak_fuel_K": "peak fuel T", "peak_clad_K": "peak clad T", "outlet_K": "T_out"}

LIMITATIONS = (
    "Verification is against analytical solutions of the model's own equations and limiting "
    "cases. It shows that the equations are solved correctly, not that the model represents a "
    "real reactor (no experimental validation).",
    "Material properties are constant in the reference case; the analytical references V1–V3 "
    "assume constant properties.",
    "The independent V5 recomputation needs constant coolant properties and snapshots at every "
    "step; with temperature-dependent properties only the solver's own balance is available.",
    "The reference case raises the warning that the hot-spot cladding wall reaches T_sat "
    "(subcooled boiling is not modelled).",
    "Preset input values are still pending verification against the cited tables "
    "(docs/PROGRESS.md).",
)


def _num(x: float) -> str:
    if not math.isfinite(x):
        return "—"
    if x == 0.0:
        return "0"
    if 1e-3 <= abs(x) < 1e5:
        return f"{x:.6g}"
    return f"{x:.3e}"


def _cell(text: str) -> str:
    """Escape the Markdown table separator inside a cell."""
    return text.replace("|", r"\|")


def _mark(passed: bool) -> str:
    return PASS_MARK if passed else FAIL_MARK


def _check_table(checks: Sequence[CheckResult]) -> list[str]:
    lines = [
        "| ID | Check | Criterion | Measured | Threshold | Result | Detail |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in checks:
        lines.append(
            f"| {c.check_id} | {_cell(c.title)} | {_cell(c.criterion)} | {_num(c.value)}"
            f" | {_num(c.threshold)} | {_mark(c.passed)} | {_cell(c.detail)} |"
        )
    return lines


def _study_table(s: RefinementStudy) -> list[str]:
    asserted = s.order_band is not None or s.exact_tol is not None or s.require_monotone
    verdict = _mark(s.passed) if asserted else INFO_MARK
    head = f"**{s.quantity}** — reference: {s.reference}; {verdict}"
    if s.expected_order is not None:
        head += f"; formal order {s.expected_order:g}"
    lines = [head, "", f"| {s.step_label} | value | error | observed order |", "|---|---|---|---|"]
    orders = s.orders
    for i, h in enumerate(s.step_sizes):
        err = s.errors[i] if i < s.errors.size else math.nan
        order = orders[i - 1] if 1 <= i <= orders.size else math.nan
        lines.append(
            f"| {h:.4g} | {_num(float(s.values[i]))} | {_num(float(err))} | {_num(order)} |"
        )
    extra = s.extrapolated_value
    if extra is not None:
        lines += ["", f"Richardson-extrapolated value: {extra:.6g}."]
    if s.note:
        lines += ["", f"*{s.note}.*"]
    return [*lines, ""]


def _figure(figures: Mapping[str, str], key: str, caption: str) -> list[str]:
    if key not in figures:
        return []
    return [f"![{caption}]({figures[key]})", "", f"*{caption}*", ""]


def _sensitivity_section(sweeps: Sequence[SensitivitySweep]) -> list[str]:
    lines = [
        "## Sensitivity study",
        "",
        "Steady state of the reference case with one input changed at a time. Points the model "
        "rejects (e.g. the estimated outlet temperature reaches T_sat) are listed, not dropped.",
        "",
        "Normalised coefficient S = (x / (y − T_in)) ∂y/∂x at the nominal value (central "
        "difference): +1 % in x changes the temperature rise above the inlet by S %. For T_in "
        "the table gives ∂y/∂T_in (K/K).",
        "",
        "| Parameter | nominal | S (peak fuel T) | S (peak clad T) | S (T_out) |",
        "|---|---|---|---|---|",
    ]
    for sw in sweeps:
        coef = [_num(sw.normalised_coefficient(q)) for q in QUANTITIES]
        label = SensitivityParameter(sw.parameter).label
        lines.append(f"| {label} | {_num(sw.nominal_value)} | " + " | ".join(coef) + " |")
    lines.append("")
    for sw in sweeps:
        label = SensitivityParameter(sw.parameter).label
        lines += [
            f"**{label}**",
            "",
            "| value | "
            + " | ".join(f"{_QUANTITY_LABELS[q]} (K)" for q in QUANTITIES)
            + " | status |",
            "|---|---|---|---|---|",
        ]
        for p in sw.points:
            temps = " | ".join(_num(getattr(p, q)) for q in QUANTITIES)
            status = p.status.value
            if p.status is not PointStatus.OK:
                status += ": " + _cell(p.message.splitlines()[-1].strip(" -"))
            lines.append(f"| {_num(p.value)} | {temps} | {status} |")
        lines.append("")
    return lines


def render_verification_report(
    suite: VerificationSuiteResult,
    sweeps: Sequence[SensitivitySweep],
    figures: Mapping[str, str],
    *,
    generated: date | None = None,
    quick: bool = False,
) -> str:
    """Return the Markdown report.

    Args:
        suite: Result of :func:`radtherm.validation.suite.run_verification_suite`.
        sweeps: Sensitivity sweeps (may be empty).
        figures: Figure key → relative path used in the Markdown image links.
        generated: Generation date (default today).
        quick: Whether the suite ran in quick mode (stated in the header).
    """
    day = (generated or date.today()).isoformat()
    n_fail = sum(not c.passed for c in suite.checks)
    overall = "all checks passed" if suite.passed else f"{n_fail} check(s) FAILED"
    mode = "quick (coarser studies)" if quick else "full"
    by_prefix = {
        prefix: [s for s in suite.studies if s.name.startswith(prefix)] for prefix in ("v6", "v7")
    }
    lines = [
        "# RADTHERM Numerical Verification Report",
        "",
        "*Auto-generated by `scripts/generate_verification_report.py` — do not edit by hand.*",
        "",
        "This report documents **numerical verification**: the discrete equations are compared "
        "with analytical solutions, conservation laws and limiting cases of the same model. It is "
        "**not experimental validation**. RADTHERM is an educational tool.",
        "",
        f"- RADTHERM version: {__version__}",
        f"- Generated: {day}, {mode} run, reference case `pwr_reference`",
        f"- Result: **{overall}** ({len(suite.checks)} records, master prompt §4 criteria)",
        "",
        "## Summary",
        "",
        *_check_table(suite.checks),
        "",
        "## V1–V3: analytical overlays",
        "",
        *_figure(figures, "v1_fuel_profile", "V1 — fuel radial profile at the peak slice"),
        *_figure(figures, "v2_clad_profile", "V2 — cladding radial profile at the peak slice"),
        *_figure(figures, "v3_coolant_profile", "V3 — coolant bulk temperature vs analytical"),
        "## V6: mesh refinement",
        "",
        "Observed order p = ln(e_i/e_{i+1}) / ln(h_i/h_{i+1}). With an analytical reference e is "
        "the error; otherwise e is the difference between successive grids.",
        "",
    ]
    for s in by_prefix["v6"]:
        lines += _study_table(s)
    lines += _figure(figures, "v6_mesh_convergence", "V6 — mesh convergence")
    lines += ["## V7: time-step refinement", ""]
    for s in by_prefix["v7"]:
        lines += _study_table(s)
    lines += _figure(figures, "v7_time_convergence", "V7 — time-step convergence")
    lines += ["## V8: transient to steady state", ""]
    lines += _figure(figures, "v8_transient_to_steady", "V8 — approach to the steady state")
    lines += ["## V10: friction factor across the regime switches", ""]
    lines += _figure(figures, "v10_friction_factor", "V10 — Darcy friction factor")
    if sweeps:
        lines += _sensitivity_section(sweeps)
        lines += _figure(figures, "sensitivity", "Sensitivity of the peak temperatures")
    lines += ["## Limitations", ""]
    lines += [f"- {item}" for item in LIMITATIONS]
    return "\n".join(lines).rstrip() + "\n"


def write_verification_report(text: str, path: Path) -> Path:
    """Write the report as UTF-8 with LF line endings and return the path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    return path
