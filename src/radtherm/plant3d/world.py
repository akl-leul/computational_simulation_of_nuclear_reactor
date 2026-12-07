"""The plant scene graph: lights, ground and the generated plant models.

M1 ships a placeholder site (ground, a containment-like lathe, a cooling tower, 1 000 instanced
cylinders standing in for the rods) that exercises the pipeline: simplepbr with shadows, a
generated ``.glb`` and instancing. Later milestones replace the contents, not the interface.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from radtherm.plant3d.meshgen import Material, MeshNode, box, cylinder, lathe, write_glb

__all__ = ["SpikeScene", "build_spike_scene"]

SUN_HPR = (35.0, -55.0, 0.0)
SUN_SHADOW_PX = 2048
AMBIENT = (0.25, 0.27, 0.3, 1.0)
SUN_COLOUR = (3.0, 2.9, 2.7, 1.0)
GROUND_SIZE_M = (400.0, 400.0, 0.2)
INSTANCE_GRID = 32
INSTANCE_PITCH_M = 1.5
CAMERA_POS = (60.0, -140.0, 70.0)
CAMERA_TARGET = (0.0, 30.0, 15.0)

CONCRETE = Material("concrete", (0.62, 0.62, 0.6, 1.0), metallic=0.0, roughness=0.9)
STEEL = Material("steel", (0.56, 0.57, 0.58, 1.0), metallic=0.9, roughness=0.35)
GRASS = Material("ground", (0.25, 0.33, 0.2, 1.0), metallic=0.0, roughness=1.0)
ZIRCALOY = Material("zircaloy", (0.7, 0.72, 0.74, 1.0), metallic=0.8, roughness=0.3)


@dataclass(frozen=True)
class SpikeScene:
    """Handles to the spike scene's nodes (for tests and the spike report)."""

    root: Any
    instances: int
    glb_path: Path


def _site_nodes() -> list[MeshNode]:
    containment = lathe(
        [(0.0, 64.0), (12.0, 62.4), (18.0, 57.5), (22.0, 50.0), (22.0, 0.0)], segments=48
    )
    tower = lathe(
        [(0.0, 0.0), (40.0, 0.0), (40.0, 2.0), (30.0, 60.0), (26.0, 95.0), (29.0, 130.0)],
        segments=48,
    )
    return [
        MeshNode("ground", box(GROUND_SIZE_M, (0.0, 0.0, -0.1)), GRASS),
        MeshNode("containment", containment, CONCRETE),
        MeshNode("cooling_tower", tower, CONCRETE, translation=(-120.0, 120.0, 0.0)),
        MeshNode(
            "turbine_hall",
            box((70.0, 30.0, 25.0), (0.0, 0.0, 12.5)),
            STEEL,
            translation=(70.0, 10.0, 0.0),
        ),
    ]


def build_spike_scene(base: Any, work_dir: Path | None = None) -> SpikeScene:
    """Populate ``base.render`` with the M1 spike scene.

    Args:
        base: The engine's ShowBase.
        work_dir: Where the generated ``.glb`` is written (a temp folder if None).
    """
    from panda3d.core import AmbientLight, DirectionalLight, Filename

    folder = work_dir or Path(tempfile.mkdtemp(prefix="radtherm-plant-"))
    glb = write_glb(_site_nodes(), folder / "spike_site.glb")
    root = base.render.attachNewNode("plant_root")
    model = base.loader.loadModel(Filename.fromOsSpecific(str(glb)), noCache=True)
    model.reparentTo(root)

    rod_glb = write_glb([MeshNode("rod", cylinder(0.3, 6.0, 12), ZIRCALOY)], folder / "rod.glb")
    rod = base.loader.loadModel(Filename.fromOsSpecific(str(rod_glb)), noCache=True)
    rods = root.attachNewNode("rod_instances")
    rods.setPos(-INSTANCE_GRID * INSTANCE_PITCH_M / 2.0, -60.0, 0.0)
    count = INSTANCE_GRID * INSTANCE_GRID - 24
    for i in range(count):
        holder = rods.attachNewNode(f"rod{i}")
        holder.setPos(
            (i % INSTANCE_GRID) * INSTANCE_PITCH_M, (i // INSTANCE_GRID) * INSTANCE_PITCH_M, 0
        )
        rod.instanceTo(holder)

    sun = DirectionalLight("sun")
    sun.setColor(SUN_COLOUR)
    sun.setShadowCaster(True, SUN_SHADOW_PX, SUN_SHADOW_PX)
    lens = sun.getLens()
    lens.setFilmSize(300, 300)
    lens.setNearFar(-200, 400)
    sun_np = root.attachNewNode(sun)
    sun_np.setHpr(*SUN_HPR)
    root.setLight(sun_np)
    amb = AmbientLight("ambient")
    amb.setColor(AMBIENT)
    root.setLight(root.attachNewNode(amb))
    base.setBackgroundColor(0.62, 0.74, 0.86, 1.0)
    base.cam.setPos(*CAMERA_POS)
    base.cam.lookAt(*CAMERA_TARGET)
    return SpikeScene(root=root, instances=count, glb_path=glb)
