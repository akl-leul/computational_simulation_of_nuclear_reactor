"""The Phase 10 render gallery script (``--quick``: LOW only, small window)."""

import importlib.util
from pathlib import Path
from typing import Any

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "phase10_render_gallery.py"

pytestmark = pytest.mark.render3d


def test_render_gallery(render_plotter: Any, tmp_path: Path) -> None:
    del render_plotter  # only gates the test on a working off-screen GL context
    spec = importlib.util.spec_from_file_location("phase10_render_gallery", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main(["--out", str(tmp_path), "--quick"]) == 0
    expected = {f"{view}_low.png" for view in module.VIEWS}
    assert len(expected) == 10
    assert {p.name for p in tmp_path.iterdir()} == expected
    for name in expected:
        with Image.open(tmp_path / name) as img:
            assert img.size == module.QUICK_WINDOW_SIZE
