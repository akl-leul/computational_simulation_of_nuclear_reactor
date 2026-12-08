"""C++ runtime preload before Panda3D (Windows DLL conflict with Qt)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from radtherm.plant3d import REQUIRED_MODULES, availability, runtime_dlls


def test_candidates_are_existing_files() -> None:
    for path in runtime_dlls.runtime_candidates():
        assert path.is_file()
        assert path.name.lower() == runtime_dlls.RUNTIME_DLL


def test_bundle_copy_comes_first(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / runtime_dlls.RUNTIME_DLL).write_bytes(b"")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert runtime_dlls.runtime_candidates()[0] == tmp_path / runtime_dlls.RUNTIME_DLL


def test_preload_is_once_and_windows_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runtime_dlls.sys, "platform", "linux")
    assert runtime_dlls.preload_msvc_runtime() is None
    if sys.platform == "win32":
        monkeypatch.setattr(runtime_dlls.sys, "platform", "win32")
        assert runtime_dlls._loaded  # loaded when radtherm.plant3d was imported
        assert runtime_dlls.preload_msvc_runtime() is None


def test_preload_skips_unloadable_copies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    broken = tmp_path / runtime_dlls.RUNTIME_DLL
    broken.write_bytes(b"not a dll")
    monkeypatch.setattr(runtime_dlls.sys, "platform", "win32")
    monkeypatch.setattr(runtime_dlls, "_loaded", [])
    monkeypatch.setattr(runtime_dlls, "runtime_candidates", lambda: [broken])

    def refuse(path: str) -> object:
        raise OSError(f"bad image {path}")

    monkeypatch.setattr(runtime_dlls.ctypes, "WinDLL", refuse, raising=False)
    with caplog.at_level("WARNING", logger="radtherm"):
        assert runtime_dlls.preload_msvc_runtime() is None
    assert "no current" in caplog.text


def test_availability_names_missing_modules(monkeypatch: pytest.MonkeyPatch) -> None:
    import radtherm.plant3d as p3d

    for name in REQUIRED_MODULES:
        pytest.importorskip(name)
    assert availability() == (True, "")
    real = p3d.importlib.util.find_spec
    monkeypatch.setattr(
        p3d.importlib.util,
        "find_spec",
        lambda name: None if name == REQUIRED_MODULES[0] else real(name),
    )
    ok, reason = availability()
    assert not ok
    assert REQUIRED_MODULES[0] in reason and "radtherm[plant]" in reason
