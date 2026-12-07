"""Verification-suite records, refinement-study arithmetic and the quick suite run."""

import math

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.utils.exceptions import ConfigError
from radtherm.validation.suite import (
    ANALYTICAL,
    SUCCESSIVE,
    CheckResult,
    RefinementStudy,
    SuiteSettings,
    VerificationSuiteResult,
    run_verification_suite,
    with_values,
)


@pytest.fixture(scope="module")
def quick() -> tuple[VerificationSuiteResult, list[str]]:
    messages: list[str] = []
    return run_verification_suite(quick=True, progress=messages.append), messages


def test_suite_all_checks_pass(quick: tuple[VerificationSuiteResult, list[str]]) -> None:
    suite, _ = quick
    failed = [c for c in suite.checks if not c.passed]
    assert failed == []
    assert all(s.passed for s in suite.studies)
    assert suite.passed


def test_suite_covers_all_ids(quick: tuple[VerificationSuiteResult, list[str]]) -> None:
    suite, messages = quick
    assert suite.check_ids == tuple(f"V{i}" for i in range(1, 11))
    assert messages[0] == "steady reference"
    assert messages[-1] == "V10"
    names = {o.name for o in suite.overlays} | {s.name for s in suite.series}
    assert names == {
        "v1_fuel_profile",
        "v2_clad_profile",
        "v3_coolant_profile",
        "v8_transient_to_steady",
        "v10_friction_factor",
    }


def test_suite_thresholds_are_master_prompt_values(
    quick: tuple[VerificationSuiteResult, list[str]],
) -> None:
    by_id = {c.check_id: c for c in quick[0].checks}
    assert by_id["V1"].threshold == 0.005
    assert by_id["V2"].threshold == 0.005
    assert by_id["V3"].threshold == 0.005
    assert by_id["V4"].threshold == 0.001
    assert all(by_id[f"V5{x}"].threshold == 0.01 for x in "abcd")
    assert by_id["V8"].threshold == 0.1


def test_check_result_threshold_logic() -> None:
    assert CheckResult.below("V1", "t", "c", 0.004, 0.005).passed
    assert not CheckResult.below("V1", "t", "c", 0.005, 0.005).passed  # strict
    assert not CheckResult.below("V1", "t", "c", math.nan, 0.005).passed


def _study(errors: list[float], h: list[float], **kw: object) -> RefinementStudy:
    e = np.array(errors)
    hh = np.array(h)
    return RefinementStudy(
        name="s",
        quantity="q",
        step_label="h",
        step_sizes=hh,
        values=e,
        errors=e,
        error_steps=hh,
        reference=ANALYTICAL,
        **kw,  # type: ignore[arg-type]
    )


def test_refinement_orders_and_verdict() -> None:
    h = [0.4, 0.2, 0.1, 0.05]
    s = _study([x**2 for x in h], h, order_band=(1.9, 2.1))
    assert s.orders == pytest.approx([2.0, 2.0, 2.0], rel=1e-12)
    assert s.passed
    assert not _study([x**2 for x in h], h, order_band=(0.9, 1.1)).passed
    zero = _study([0.0, 1e-3, 1e-4], [0.4, 0.2, 0.1])
    assert math.isnan(zero.orders[0])
    assert zero.orders[1] == pytest.approx(math.log2(10.0))
    assert _study([1e-12, 1e-11], [0.2, 0.1], exact_tol=1e-10).passed
    assert not _study([1e-12, 1e-9], [0.2, 0.1], exact_tol=1e-10).passed
    assert _study([3.0, 2.0, 1.0], h[:3], require_monotone=True).passed
    assert not _study([3.0, 3.0, 1.0], h[:3], require_monotone=True).passed
    assert _study([1.0], [0.1]).orders.size == 0


def test_richardson_extrapolation() -> None:
    h = np.array([0.4, 0.2, 0.1, 0.05])
    values = 1.0 + 0.3 * h  # first order, exact limit 1.0
    s = RefinementStudy(
        name="s",
        quantity="q",
        step_label="h",
        step_sizes=h,
        values=values,
        errors=np.abs(np.diff(values)),
        error_steps=h[:-1],
        reference=SUCCESSIVE,
        expected_order=1.0,
    )
    assert s.orders == pytest.approx([1.0, 1.0], rel=1e-9)
    assert s.extrapolated_value == pytest.approx(1.0, rel=1e-12)
    flat = RefinementStudy(
        name="s",
        quantity="q",
        step_label="h",
        step_sizes=h[:3],
        values=np.array([1.0, 1.0, 1.0]),
        errors=np.zeros(2),
        error_steps=h[:2],
        reference=SUCCESSIVE,
        expected_order=1.0,
    )
    assert flat.extrapolated_value is None
    assert _study([1.0, 0.5, 0.25], [0.4, 0.2, 0.1]).extrapolated_value is None


def test_suite_result_failure_propagates() -> None:
    ok = CheckResult.below("V1", "t", "c", 0.0, 1.0)
    bad = CheckResult.below("V10a", "t", "c", 2.0, 1.0)
    result = VerificationSuiteResult((ok, bad), (), ())
    assert not result.passed
    assert result.check_ids == ("V1", "V10")


def test_with_values() -> None:
    base = load_preset("pwr_reference")
    case = with_values(base, **{"numerics.n_axial": 12, "materials.gap.conductance_W_m2K": 6000.0})
    assert case.numerics.n_axial == 12
    assert case.materials.gap.conductance_W_m2K == 6000.0
    assert base.numerics.n_axial == 50
    with pytest.raises(ConfigError):
        with_values(base, **{"operating.mass_flow_kg_s": 0.0})


def test_quick_settings_are_coarser() -> None:
    full, quick = SuiteSettings(), SuiteSettings.quick()
    assert max(quick.coupled_cells) < max(full.coupled_cells)
    assert quick.pre_asymptotic_steps_s == ()
    assert quick.time_steps_s == full.time_steps_s  # V7 thresholds need the asymptotic range


def test_v7_pre_asymptotic_study_is_reported_only() -> None:
    from radtherm.validation.suite import check_v7_time_refinement

    checks, studies = check_v7_time_refinement(load_preset("pwr_reference"), SuiteSettings())
    assert [c.check_id for c in checks] == ["V7a", "V7b"]
    pre = [s for s in studies if s.name.endswith("pre_asymptotic")]
    assert len(pre) == 1
    assert pre[0].order_band is None
    assert pre[0].passed
    # the coarse pair is outside the 0.9-1.1 band (Phase 06 report); reported, not asserted
    assert pre[0].orders[0] < 0.9
