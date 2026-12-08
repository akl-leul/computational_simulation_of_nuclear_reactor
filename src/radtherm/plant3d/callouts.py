"""Callout labels with leader lines (M8; pure: no Panda3D, no Qt).

The view projects each labelled part's anchor to the screen; :func:`layout_callouts` then places
the labels in two columns (left and right of the screen centre), sorted by anchor height and
pushed apart so they never overlap, and returns the leader line from each label to its anchor.
Anchors behind the camera or off screen get no label.

Screen coordinates are pixels, origin top-left, y down.
"""

from __future__ import annotations

from dataclasses import dataclass

LABEL_GAP_PX = 6.0
"""Vertical gap between stacked labels."""

COLUMN_MARGIN_PX = 12.0
"""Distance of a label column from the screen edge."""


@dataclass(frozen=True)
class Anchor:
    """A projected anchor: key, text, screen point and whether it is in front of the camera."""

    key: str
    text: str
    x: float
    y: float
    visible: bool = True


@dataclass(frozen=True)
class Callout:
    """A placed label (top-left corner, size) and its leader line end points."""

    key: str
    text: str
    left: float
    top: float
    width: float
    height: float
    leader: tuple[tuple[float, float], tuple[float, float]]

    def overlaps(self, other: Callout) -> bool:
        """Label rectangles intersect."""
        return not (
            self.left + self.width <= other.left
            or other.left + other.width <= self.left
            or self.top + self.height <= other.top
            or other.top + other.height <= self.top
        )


def _stack(ys: list[float], height: float, lo: float, hi: float) -> list[float]:
    """Tops as close to ``ys`` as possible, in order, ``height + gap`` apart, within [lo, hi]."""
    step = height + LABEL_GAP_PX
    tops: list[float] = []
    for y in ys:
        t = max(y - height / 2.0, lo, tops[-1] + step if tops else lo)
        tops.append(t)
    overflow = (tops[-1] + height - hi) if tops else 0.0
    if overflow > 0.0:  # push the stack back up, keeping the spacing
        for i in range(len(tops) - 1, -1, -1):
            limit = hi - height - (len(tops) - 1 - i) * step
            tops[i] = min(tops[i], limit)
    return tops


def layout_callouts(
    anchors: list[Anchor],
    screen_w: float,
    screen_h: float,
    label_w: float,
    label_h: float,
) -> list[Callout]:
    """Place one label per visible anchor without overlaps.

    Labels whose anchor is left of the centre go in the left column, the others in the right
    column. If a column cannot hold all its labels the lowest ones are dropped.

    Args:
        anchors: Projected anchors.
        screen_w: Screen width (px).
        screen_h: Screen height (px).
        label_w: Label width (px).
        label_h: Label height (px).
    """
    shown = [a for a in anchors if a.visible and 0.0 <= a.x <= screen_w and 0.0 <= a.y <= screen_h]
    capacity = max(int((screen_h + LABEL_GAP_PX) // (label_h + LABEL_GAP_PX)), 0)
    out: list[Callout] = []
    for side in ("left", "right"):
        col = sorted(
            (a for a in shown if (a.x < screen_w / 2.0) == (side == "left")),
            key=lambda a: a.y,
        )[:capacity]
        if not col:
            continue
        tops = _stack([a.y for a in col], label_h, 0.0, screen_h)
        left = COLUMN_MARGIN_PX if side == "left" else screen_w - COLUMN_MARGIN_PX - label_w
        edge = left + label_w if side == "left" else left
        for a, top in zip(col, tops, strict=True):
            out.append(
                Callout(
                    a.key,
                    a.text,
                    left,
                    top,
                    label_w,
                    label_h,
                    ((edge, top + label_h / 2), (a.x, a.y)),
                )
            )
    return out
