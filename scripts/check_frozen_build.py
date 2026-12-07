"""Check a frozen (PyInstaller) or installed RADTHERM folder from a stripped environment.

Usage::

    python scripts/check_frozen_build.py [--app-dir DIR] [--out JSON] [--warm N] [--offscreen]

Runs, from ``--app-dir`` (default ``dist/RADTHERM``):

1. ``RADTHERM.exe --self-test=<json>``, the first launch (cold start), then ``--warm`` more
   launches (warm starts);
2. ``radtherm-cli.exe run --preset pwr_reference --mode steady`` and ``--version``.

Each process gets a **stripped environment**: ``PATH`` is the Windows system folders only, with
no ``PYTHON*``, ``QT_*`` or ``VIRTUAL_ENV`` variables, a fresh temp working directory, and
``LOCALAPPDATA`` / ``APPDATA`` / ``RADTHERM_SETTINGS_FILE`` in a temp folder (so the user's own
logs and settings are untouched). That approximates a machine without Python or Qt; it is not
a clean machine.

Start time = wall time from just before ``CreateProcess`` (parent clock) to the window's first
show (``shown_epoch_s`` in the self-test report, same machine clock). ``--offscreen`` sets
``QT_QPA_PLATFORM=offscreen`` (CI runners have no GPU desktop).
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_APP_DIR = ROOT / "dist" / "RADTHERM"
GUI_EXE = "RADTHERM.exe"
CLI_EXE = "radtherm-cli.exe"
TIMEOUT_S = 600
KEEP_VARS = (
    "SYSTEMROOT",
    "SYSTEMDRIVE",
    "WINDIR",
    "COMSPEC",
    "PATHEXT",
    "OS",
    "PROCESSOR_ARCHITECTURE",
    "NUMBER_OF_PROCESSORS",
    "USERNAME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "COMPUTERNAME",
)


def stripped_env(home: Path, *, offscreen: bool) -> dict[str, str]:
    """A minimal environment: system PATH only, per-user folders under ``home``."""
    env = {k: v for k, v in os.environ.items() if k.upper() in KEEP_VARS}
    root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    env["PATH"] = os.pathsep.join([rf"{root}\System32", root, rf"{root}\System32\Wbem"])
    for name in ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP"):
        folder = home / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        env[name] = str(folder)
    env["RADTHERM_SETTINGS_FILE"] = str(home / "settings" / "radtherm-gui.ini")
    if offscreen:
        env["QT_QPA_PLATFORM"] = "offscreen"
    return env


def folder_size(path: Path) -> int:
    """Total bytes of the files under ``path``."""
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def self_test(app_dir: Path, home: Path, report: Path, *, offscreen: bool) -> dict[str, Any]:
    """Launch the GUI self-test once; returns its report plus exit code and start time."""
    env = stripped_env(home, offscreen=offscreen)
    work = Path(tempfile.mkdtemp(dir=home))
    t0 = time.time()
    proc = subprocess.run(
        [str(app_dir / GUI_EXE), f"--self-test={report}"],
        cwd=work,
        env=env,
        timeout=TIMEOUT_S,
        check=False,
    )
    wall = time.time() - t0
    data: dict[str, Any] = (
        json.loads(report.read_text(encoding="utf-8")) if report.is_file() else {"ok": False}
    )
    shown = data.get("shown_epoch_s")
    data["exit_code"] = proc.returncode
    data["start_s"] = (shown - t0) if isinstance(shown, float) else None
    data["process_wall_s"] = wall
    return data


def cli_checks(app_dir: Path, home: Path) -> dict[str, Any]:
    """``radtherm-cli --version`` and a steady run of the reference preset."""
    env = stripped_env(home, offscreen=False)
    work = Path(tempfile.mkdtemp(dir=home))
    version = subprocess.run(
        [str(app_dir / CLI_EXE), "--version"],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        check=False,
    )
    run = subprocess.run(
        [
            str(app_dir / CLI_EXE),
            "run",
            "--preset",
            "pwr_reference",
            "--mode",
            "steady",
            "--out",
            str(work / "out"),
        ],
        cwd=work,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_S,
        check=False,
    )
    files = sorted(p.name for p in (work / "out").glob("*")) if (work / "out").is_dir() else []
    return {
        "version_exit": version.returncode,
        "version": version.stdout.strip(),
        "run_exit": run.returncode,
        "run_files": files,
        "run_stdout_head": run.stdout.splitlines()[:3],
        "run_stderr_tail": run.stderr.splitlines()[-5:],
    }


def check(app_dir: Path, warm: int, *, offscreen: bool) -> dict[str, Any]:
    """Run every check; the result dict has ``ok``."""
    home = Path(tempfile.mkdtemp(prefix="radtherm-frozen-check-"))
    cold = self_test(app_dir, home, home / "selftest-cold.json", offscreen=offscreen)
    warm_runs = [
        self_test(app_dir, home, home / f"selftest-warm-{k}.json", offscreen=offscreen)
        for k in range(warm)
    ]
    cli = cli_checks(app_dir, home)
    warm_starts = [r["start_s"] for r in warm_runs if r.get("start_s") is not None]
    ok = (
        cold.get("ok") is True
        and cold["exit_code"] == 0
        and all(r.get("ok") is True for r in warm_runs)
        and cli["version_exit"] == 0
        and cli["run_exit"] == 0
        and bool(cli["run_files"])
    )
    return {
        "ok": ok,
        "app_dir": str(app_dir),
        "app_dir_bytes": folder_size(app_dir),
        "offscreen": offscreen,
        "cold_start_s": cold.get("start_s"),
        "warm_start_s": warm_starts,
        "warm_start_median_s": statistics.median(warm_starts) if warm_starts else None,
        "cold_self_test": cold,
        "warm_ok": [r.get("ok") is True for r in warm_runs],
        "cli": cli,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--app-dir", type=Path, default=DEFAULT_APP_DIR)
    parser.add_argument("--out", type=Path, default=None, help="write the result JSON here")
    parser.add_argument("--warm", type=int, default=5, help="warm launches after the first")
    parser.add_argument("--offscreen", action="store_true")
    args = parser.parse_args(argv)
    if not (args.app_dir / GUI_EXE).is_file():
        print(f"no {GUI_EXE} in {args.app_dir}", file=sys.stderr)
        return 2
    result = check(args.app_dir, args.warm, offscreen=args.offscreen)
    text = json.dumps(result, indent=2)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    steps = result["cold_self_test"].get("steps", [])
    for step in steps:
        print(f"  {'ok ' if step['ok'] else 'FAIL'} {step['name']:<24} {step['seconds']:7.2f} s")
        if not step["ok"]:
            print("      " + step["detail"].replace("\n", "\n      "))
    cold = result["cold_start_s"]
    warm = result["warm_start_median_s"]
    print(f"cold start: {cold:.2f} s" if cold is not None else "cold start: n/a")
    print(f"warm start (median of {args.warm}): {warm:.2f} s" if warm is not None else "warm: n/a")
    print(
        f"CLI: version exit {result['cli']['version_exit']}, run exit {result['cli']['run_exit']}"
    )
    print("RESULT:", "PASS" if result["ok"] else "FAIL")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
