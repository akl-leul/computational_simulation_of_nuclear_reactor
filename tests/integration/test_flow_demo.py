"""The Phase 11 flow demo script (``--quick``: small windows, a few frames)."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "phase11_flow_demo.py"

pytestmark = pytest.mark.render3d

EXPECTED = {
    "ride_the_flow.mp4",
    "flow_step.gif",
    "tour_0_inlet.png",
    "tour_1_hottest_fuel_region.png",
    "tour_2_gap_close-up.png",
    "tour_3_outlet.png",
    "schematic.png",
    "fps.md",
}


def test_flow_demo(render_plotter: Any, tmp_path: Path) -> None:
    del render_plotter  # only gates the test on a working off-screen GL context
    spec = importlib.util.spec_from_file_location("phase11_flow_demo", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["--out", str(tmp_path), "--quick"]) == 0
    assert {p.name for p in tmp_path.iterdir()} == EXPECTED
    fps = (tmp_path / "fps.md").read_text(encoding="utf-8")
    assert "| low | low | off |" in fps and "| low | low | on |" in fps
