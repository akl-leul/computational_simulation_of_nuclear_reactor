import json
from pathlib import Path

import pytest

from radtherm.cli import EXIT_ERROR, EXIT_OK, main
from radtherm.config.loader import save_case
from tests.steady_case import modified


def test_cli_transient(
    tmp_path: Path,
    tmp_log_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)
    case = modified(
        scenario={"kind": "mass_flow_step", "time_s": 1.0, "flow_factor": 0.9},
        **{"numerics.end_time_s": 5.0},
    )
    cfg = save_case(case, tmp_path / "case.toml")
    out = tmp_path / "out"
    rc = main(["run", "--config", str(cfg), "--mode", "transient", "--out", str(out)])
    assert rc == EXIT_OK
    text = capsys.readouterr().out
    assert "transient mass_flow_step completed" in text
    data = json.loads((out / "transient_summary.json").read_text(encoding="utf-8"))
    assert data["n_steps"] == 50
    assert not (out / "transient_axial.csv").exists()


def test_cli_transient_bad_case(
    tmp_path: Path, tmp_log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)
    bad = tmp_path / "bad.toml"
    bad.write_text("not = [valid", encoding="utf-8")
    assert main(["run", "--config", str(bad), "--mode", "transient"]) == EXIT_ERROR
