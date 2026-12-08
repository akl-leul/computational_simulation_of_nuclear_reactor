"""``radtherm plant list`` / ``radtherm plant run`` (headless scenarios)."""

from __future__ import annotations

from pathlib import Path

import pytest

from radtherm.cli import EXIT_CHECKS_FAILED, EXIT_ERROR, EXIT_OK, main

SHORT = """name = "short"
description = "two seconds at full power"
duration_s = 2.0
[initial]
power_fraction = 1.0
[[checks]]
description = "still at power"
quantity = "power_fraction"
op = ">"
value = {value}
at_s = 2.0
"""


@pytest.fixture(autouse=True)
def _temp_logs(tmp_log_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)


def test_plant_list(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["plant", "list"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "01_steady_100" in out and "09_startup_hot_standby" in out
    assert "educational" in out


def test_plant_without_subcommand_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["plant"]) == EXIT_OK
    assert "usage" in capsys.readouterr().out


def test_plant_run_writes_csv(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sc = tmp_path / "short.toml"
    sc.write_text(SHORT.format(value=0.9), encoding="utf-8")
    out = tmp_path / "out"
    assert main(["plant", "run", "--scenario", str(sc), "--out", str(out)]) == EXIT_OK
    text = capsys.readouterr().out
    assert "[PASS] still at power" in text
    assert "Wrote 3 files" in text
    assert (out / "trends.csv").is_file()


def test_plant_run_failed_check_exit_code(tmp_path: Path) -> None:
    sc = tmp_path / "short.toml"
    sc.write_text(SHORT.format(value=1.5), encoding="utf-8")
    code = main(["plant", "run", "--scenario", str(sc), "--out", str(tmp_path / "o")])
    assert code == EXIT_CHECKS_FAILED


def test_plant_run_unknown_scenario_is_friendly(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["plant", "run", "--scenario", "nope", "--out", str(tmp_path / "o")])
    assert code == EXIT_ERROR
    err = capsys.readouterr().err
    assert "no plant scenario 'nope'" in err
    assert "01_steady_100" in err
    assert "Traceback" not in err


def test_plant_run_invalid_scenario_lists_problems(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sc = tmp_path / "bad.toml"
    sc.write_text('name="b"\ndescription="d"\nduration_s=-1\n[initial]\npower_fraction=1\n')
    assert main(["plant", "run", "--scenario", str(sc)]) == EXIT_ERROR
    assert "duration_s" in capsys.readouterr().err
