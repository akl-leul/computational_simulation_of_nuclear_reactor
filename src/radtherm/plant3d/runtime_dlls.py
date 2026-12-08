"""Load a current Microsoft C++ runtime before Panda3D on Windows.

Panda3D 1.10 wheels ship ``MSVCP140.dll`` version 14.0 (2015). Qt 6 needs 14.4 or newer. Windows
keeps the first ``MSVCP140.dll`` it loads for the whole process, so importing ``panda3d.core``
before Qt makes PySide6 crash later with an access violation. Loading the runtime that ships with
PySide6 / shiboken6 (or, failing that, the system one) by full path first avoids this.

The module only touches DLL files. It never imports Qt (the plant3d layer stays Qt-free).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

import ctypes
import importlib.util
import logging
import os
import sys
from pathlib import Path

__all__ = ["RUNTIME_DLL", "preload_msvc_runtime", "runtime_candidates"]

_log = logging.getLogger(__name__)

RUNTIME_DLL = "msvcp140.dll"
"""The C++ runtime DLL Panda3D and Qt disagree on."""

_WINDLL_LOADER = "WinDLL"
"""The ctypes loader for Windows DLLs."""

_PACKAGES_WITH_RUNTIME = ("shiboken6", "PySide6")

_loaded: list[object] = []


def runtime_candidates() -> list[Path]:
    """Places a new enough ``msvcp140.dll`` can be loaded from, best first.

    A PyInstaller bundle has them in its ``_internal`` folder (``sys._MEIPASS``); a normal install
    has them inside the shiboken6 / PySide6 packages; the system copy comes last.
    """
    found: list[Path] = []
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        found.append(Path(bundle) / RUNTIME_DLL)
    for package in _PACKAGES_WITH_RUNTIME:
        spec = importlib.util.find_spec(package)
        if spec is not None and spec.submodule_search_locations:
            found.extend(Path(loc) / RUNTIME_DLL for loc in spec.submodule_search_locations)
    system_root = os.environ.get("SYSTEMROOT")
    if system_root:
        found.append(Path(system_root) / "System32" / RUNTIME_DLL)
    return [path for path in found if path.is_file()]


def _on_windows() -> bool:
    """Whether this is Windows, read at call time (a plain bool keeps mypy checking both paths)."""
    return sys.platform == "win32"


def preload_msvc_runtime() -> Path | None:
    """Load the best runtime candidate once (Windows only).

    Returns:
        The DLL that was loaded, or None (not Windows, already done, or nothing found).
    """
    if not _on_windows() or _loaded:
        return None
    # looked up at run time: ctypes only defines WinDLL on Windows (and for mypy on Linux)
    load_dll = getattr(ctypes, _WINDLL_LOADER)
    for path in runtime_candidates():
        try:
            _loaded.append(load_dll(str(path)))
        except OSError as exc:  # a broken or foreign-architecture copy: try the next one
            _log.debug("could not load %s: %s", path, exc)
            continue
        _log.debug("preloaded %s before Panda3D", path)
        return path
    _log.warning("no current %s found; Panda3D may conflict with Qt", RUNTIME_DLL)
    return None
