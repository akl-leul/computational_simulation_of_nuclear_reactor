"""Layering guard (Hard Rule 5, ADR-0001).

The core (config, domain, physics, solver) must not import GUI / rendering libraries, and
visualization must not import Qt. Checked statically by parsing every module's imports.
"""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[2] / "src" / "radtherm"

CORE_PACKAGES = ["config", "domain", "physics", "solver", "validation"]
CORE_FORBIDDEN = (
    "PySide6",
    "pyvista",
    "pyvistaqt",
    "vtk",
    "vtkmodules",
    "matplotlib",
    "radtherm.interface",
    "radtherm.visualization",
    "radtherm.services",
)
VIS_FORBIDDEN = ("PySide6", "pyvistaqt", "radtherm.interface")
INTERFACE_FORBIDDEN = tuple(
    f"radtherm.{pkg}" for pkg in ("config", "domain", "physics", "solver", "validation", "io")
)
"""ADR-0001: the GUI reaches the core only through radtherm.services (utils is shared)."""


def _imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
    return names


def _violations(package: str, forbidden: tuple[str, ...]) -> list[str]:
    found = []
    for path in sorted((PKG / package).rglob("*.py")):
        for name in _imports(path):
            if any(name == bad or name.startswith(bad + ".") for bad in forbidden):
                found.append(f"{path.relative_to(PKG)} imports {name}")
    return found


@pytest.mark.parametrize("package", CORE_PACKAGES)
def test_core_has_no_gui_imports(package: str) -> None:
    assert (PKG / package).is_dir()
    assert _violations(package, CORE_FORBIDDEN) == []


def test_visualization_has_no_qt() -> None:
    assert _violations("visualization", VIS_FORBIDDEN) == []


def test_interface_talks_to_core_only_via_services() -> None:
    assert _violations("interface", INTERFACE_FORBIDDEN) == []


def test_guard_detects_violation(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(
        "from PySide6.QtWidgets import QWidget\nimport pyvista as pv\n", encoding="utf-8"
    )
    assert _imports(bad) == ["PySide6.QtWidgets", "pyvista"]


def test_saturation_is_leaf() -> None:
    """physics/saturation.py may only import radtherm.utils (config imports it; ADR-0001)."""
    names = _imports(PKG / "physics" / "saturation.py")
    internal = [n for n in names if n.startswith("radtherm")]
    assert all(n.startswith("radtherm.utils") for n in internal), internal


def test_config_imports_only_leaf_physics() -> None:
    """config may import radtherm.physics.saturation but no other physics module."""
    bad = []
    for path in sorted((PKG / "config").rglob("*.py")):
        for name in _imports(path):
            if name.startswith("radtherm.physics") and name != "radtherm.physics.saturation":
                bad.append(f"{path.name} imports {name}")
    assert bad == []
