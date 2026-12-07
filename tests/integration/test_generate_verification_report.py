"""End-to-end run of scripts/generate_verification_report.py in quick mode."""

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "generate_verification_report.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("generate_verification_report", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.verification
def test_generate_report_quick(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    out = tmp_path / "docs" / "verification_report.md"
    figures = tmp_path / "docs" / "figures" / "verification"
    code = _load().main(["--quick", "--out", str(out), "--figures", str(figures)])
    assert code == 0
    pngs = sorted(p.name for p in figures.glob("*.png"))
    assert pngs == sorted(
        [
            "sensitivity.png",
            "v10_friction_factor.png",
            "v1_fuel_profile.png",
            "v2_clad_profile.png",
            "v3_coolant_profile.png",
            "v6_mesh_convergence.png",
            "v7_time_convergence.png",
            "v8_transient_to_steady.png",
        ]
    )
    text = out.read_text(encoding="utf-8")
    assert "(figures/verification/v1_fuel_profile.png)" in text
    assert "❌" not in text
    assert "quick (coarser studies) run" in text
    printed = capsys.readouterr().out
    assert "V10d  PASS" in printed


def test_generate_report_exit_code_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from radtherm.validation.suite import CheckResult, VerificationSuiteResult

    module = _load()
    failing = VerificationSuiteResult((CheckResult.below("V4", "t", "c", 1.0, 0.001),), (), ())
    monkeypatch.setattr(module, "run_verification_suite", lambda **_kw: failing)
    monkeypatch.setattr(module, "sensitivity_study", lambda _case: ())
    out = tmp_path / "r.md"
    assert module.main(["--out", str(out), "--figures", str(tmp_path / "f")]) == 1
    assert "❌ FAIL" in out.read_text(encoding="utf-8")


def test_generate_report_restores_log_level(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import logging

    from radtherm.validation.suite import VerificationSuiteResult

    module = _load()
    monkeypatch.setattr(
        module, "run_verification_suite", lambda **_kw: VerificationSuiteResult((), (), ())
    )
    monkeypatch.setattr(module, "sensitivity_study", lambda _case: ())
    logger = logging.getLogger("radtherm")
    before = logger.level
    assert module.main(["--out", str(tmp_path / "r.md"), "--figures", str(tmp_path / "f")]) == 0
    assert logger.level == before
