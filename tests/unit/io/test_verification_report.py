"""Markdown rendering of the verification report (pure text)."""

from datetime import date
from pathlib import Path

import numpy as np

from radtherm.io.verification_report import (
    FAIL_MARK,
    PASS_MARK,
    render_verification_report,
    write_verification_report,
)
from radtherm.validation.sensitivity import (
    PointStatus,
    SensitivityParameter,
    SensitivityPoint,
    SensitivitySweep,
)
from radtherm.validation.suite import (
    ANALYTICAL,
    SUCCESSIVE,
    CheckResult,
    RefinementStudy,
    VerificationSuiteResult,
)

DAY = date(2026, 12, 7)


def _suite(fail: bool = False) -> VerificationSuiteResult:
    checks = (
        CheckResult.below("V1", "Fuel | profile", "|e| < 0.5 %", 1e-14, 0.005, "N_f = 30"),
        CheckResult.below("V4", "Balance", "< 0.1 %", 2e-3 if fail else 1e-14, 0.001),
    )
    h = np.array([0.2, 0.1, 0.05])
    studies = (
        RefinementStudy(
            "v6_clad_radial",
            "clad ΔT",
            "Δr (m)",
            h,
            h**2,
            h**2,
            h,
            ANALYTICAL,
            expected_order=2.0,
            order_band=(1.9, 2.1),
            note="single slice",
        ),
        RefinementStudy(
            "v6_coupled_axial_peak",
            "peak",
            "Δz (m)",
            h,
            1.0 + h,
            np.abs(np.diff(1.0 + h)),
            h[:-1],
            SUCCESSIVE,
        ),
        RefinementStudy(
            "v7_power_step_centre",
            "T centre",
            "Δt (s)",
            h,
            1.0 + h,
            np.abs(np.diff(1.0 + h)),
            h[:-1],
            SUCCESSIVE,
            expected_order=1.0,
            order_band=(0.9, 1.1),
        ),
    )
    return VerificationSuiteResult(checks, studies, ())


def _sweep() -> SensitivitySweep:
    pts = (
        SensitivityPoint(
            0.2,
            float("nan"),
            float("nan"),
            float("nan"),
            PointStatus.INVALID,
            "Invalid case (1 problem(s)):\n  - case: outlet reaches T_sat",
        ),
        SensitivityPoint(0.3, 1578.0, 649.0, 604.0),
        SensitivityPoint(0.4, 1570.0, 640.0, 596.0),
    )
    return SensitivitySweep(SensitivityParameter.MASS_FLOW, 0.3, 565.15, pts)


def test_report_render_passing() -> None:
    text = render_verification_report(
        _suite(), [_sweep()], {"v6_mesh_convergence": "figures/v6.png"}, generated=DAY
    )
    assert text.startswith("# RADTHERM Numerical Verification Report\n")
    assert "**numerical verification**" in text
    assert "**not experimental validation**" in text
    assert "validated" not in text.lower()
    assert "Generated: 2026-12-07, full run" in text
    assert "**all checks passed** (2 records" in text
    assert (
        f"| V1 | Fuel \\| profile | \\|e\\| < 0.5 % | 1.000e-14 | 0.005 | {PASS_MARK} | N_f = 30 |"
        in text
    )
    assert "![V6 — mesh convergence](figures/v6.png)" in text
    assert "figures/v7" not in text  # no link for a figure that was not given
    assert "reported only" in text  # the info-only study
    assert "Richardson-extrapolated value: 1" in text
    assert "*single slice.*" in text
    assert "invalid: case: outlet reaches T_sat" in text
    assert "## Limitations" in text
    assert text.endswith("\n") and not text.endswith("\n\n")


def test_report_render_failure_and_quick() -> None:
    text = render_verification_report(_suite(fail=True), [], {}, generated=DAY, quick=True)
    assert f"| V4 | Balance | < 0.1 % | 0.002 | 0.001 | {FAIL_MARK} |" in text
    assert "**1 check(s) FAILED**" in text
    assert "quick (coarser studies) run" in text
    assert "## Sensitivity study" not in text


def test_write_report_lf(tmp_path: Path) -> None:
    path = write_verification_report("a\nb\n", tmp_path / "sub" / "r.md")
    assert path.read_bytes() == b"a\nb\n"
