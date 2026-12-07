"""MP4 / GIF / PNG capture of views (master prompt §4B.5).

Recording is driven frame by frame by the caller (deterministic, not wall-clock): each call to
:meth:`Recorder.add_frame` writes exactly one frame. MP4 uses H.264 via imageio-ffmpeg; GIF uses
imageio's pillow writer; Pillow merges identical consecutive GIF frames into one longer frame, so a
GIF of a paused view has fewer frames but the same duration. Errors are raised as
:class:`~radtherm.utils.exceptions.ExportError`.

Owner: Siyam S. Buzuneh · Leul A. Kassahun (recording API for the Flow tab).
"""

from __future__ import annotations

from pathlib import Path
from types import TracebackType
from typing import Any

import imageio.v2 as imageio
import numpy as np
from numpy.typing import NDArray

from radtherm.utils.exceptions import ExportError

__all__ = [
    "DEFAULT_FPS",
    "PNG_SCALES",
    "Recorder",
    "capture_frame",
    "save_png",
]

DEFAULT_FPS = 30
PNG_SCALES = (1, 2, 4)
MP4_CODEC = "libx264"
MP4_QUALITY = 8
"""imageio-ffmpeg quality (0–10); 8 keeps small text sharp."""
_FORMATS = (".mp4", ".gif")


def capture_frame(plotter: Any) -> NDArray[np.uint8]:
    """Render the plotter's window and return the frame as an (h, w, 3) uint8 array."""
    plotter.ren_win.Render()
    image = plotter.screenshot(None, return_img=True)
    return np.asarray(image, dtype=np.uint8)[..., :3]


def save_png(scene: Any, path: Path | str, *, scale: int = 1) -> NDArray[np.uint8]:
    """Save a PNG of a scene at ``scale`` × the window size (1, 2 or 4).

    Raises:
        ExportError: If ``scale`` is not 1, 2 or 4 or the file cannot be written.
    """
    if scale not in PNG_SCALES:
        raise ExportError(f"PNG scale must be one of {PNG_SCALES}, got {scale}")
    try:
        image: NDArray[np.uint8] = scene.screenshot(path, scale=scale)
    except OSError as exc:
        raise ExportError(f"could not write {path}: {exc}") from exc
    return image


def _even(frame: NDArray[np.uint8]) -> NDArray[np.uint8]:
    """Pad to even width and height (H.264 with yuv420p needs both even)."""
    h, w = frame.shape[:2]
    pad = ((0, h % 2), (0, w % 2), (0, 0))
    return np.pad(frame, pad, mode="edge") if (h % 2 or w % 2) else frame


class Recorder:
    """Writes frames to an MP4 or GIF file; the format follows the file suffix.

    Use as a context manager::

        with Recorder("ride.mp4") as rec:
            for _ in range(n):
                animation.step()
                rec.add_frame(capture_frame(plotter))

    Args:
        path: Output path ending in ``.mp4`` or ``.gif``.
        fps: Frames per second (> 0).

    Raises:
        ExportError: On an unsupported suffix, a bad fps, a frame of the wrong size, or a writer
            failure.
    """

    def __init__(self, path: Path | str, *, fps: int = DEFAULT_FPS) -> None:
        self.path = Path(path)
        suffix = self.path.suffix.lower()
        if suffix not in _FORMATS:
            raise ExportError(f"recording format must be one of {_FORMATS}, got {suffix!r}")
        if fps <= 0:
            raise ExportError(f"fps must be positive, got {fps}")
        self.fps = fps
        self.format = suffix[1:]
        self.frame_count = 0
        self.frame_shape: tuple[int, ...] | None = None
        self._writer: Any = None

    def _open(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if self.format == "mp4":
                self._writer = imageio.get_writer(
                    self.path,
                    fps=self.fps,
                    codec=MP4_CODEC,
                    quality=MP4_QUALITY,
                    macro_block_size=1,
                    pixelformat="yuv420p",
                )
            else:
                self._writer = imageio.get_writer(
                    self.path, mode="I", duration=1000 / self.fps, loop=0
                )
        except (OSError, RuntimeError, ValueError) as exc:
            raise ExportError(f"could not open {self.path}: {exc}") from exc

    def add_frame(self, frame: NDArray[np.uint8]) -> None:
        """Append one frame (all frames must have the same size)."""
        image = np.asarray(frame, dtype=np.uint8)[..., :3]
        if self.format == "mp4":
            image = _even(image)
        if self.frame_shape is None:
            self.frame_shape = image.shape
            self._open()
        elif image.shape != self.frame_shape:
            raise ExportError(f"frame size {image.shape} differs from {self.frame_shape}")
        try:
            self._writer.append_data(image)
        except (OSError, RuntimeError, ValueError) as exc:
            raise ExportError(f"could not write frame {self.frame_count}: {exc}") from exc
        self.frame_count += 1

    def close(self) -> None:
        """Finish the file (no-op if no frame was written or already closed)."""
        if self._writer is not None:
            try:
                self._writer.close()
            except (OSError, RuntimeError) as exc:
                raise ExportError(f"could not finish {self.path}: {exc}") from exc
            self._writer = None

    def __enter__(self) -> Recorder:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
