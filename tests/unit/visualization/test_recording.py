"""MP4 / GIF recorder and scaled PNG capture."""

from pathlib import Path
from typing import Any

import imageio.v2 as imageio
import numpy as np
import pytest

from radtherm.domain.results import SteadyResult
from radtherm.utils.exceptions import ExportError
from radtherm.visualization.reactor_3d import ChannelScene
from radtherm.visualization.recording import Recorder, capture_frame, save_png
from radtherm.visualization.scene.quality import QualityLevel

N_FRAMES = 6


def _frames(h: int, w: int) -> list[np.ndarray]:
    # Distinct frames: Pillow merges identical consecutive GIF frames.
    return [np.full((h, w, 3), 30 * k, dtype=np.uint8) for k in range(N_FRAMES)]


@pytest.mark.parametrize("suffix", [".mp4", ".gif"])
def test_recording_frame_count_and_size(tmp_path: Path, suffix: str) -> None:
    path = tmp_path / f"clip{suffix}"
    with Recorder(path, fps=30) as rec:
        for frame in _frames(48, 64):
            rec.add_frame(frame)
    assert rec.frame_count == N_FRAMES
    frames = imageio.mimread(path)
    assert len(frames) == N_FRAMES
    assert frames[0].shape[:2] == (48, 64)


def test_mp4_pads_odd_sizes(tmp_path: Path) -> None:
    path = tmp_path / "odd.mp4"
    with Recorder(path) as rec:
        for frame in _frames(47, 63):
            rec.add_frame(frame)
    assert rec.frame_shape == (48, 64, 3)
    assert imageio.mimread(path)[0].shape[:2] == (48, 64)


def test_recorder_errors(tmp_path: Path) -> None:
    with pytest.raises(ExportError):
        Recorder(tmp_path / "clip.avi")
    with pytest.raises(ExportError):
        Recorder(tmp_path / "clip.mp4", fps=0)
    rec = Recorder(tmp_path / "clip.gif")
    rec.add_frame(np.zeros((8, 8, 3), dtype=np.uint8))
    with pytest.raises(ExportError):
        rec.add_frame(np.zeros((9, 8, 3), dtype=np.uint8))
    rec.close()
    rec.close()  # idempotent
    Recorder(tmp_path / "empty.mp4").close()  # nothing written, nothing to close


@pytest.mark.render3d
def test_png_scale_and_capture(render_plotter: Any, steady: SteadyResult, tmp_path: Path) -> None:
    scene = ChannelScene(render_plotter, steady, quality=QualityLevel.LOW)
    frame = capture_frame(render_plotter)
    h, w = frame.shape[:2]
    assert frame.shape[2] == 3
    image = save_png(scene, tmp_path / "x2.png", scale=2)
    assert image.shape[:2] == (2 * h, 2 * w)
    assert (tmp_path / "x2.png").exists()
    with pytest.raises(ExportError):
        save_png(scene, tmp_path / "x3.png", scale=3)
