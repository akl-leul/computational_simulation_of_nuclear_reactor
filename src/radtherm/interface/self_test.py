"""``RADTHERM --self-test``: a non-interactive end-to-end check of an installed or frozen build.

It exercises what a missing hidden import or plugin would break: the Qt platform and style
plugins, the icon, the logging config and presets, both solver imports, matplotlib figures, the
blueprint PDF, VTK rendering (interactive when OpenGL is available, else the static fallback),
the Excel and MP4 writers and the settings file. Two steps cover the v2.0 Power Plant add-on: a
short headless plant transient (a reactor trip, with its trend check and CSV output) and the 3D
plant view (Panda3D, simplepbr shaders and the generated assets). It shows no dialog and writes a
JSON report.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import platform
import tempfile
import time
import traceback
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtWidgets import QApplication

from radtherm.interface.main_window import MainWindow
from radtherm.interface.settings import SETTINGS_ENV
from radtherm.services.plant_service import plant3d_availability, run_plant_scenario
from radtherm.services.types import SteadyResult
from radtherm.utils.paths import is_frozen, user_log_dir
from radtherm.version import __version__

__all__ = [
    "DEFAULT_REPORT_NAME",
    "MP4_FRAMES",
    "SelfTestReport",
    "StepResult",
    "default_report_path",
    "isolate_settings",
    "report_path_from",
    "run_self_test",
]

_LOG = logging.getLogger(__name__)
DEFAULT_REPORT_NAME = "selftest.json"
MP4_FRAMES = 10
STEP_TIMEOUT_S = 120.0
TAB_SETTLE_S = 0.5
EXPECTED_SUFFIXES = (".toml", ".csv", ".json", ".xlsx", ".png", ".pdf")
PLANT_MIN_FRAMES = 5
"""Frames the 3D plant view must render (timed) for its step to pass."""
PLANT_SCENARIO = """# Self-test transient: simplified educational model, generic PWR.
name = "Self-test reactor trip"
description = "Trip at 1 s; fission power must fall below 10 % within 5 s."
duration_s = 7.0
record_interval_s = 1.0

[initial]
power_fraction = 1.0
rod_control = "auto"

[[events]]
time_s = 1.0
command = "ReactorTrip"
args = { reason = "self-test" }

