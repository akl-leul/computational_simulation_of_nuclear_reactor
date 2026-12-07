import subprocess
import sys

import pytest

from radtherm import __version__
from radtherm.cli import EXIT_NOT_IMPLEMENTED, EXIT_OK, main


def test_module_version() -> None:
    proc = subprocess.run(
        [sys.executable, "-m", "radtherm", "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert __version__ in proc.stdout


def test_run_transient_not_implemented(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--preset", "pwr_reference", "--mode", "transient"]) == (
        EXIT_NOT_IMPLEMENTED
    )
    assert "Phase 06" in capsys.readouterr().err


def test_no_command_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == EXIT_OK
    assert "usage: radtherm" in capsys.readouterr().out


def test_gui_placeholder() -> None:
    from radtherm.app import main as gui_main

    assert gui_main() == EXIT_NOT_IMPLEMENTED
