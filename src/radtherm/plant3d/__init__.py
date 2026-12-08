"""3D power-plant world (Panda3D). Never imports Qt, PyVista or the interface.

Reads plant state only (``radtherm.plant.state``, ``plant.commands``, ``plant.config``); it never
computes physics. Panda3D is an optional dependency (the ``[plant]`` extra):
:func:`availability` says whether it can be used.

Owner: Siyam S. Buzuneh (world, assets, navigation) · Leul A. Kassahun (engine, embedding).
"""

from __future__ import annotations

import importlib.util

from radtherm.plant3d.runtime_dlls import preload_msvc_runtime

__all__ = ["REQUIRED_MODULES", "availability"]

REQUIRED_MODULES = ("panda3d", "simplepbr", "gltf")
"""Import names of the ``[plant]`` extra needed for the 3D world."""


def availability() -> tuple[bool, str]:
    """Whether the 3D world can run, and why not.

    Returns:
        ``(True, "")`` if every required module is installed, otherwise ``(False, reason)``.
    """
    missing = [name for name in REQUIRED_MODULES if importlib.util.find_spec(name) is None]
    if missing:
        return False, (
            "The 3D plant needs the optional packages "
            + ", ".join(missing)
            + ". Install them with: pip install radtherm[plant]"
        )
    return True, ""


preload_msvc_runtime()