[[checks]]
description = "power below 10 % within 5 s"
quantity = "power_fraction"
op = "<"
value = 0.10
at_s = 6.0
"""


@dataclass
class StepResult:
    """One self-test step."""

    name: str
    ok: bool
    seconds: float
    detail: str = ""


@dataclass
class SelfTestReport:
    """The JSON report (``ok`` only if every step passed)."""

    version: str = __version__
    frozen: bool = field(default_factory=is_frozen)
    python: str = field(default_factory=platform.python_version)
    platform: str = field(default_factory=platform.platform)
    qt_platform: str = ""
    interactive_3d: bool | None = None
    started_epoch_s: float = field(default_factory=time.time)
    shown_epoch_s: float | None = None
    steps: list[StepResult] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """All steps passed (and there was at least one)."""
        return bool(self.steps) and all(step.ok for step in self.steps)

    def to_json(self) -> str:
        """The report as indented JSON (with ``ok``)."""
        data: dict[str, Any] = asdict(self)
        data["ok"] = self.ok
        return json.dumps(data, indent=2)


def default_report_path() -> Path:
    """``<user log dir>/selftest.json`` (a windowed exe has no console to print to)."""
    return user_log_dir() / DEFAULT_REPORT_NAME


def _wait(app: QApplication, done: Callable[[], bool], timeout_s: float = STEP_TIMEOUT_S) -> None:
    end = time.perf_counter() + timeout_s
    while not done():
        if time.perf_counter() > end:
            raise TimeoutError(f"no result after {timeout_s:.0f} s")
        app.processEvents()
        time.sleep(0.005)


def _settle(app: QApplication, seconds: float = TAB_SETTLE_S) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()
        time.sleep(0.005)


class _Runner:
    """Runs the steps in order; a failed step is recorded and the next ones still run."""

    def __init__(self, app: QApplication, report: SelfTestReport) -> None:
        self.app = app
        self.report = report
        self.window: MainWindow | None = None

    def step(self, name: str, action: Callable[[], str]) -> bool:
        t0 = time.perf_counter()
        try:
            detail = action()
            if self.window is not None and self.window.last_report is not None:
                raise RuntimeError(f"error dialog shown: {self.window.last_report.text}")
            ok = True
        except Exception as exc:  # recorded in the report: the self-test must not crash
            detail = "".join(traceback.format_exception(exc)).strip()
            _LOG.error("self-test step %s failed: %s", name, exc)
            ok = False
            if self.window is not None:
                self.window.last_report = None
        self.report.steps.append(StepResult(name, ok, time.perf_counter() - t0, detail))
        return ok

    @property
    def win(self) -> MainWindow:
        if self.window is None:
            raise RuntimeError("no window")
        return self.window


def run_self_test(
    app: QApplication,
    make_window: Callable[[], MainWindow],
    report_path: Path,
) -> int:
    """Run every step, write the report to ``report_path`` and return 0 (all ok) or 1."""
    report = SelfTestReport(qt_platform=app.platformName())
    runner = _Runner(app, report)
    work = Path(tempfile.mkdtemp(prefix="radtherm-selftest-"))

    def window() -> str:
        runner.window = make_window()
        runner.win.show()
        _settle(app, 0.05)
        report.shown_epoch_s = time.time()
        return f"preset {runner.win.preset_box.currentText()}"

    def steady() -> str:
        win = runner.win
        win.time_cursor.set_result(None)
        if win.start_run("steady") is None:
            raise RuntimeError("the run did not start")
        _wait(app, lambda: win.time_cursor.result is not None)
        result = win.time_cursor.result
        if not isinstance(result, SteadyResult):
            raise TypeError(f"expected a steady result, got {type(result).__name__}")
        return f"T_out = {result.summary.outlet_temperature_K:.2f} K"

    def tabs() -> str:
        win = runner.win
        names = []
        for index in range(win.results.count()):
            win.results.setCurrentIndex(index)
            _settle(app)
            names.append(win.results.tabText(index))
        win.results.setCurrentWidget(win.viewer)
        _settle(app)
        report.interactive_3d = bool(win.viewer.host.interactive)
        return ", ".join(names)

    def export() -> str:
        written = runner.win.export_folder(work / "export")
        if not written:
            raise RuntimeError("no files written")
        missing = [s for s in EXPECTED_SUFFIXES if not any(p.suffix == s for p in written)]
        if missing:
            raise RuntimeError(f"missing file types: {', '.join(missing)}")
        return f"{len(written)} files"

    def mp4() -> str:
        win = runner.win
        win.results.setCurrentWidget(win.flow)
        _settle(app)
        if win.flow.stale:
            win.flow.rebuild()
        path = work / "flow.mp4"
        job = win.flow.start_recording(path, MP4_FRAMES)
        if job is None:
            raise RuntimeError("the Flow view has nothing to record")
        outcome: list[str] = []
        job.finished.connect(lambda _p: outcome.append("finished"))
        job.failed.connect(lambda r: outcome.append(f"failed: {r.text}"))
        job.cancelled.connect(lambda: outcome.append("cancelled"))
        _wait(app, lambda: bool(outcome))
        if outcome[0] != "finished" or not path.is_file():
            raise RuntimeError(f"recording {outcome[0]}")
        return f"{MP4_FRAMES} frames, {path.stat().st_size} bytes"

    def plant_scenario() -> str:
        path = work / "selftest_trip.toml"
        path.write_text(PLANT_SCENARIO, encoding="utf-8")
        result, files = run_plant_scenario(path, out_dir=work / "plant")
        if not result.passed:
            failed = [c.check.description for c in result.checks if not c.passed]
            raise RuntimeError(f"plant checks failed: {', '.join(failed)}")
        if not files:
            raise RuntimeError("no plant CSV written")
        cause = next((c for c in result.trip_causes if c), "none")
        return f"trip: {cause}; checks passed; {len(files)} files"

    def plant_3d() -> str:
        available, reason = plant3d_availability()
        if not available:
            if is_frozen():  # the installer ships the [plant] extra
                raise RuntimeError(reason)
            return f"skipped (not installed): {reason}"
        win = runner.win
        tab = win.plant
        win.results.setCurrentWidget(tab)
        if tab.mode is None and not tab.failure:
            tab.start()
        _wait(app, lambda: tab.mode is not None or bool(tab.failure))
        if tab.mode is None:
            raise RuntimeError(f"3D plant view did not start: {tab.failure}")

        def rendered() -> bool:
            stats = tab.view3d.stats()
            return tab.mode is None or (stats is not None and stats.frames >= PLANT_MIN_FRAMES)

        with contextlib.suppress(TimeoutError):  # reported below with the view's state
            _wait(app, rendered)
        info = tab.view3d.info
        stats = tab.view3d.stats()
        if info is None or stats is None or stats.frames < PLANT_MIN_FRAMES:
            raise RuntimeError(
                f"the 3D plant view rendered too few frames (mode {tab.mode}, timer "
                f"{tab.timer.isActive()}, visible {tab.isVisible()}, {tab.message.text()})"
            )
        result = (
            f"{tab.mode}, {info.renderer}, quality {tab.view3d.quality.name}, "
            f"{stats.frames} frames, p50 {stats.p50_ms:.1f} ms"
        )
        win.results.setCurrentWidget(win.viewer)
        tab.stop()
        return result

    if runner.step("window", window):
        for name, action in (("steady run", steady), ("tabs", tabs)):
            runner.step(name, action)
        runner.step("results folder export", export)
        runner.step("mp4 export", mp4)
        runner.step("plant scenario", plant_scenario)
        runner.step("power plant 3d", plant_3d)
    if runner.window is not None:
        runner.window.close()
        _settle(app, 0.1)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report.to_json(), encoding="utf-8")
    _LOG.info("self-test %s; report %s", "passed" if report.ok else "FAILED", report_path)
    return 0 if report.ok else 1


def isolate_settings() -> None:
    """Point the GUI settings at a temp file unless the caller already chose one."""
    if not os.environ.get(SETTINGS_ENV):
        folder = Path(tempfile.mkdtemp(prefix="radtherm-selftest-settings-"))
        os.environ[SETTINGS_ENV] = str(folder / "radtherm-gui.ini")


def report_path_from(argv: list[str]) -> Path | None:
    """The ``--self-test[=PATH]`` value, ``None`` if the option is absent."""
    for arg in argv:
        if arg == "--self-test":
            return default_report_path()
        if arg.startswith("--self-test="):
            return Path(arg.split("=", 1)[1])
    return None
