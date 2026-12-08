"""``RADTHERM --self-test`` run in-process (offscreen Qt, static 3D fallback)."""

from __future__ import annotations

import json
import os
from pathlib import Path

import imageio.v3 as iio
import pytest
from pytestqt.qtbot import QtBot

import radtherm.app as app_module
from radtherm.interface import self_test
from radtherm.interface.main_window import MainWindow
from radtherm.interface.settings import SETTINGS_ENV
from radtherm.version import __version__

STEPS = [
    "window",
    "steady run",
    "tabs",
    "results folder export",
    "mp4 export",
    "plant scenario",
    "power plant 3d",
]


@pytest.fixture
def no_logging_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app_module, "configure_logging", lambda: None)


def _report(path: Path) -> dict[str, object]:
    data: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return data


def test_self_test_passes(
    qtbot: QtBot,
    require_gl: None,
    settings_file: Path,
    no_logging_setup: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recorded: list[Path] = []
    real = MainWindow.export_folder

    def export_folder(self: MainWindow, out_root: Path) -> list[Path] | None:
        recorded.append(out_root)
        return real(self, out_root)

    monkeypatch.setattr(MainWindow, "export_folder", export_folder)
    path = tmp_path / "report.json"
    assert app_module.main([f"--self-test={path}"]) == 0
    data = _report(path)
    assert data["ok"] is True
    assert data["version"] == __version__
    assert data["frozen"] is False
    assert data["qt_platform"] == "offscreen"
    assert data["interactive_3d"] is False
    steps = data["steps"]
    assert isinstance(steps, list)
    assert [s["name"] for s in steps] == STEPS
    assert all(s["ok"] and s["seconds"] > 0 for s in steps)
    plant_3d = steps[-1]
    assert "frames" in plant_3d["detail"], plant_3d  # the [plant] extra is installed here
    assert isinstance(data["shown_epoch_s"], float)
    assert data["shown_epoch_s"] >= data["started_epoch_s"]  # type: ignore[operator]
    exported = list(recorded[0].rglob("*"))
    assert {p.suffix for p in exported} >= set(self_test.EXPECTED_SUFFIXES)
    mp4 = recorded[0].parent / "flow.mp4"
    assert len(list(iio.imiter(mp4))) == self_test.MP4_FRAMES


def test_self_test_reports_failure(
    qtbot: QtBot,
    require_gl: None,
    settings_file: Path,
    no_logging_setup: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(self: MainWindow, out_root: Path) -> list[Path] | None:
        raise OSError("disk full")

    monkeypatch.setattr(MainWindow, "export_folder", broken)
    path = tmp_path / "report.json"
    assert app_module.main([f"--self-test={path}"]) == 1
    data = _report(path)
    assert data["ok"] is False
    steps = {s["name"]: s for s in data["steps"]}  # type: ignore[attr-defined]
    assert not steps["results folder export"]["ok"]
    assert "disk full" in steps["results folder export"]["detail"]
    assert steps["mp4 export"]["ok"]  # the later steps still ran


def test_error_dialog_fails_the_step(
    qtbot: QtBot,
    require_gl: None,
    settings_file: Path,
    no_logging_setup: None,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def dialog(self: MainWindow, out_root: Path) -> list[Path] | None:
        self.show_error("cannot write")
        return [out_root / f"x{suffix}" for suffix in self_test.EXPECTED_SUFFIXES]

    monkeypatch.setattr(MainWindow, "export_folder", dialog)
    path = tmp_path / "report.json"
    assert app_module.main([f"--self-test={path}"]) == 1
    steps = {s["name"]: s for s in _report(path)["steps"]}  # type: ignore[attr-defined]
    assert "error dialog shown" in steps["results folder export"]["detail"]
    assert steps["mp4 export"]["ok"]


def test_report_path_from() -> None:
    assert self_test.report_path_from(["--x"]) is None
    assert self_test.report_path_from(["--self-test"]) == self_test.default_report_path()
    assert self_test.report_path_from(["--self-test=a/b.json"]) == Path("a/b.json")


def test_isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv(SETTINGS_ENV, str(tmp_path / "mine.ini"))
    self_test.isolate_settings()
    assert os.environ[SETTINGS_ENV] == str(tmp_path / "mine.ini")
    monkeypatch.delenv(SETTINGS_ENV)
    self_test.isolate_settings()
    assert os.environ[SETTINGS_ENV].endswith("radtherm-gui.ini")
    assert "radtherm-selftest-settings" in os.environ[SETTINGS_ENV]
