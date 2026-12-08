"""Build the RADTHERM Windows release: icon → PyInstaller → frozen checks → installer → report.

Usage::

    python scripts/build_release.py [--skip-pyinstaller] [--test-installer] [--ci] [--warm N]

Steps:

1. ``scripts/make_icon.py`` → ``packaging/assets/radtherm.ico``;
2. PyInstaller with ``packaging/radtherm.spec`` → ``dist/RADTHERM/`` (one folder);
3. ``scripts/check_frozen_build.py`` on that folder (stripped environment, cold + warm starts);
4. Inno Setup (``ISCC.exe`` on ``PATH`` or in its default install folders) with
   ``packaging/installer.iss`` → ``dist/installer/RADTHERM-Setup-<version>.exe``;
5. with ``--test-installer``: a silent per-user install into a temp folder, the same checks on
   the installed folder, the Start-menu shortcuts checked, then a silent uninstall;
6. ``artifacts/phase-14/build.md`` (+ ``build.json``) with sizes and timings.

``--ci`` runs the GUI self-tests with ``QT_QPA_PLATFORM=offscreen`` and fails if Inno Setup is
missing. All numbers are measured on the machine that runs the script.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "src"))

import check_frozen_build  # noqa: E402
import make_icon  # noqa: E402

from radtherm.version import __version__  # noqa: E402

SPEC = ROOT / "packaging" / "radtherm.spec"
ISS = ROOT / "packaging" / "installer.iss"
DIST = ROOT / "dist"
APP_DIR = DIST / "RADTHERM"
INSTALLER = DIST / "installer" / f"RADTHERM-Setup-{__version__}.exe"
DEFAULT_OUT = ROOT / "artifacts" / "phase-14"
ISCC_PLACES = (
    Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
    Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
    / "Inno Setup 6"
    / "ISCC.exe",
    Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Inno Setup 6" / "ISCC.exe",
)
START_MENU = (
    Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
)
UNINSTALL_WAIT_S = 120.0
MB = 1024 * 1024


def find_iscc() -> Path | None:
    """``ISCC.exe`` from ``PATH`` or the default Inno Setup 6 folders."""
    found = shutil.which("ISCC") or shutil.which("iscc")
    if found:
        return Path(found)
    return next((p for p in ISCC_PLACES if p.is_file()), None)


def timed(label: str, cmd: list[str]) -> float:
    """Run ``cmd`` (output streamed), fail on a non-zero exit, return the wall time."""
    print(f"== {label}: {' '.join(cmd)}", flush=True)
    t0 = time.perf_counter()
    subprocess.run(cmd, cwd=ROOT, check=True)
    return time.perf_counter() - t0


def pyinstaller() -> float:
    return timed(
        "PyInstaller",
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--log-level",
            "WARN",
            "--distpath",
            str(DIST),
            "--workpath",
            str(ROOT / "build" / "pyinstaller"),
            str(SPEC),
        ],
    )


def installer(iscc: Path) -> float:
    return timed("Inno Setup", [str(iscc), "/Q", f"/DAppVersion={__version__}", str(ISS)])


def test_installer(warm: int, *, offscreen: bool) -> dict[str, Any]:
    """Silent per-user install → checks → silent uninstall; returns what was observed."""
    target = Path(tempfile.mkdtemp(prefix="radtherm-install-test-")) / "RADTHERM"
    log = target.parent / "install.log"
    t0 = time.perf_counter()
    subprocess.run(
        [
            str(INSTALLER),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/CURRENTUSER",
            f"/DIR={target}",
            "/NOICONS=0",
            f"/LOG={log}",
        ],
        check=True,
    )
    install_s = time.perf_counter() - t0
    group = START_MENU / "RADTHERM"
    shortcuts = sorted(p.name for p in group.glob("*.lnk")) if group.is_dir() else []
    result = check_frozen_build.check(target, warm, offscreen=offscreen)
    uninstaller = target / "unins000.exe"
    subprocess.run([str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], check=True)
    end = time.perf_counter() + UNINSTALL_WAIT_S
    while (uninstaller.exists() or group.exists()) and time.perf_counter() < end:
        time.sleep(0.5)  # the uninstaller relaunches itself from %TEMP% and returns early
    leftovers = (
        sorted(str(p.relative_to(target)) for p in target.rglob("*")) if target.exists() else []
    )
    return {
        "install_s": install_s,
        "installed_dir": str(target),
        "shortcuts": shortcuts,
        "check": result,
        "uninstalled": not uninstaller.exists(),
        "shortcuts_removed": not group.exists(),
        "leftover_files": leftovers,
    }


def report_md(data: dict[str, Any]) -> str:
    """The human-readable build report."""
    check = data["check"]
    lines = [
        f"# RADTHERM {__version__} — Windows build report",
        "",
        f"Measured on this machine, {time.strftime('%Y-%m-%d %H:%M')}. "
        f"Python {sys.version.split()[0]}.",
        "",
        "| Item | Value |",
        "|---|---|",
        f"| PyInstaller build time | {data.get('pyinstaller_s', 0):.0f} s |",
        f"| `dist/RADTHERM/` size | {check['app_dir_bytes'] / MB:.0f} MB |",
    ]
    if data.get("installer_bytes"):
        lines += [
            f"| Inno Setup compile time | {data['iscc_s']:.0f} s |",
            f"| `{INSTALLER.name}` size | {data['installer_bytes'] / MB:.1f} MB |",
        ]
    else:
        lines.append("| Installer | not built (Inno Setup not found) |")
    view = "interactive" if check["cold_self_test"].get("interactive_3d") else "static fallback"
    cold = check["cold_start_s"]
    warm = check["warm_start_median_s"]
    lines += [
        f"| Cold start (first launch after the build) | {cold:.2f} s |"
        if cold
        else "| Cold start | n/a |",
        f"| Warm start (median of {len(check['warm_start_s'])}) | {warm:.2f} s |"
        if warm
        else "| Warm start | n/a |",
        f"| 3D view in the self-test | {view} |",
        f"| Qt platform | {check['cold_self_test'].get('qt_platform')} |",
        f"| Frozen self-test + CLI checks | {'PASS' if check['ok'] else 'FAIL'} |",
    ]
    if "installed" in data:
        inst = data["installed"]
        ic = inst["check"]
        lines += [
            f"| Silent per-user install | {inst['install_s']:.1f} s |",
            f"| Start-menu shortcuts | {', '.join(inst['shortcuts']) or 'none'} |",
            f"| Installed self-test + CLI checks | {'PASS' if ic['ok'] else 'FAIL'} |",
            f"| Installed cold start | {ic['cold_start_s']:.2f} s |"
            if ic["cold_start_s"]
            else "| Installed cold start | n/a |",
            "| Uninstall removed the program / shortcuts | "
            f"{inst['uninstalled']} / {inst['shortcuts_removed']} |",
            f"| Files left after uninstall | {len(inst['leftover_files'])} |",
        ]
    lines += [
        "",
        "Start time = launch (parent clock, just before CreateProcess) → main window first shown",
        '(reported by the exe). "Cold" is the first launch after the build: the OS file cache',
        "is partly warm from the build itself, so a launch after a reboot may be slower.",
        "The checks run with a stripped environment (system PATH only, no Python / Qt variables,",
        "per-user folders in a temp folder); this approximates, but is not, a clean machine.",
        "",
        "Self-test steps (first launch):",
        "",
        "| Step | OK | Seconds | Detail |",
        "|---|---|---|---|",
    ]
    for step in check["cold_self_test"].get("steps", []):
        detail = step["detail"].splitlines()[-1] if step["detail"] else ""
        mark = "✅" if step["ok"] else "❌"
        lines.append(f"| {step['name']} | {mark} | {step['seconds']:.2f} | {detail} |")
    files = ", ".join(check["cli"]["run_files"])
    lines += ["", f"CLI: `{check['cli']['version']}`; steady run wrote {files}."]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-pyinstaller", action="store_true")
    parser.add_argument("--test-installer", action="store_true")
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--warm", type=int, default=5)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    # the report has arrows and check marks; a cp1252 console must not crash the build at the end
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    data: dict[str, Any] = {"version": __version__}

    make_icon.main([])
    if not args.skip_pyinstaller:
        data["pyinstaller_s"] = pyinstaller()
    print("== frozen checks", flush=True)
    data["check"] = check_frozen_build.check(APP_DIR, args.warm, offscreen=args.ci)
    iscc = find_iscc()
    if iscc is None:
        print("Inno Setup (ISCC.exe) not found: installer skipped", file=sys.stderr)
        if args.ci:
            return 1
    else:
        data["iscc_s"] = installer(iscc)
        data["installer_bytes"] = INSTALLER.stat().st_size
        if args.test_installer:
            print("== installer test", flush=True)
            data["installed"] = test_installer(args.warm, offscreen=args.ci)

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "build.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    (args.out / "build.md").write_text(report_md(data), encoding="utf-8")
    print((args.out / "build.md").read_text(encoding="utf-8"))
    ok = data["check"]["ok"] and (
        "installed" not in data
        or (
            data["installed"]["check"]["ok"]
            and data["installed"]["uninstalled"]
            and data["installed"]["shortcuts_removed"]
            and len(data["installed"]["shortcuts"]) >= 3
        )
    )
    print("BUILD:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
