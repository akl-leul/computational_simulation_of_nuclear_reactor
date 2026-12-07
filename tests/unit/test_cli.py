import os
import subprocess
import sys
from pathlib import Path

import pytest

from radtherm import __version__
from radtherm.cli import EXIT_OK, main


def test_module_version() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "radtherm", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_OK
    assert "usage: radtherm" in capsys.readouterr().out


def test_app_module_imports_no_qt_at_import_time() -> None:
    """The CLI may import radtherm.app cheaply: Qt loads only when the GUI starts."""
    code = "import sys, radtherm.app; print('PySide6' in sys.modules)"
    proc = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert proc.stdout.strip() == "False"


def test_run_survives_a_narrow_output_encoding(tmp_path: Path) -> None:
    """The reference case prints a warning with '≥'; a cp1252 pipe must not crash the run."""
    env = {**os.environ, "PYTHONIOENCODING": "cp1252"}
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "radtherm",
            "run",
            "--preset",
            "pwr_reference",
            "--out",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr.decode("cp1252", "replace")
    assert b"WARNING" in proc.stdout
