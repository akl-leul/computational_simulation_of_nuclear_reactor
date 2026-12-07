import json
from pathlib import Path

import pytest

from radtherm.cli import EXIT_ERROR, EXIT_OK, main
from radtherm.config import load_preset
from radtherm.config.loader import save_case
from radtherm.services.simulation_service import SimulationService
from radtherm.utils.exceptions import ConfigError


def test_cli_steady_preset(
    tmp_path: Path,
    tmp_log_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)
    out = tmp_path / "results"
    assert (
        main(["run", "--preset", "pwr_reference", "--mode", "steady", "--out", str(out)]) == EXIT_OK
    )
    text = capsys.readouterr().out
    assert "331.48 °C" in text
    assert "Wrote 5 files" in text
    data = json.loads((out / "steady_summary.json").read_text(encoding="utf-8"))
    assert data["summary"]["outlet_temperature_K"] == pytest.approx(604.6336364, rel=1e-9)


def test_cli_steady_config_file(
    tmp_path: Path, tmp_log_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)
    cfg = save_case(load_preset("low_flow"), tmp_path / "case.toml")
    assert main(["run", "--config", str(cfg), "--out", str(tmp_path / "o")]) == EXIT_OK
    assert (tmp_path / "o" / "steady_axial.csv").is_file()


def test_cli_bad_config(
    tmp_path: Path,
    tmp_log_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("radtherm.utils.paths.user_log_dir", lambda: tmp_log_dir)
    bad = tmp_path / "bad.toml"
    bad.write_text("[geometry]\nfuel_radius_m = -1\n", encoding="utf-8")
    assert main(["run", "--config", str(bad), "--out", str(tmp_path / "o")]) == EXIT_ERROR
    assert "radtherm: error:" in capsys.readouterr().err
    assert main(["run", "--preset", "nope", "--out", str(tmp_path / "o")]) == EXIT_ERROR


def test_cli_requires_source() -> None:
    with pytest.raises(SystemExit):
        main(["run", "--mode", "steady"])


def test_service_load_rules() -> None:
    svc = SimulationService()
    with pytest.raises(ConfigError, match="exactly one"):
        svc.load()
    with pytest.raises(ConfigError, match="exactly one"):
        svc.load(config="a.toml", preset="pwr_reference")
    assert svc.load(preset="pwr_reference").operating.mass_flow_kg_s == 0.3
