import subprocess
import sys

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
