"""Layering guard (Hard Rule 5, ADR-0001).

The core (config, domain, physics, solver) must not import GUI / rendering libraries, and
visualization must not import Qt. Checked statically by parsing every module's imports.
"""

import ast
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[2] / "src" / "radtherm"

CORE_PACKAGES = ["config", "domain", "physics", "solver"]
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


def test_guard_detects_violation(tmp_path: Path) -> None:
    bad = tmp_path / "bad.py"
    bad.write_text(
        "from PySide6.QtWidgets import QWidget\nimport pyvista as pv\n", encoding="utf-8"
    )
    assert _imports(bad) == ["PySide6.QtWidgets", "pyvista"]
