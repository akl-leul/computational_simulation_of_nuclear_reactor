# Packaging

Windows release build of RADTHERM: a PyInstaller **one-folder** app and an **Inno Setup 6**
installer.

| File | Purpose |
|---|---|
| `radtherm.spec` | PyInstaller spec → `dist/RADTHERM/` with `RADTHERM.exe` (windowed GUI) and `radtherm-cli.exe` (console CLI) sharing `_internal/` |
| `entry_gui.py`, `entry_cli.py` | entry scripts for the two executables |
| `installer.iss` | Inno Setup script → `dist/installer/RADTHERM-Setup-<version>.exe` |
| `disclaimer.txt` | educational-use notice shown before installing |
| `assets/radtherm.ico` | icon (generated from `src/radtherm/interface/resources/radtherm.svg` by `scripts/make_icon.py`) |

## Build locally

Requirements: the dev environment (`pip install -e ".[dev]"`, which includes PyInstaller) and
Inno Setup 6 (`winget install JRSoftware.InnoSetup`, or from jrsoftware.org).

```powershell
python scripts/build_release.py
```

This runs, in order: the icon, PyInstaller, `scripts/check_frozen_build.py` (the GUI self-test
`RADTHERM.exe --self-test` and a CLI steady run, from a stripped environment, with cold and warm
start times), and Inno Setup. It writes `artifacts/phase-14/build.md`.

Options:

- `--test-installer`: a silent per-user install into a temp folder, the same checks on the
  installed copy, a check of the Start-menu shortcuts, then a silent uninstall.
- `--skip-pyinstaller`: reuse an existing `dist/RADTHERM/`.
- `--ci`: GUI self-tests off-screen (no GPU desktop) and fail if Inno Setup is missing.

To build only one piece:

```powershell
pyinstaller --noconfirm --clean packaging/radtherm.spec
python scripts/check_frozen_build.py --app-dir dist/RADTHERM
iscc /DAppVersion=2.0.0 packaging\installer.iss
```

## Release on GitHub

Pushing a tag `v<version>` (for example `v2.0.0`) runs `.github/workflows/release.yml` on a
Windows runner. It checks that the tag matches `radtherm.__version__`, runs the quality gates,
runs `scripts/build_release.py --ci`, and publishes a GitHub Release with the installer and the
CHANGELOG section for that version.

## Notes

- The executables and the installer are **not code-signed**; UPX compression is off to reduce
  antivirus false positives.
- CoolProp (optional extra) is not bundled; the frozen app uses the default property model.
- The ffmpeg binary from `imageio-ffmpeg` is bundled for MP4 export.
- The self-test writes its JSON report to `%LOCALAPPDATA%\RADTHERM\radtherm\Logs\selftest.json`
  unless a path is given (`--self-test=<path>`).
