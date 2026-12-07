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
    f"radtherm.{pkg}"
    for pkg in ("config", "domain", "physics", "solver", "validation", "io", "plant", "plant3d")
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


# ---------------------------------------------------------------- v2.0 Power Plant add-on
PLANT_FORBIDDEN = (
    "PySide6",
    "panda3d",
    "direct",
    "simplepbr",
    "gltf",
    "pyvista",
    "pyvistaqt",
    "vtk",
    "vtkmodules",
    "matplotlib",
    "pyqtgraph",
    "radtherm.plant3d",
    "radtherm.interface",
    "radtherm.visualization",
    "radtherm.services",
)
"""PLAN §2.2: the plant model is pure Python + NumPy / SciPy."""
PLANT3D_FORBIDDEN = (
    "PySide6",
    "pyvista",
    "pyvistaqt",
    "vtk",
    "vtkmodules",
    "pyqtgraph",
    "radtherm.interface",
    "radtherm.services",
    "radtherm.visualization",
)
PLANT3D_ALLOWED_PLANT = ("radtherm.plant.state", "radtherm.plant.commands", "radtherm.plant.config")
PLANT_CORE_LINK = "hot_channel.py"
"""The only plant module that may import the v1 core (solver / config / domain)."""


def test_plant_model_has_no_gui_or_engine_imports() -> None:
    assert (PKG / "plant").is_dir()
    assert _violations("plant", PLANT_FORBIDDEN) == []


def test_plant_reaches_v1_core_only_through_the_hot_channel_adapter() -> None:
    core = tuple(f"radtherm.{pkg}" for pkg in ("config", "domain", "physics", "solver"))
    bad = []
    for path in sorted((PKG / "plant").rglob("*.py")):
        if path.name == PLANT_CORE_LINK:
            continue
        for name in _imports(path):
            in_core = any(name == c or name.startswith(c + ".") for c in core)
            # physics.saturation is a leaf module, shared with config
            if in_core and name != "radtherm.physics.saturation":
                bad.append(f"{path.relative_to(PKG)} imports {name}")
    assert bad == []


def test_plant3d_is_qt_free_and_reads_only_plant_state() -> None:
    assert (PKG / "plant3d").is_dir()
    assert _violations("plant3d", PLANT3D_FORBIDDEN) == []
    bad = []
    for path in sorted((PKG / "plant3d").rglob("*.py")):
        for name in _imports(path):
            is_plant = name == "radtherm.plant" or name.startswith("radtherm.plant.")
            if is_plant and not name.startswith(PLANT3D_ALLOWED_PLANT):
                bad.append(f"{path.relative_to(PKG)} imports {name}")
    assert bad == []
