"""Short stress run (Phase 13): the same harness as scripts/stress_run.py, bounded."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.stress.harness import StressRunner, summary_lines

SHORT_EXAMPLES = 100
SHORT_SEED = 13


@pytest.mark.slow
def test_stress_short(tmp_path: Path) -> None:
    runner = StressRunner(tmp_path)
    runner.run_batch(SHORT_EXAMPLES, SHORT_SEED)
    stats = runner.stats
    report = "\n".join(summary_lines(stats, seed=SHORT_SEED, wall_s=0.0))
    assert stats.draws == SHORT_EXAMPLES
    assert stats.steady_runs > 0, report
    assert not stats.unhandled, report
    assert not stats.check_failures, report


def test_runner_records_unhandled_and_handled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = StressRunner(tmp_path)
    values = {"x": 1}

    def boom() -> None:
        raise ZeroDivisionError("x")

    assert runner._guard(values, "probe", boom) is None
    assert len(runner.stats.unhandled) == 1 and not runner.stats.ok
    from radtherm.services.types import ExportError

    def handled() -> None:
        raise ExportError("disk")

    runner._guard(values, "probe", handled)
    assert runner.stats.handled["ExportError"] == 1
