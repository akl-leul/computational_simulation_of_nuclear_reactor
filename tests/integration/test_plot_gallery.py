"""End-to-end run of scripts/phase08_plot_gallery.py on a coarse mesh."""

import importlib.util
import logging
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "phase08_plot_gallery.py"


def test_plot_gallery_script(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("phase08_plot_gallery", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    level = logging.getLogger("radtherm").level
    assert module.main(["--coarse", "--out", str(tmp_path)]) == 0
    assert logging.getLogger("radtherm").level == level
    names = {p.name for p in tmp_path.glob("*.png")}
    assert len(names) == 21
    for expected in (
        "steady_radial.png",
        "steady_axial_K.png",
        "steady_map.png",
        "transient_power_step_history.png",
        "transient_flow_step_map_t8s.png",
    ):
        assert expected in names
    assert all(p.stat().st_size > 0 for p in tmp_path.glob("*.png"))
