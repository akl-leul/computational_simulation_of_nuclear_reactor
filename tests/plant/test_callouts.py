"""Callout label layout: no overlaps, inside the screen, leader lines end at the anchors."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from radtherm.plant3d.callouts import Anchor, layout_callouts

W, H, LW, LH = 800.0, 600.0, 140.0, 22.0


def _check(callouts: list, anchors: list[Anchor]) -> None:
    by_key = {a.key: a for a in anchors}
    for i, c in enumerate(callouts):
        assert c.left >= 0.0 and c.left + c.width <= W
        assert c.top >= -1e-9 and c.top + c.height <= H + 1e-9
        a = by_key[c.key]
        assert c.leader[1] == (a.x, a.y)
        for other in callouts[i + 1 :]:
            assert not c.overlaps(other)


def test_labels_go_to_the_side_of_their_anchor() -> None:
    anchors = [Anchor("a", "A", 100.0, 300.0), Anchor("b", "B", 700.0, 300.0)]
    out = {c.key: c for c in layout_callouts(anchors, W, H, LW, LH)}
    assert out["a"].left < W / 2 < out["b"].left
    assert out["a"].leader[0][0] == out["a"].left + LW
    assert out["b"].leader[0][0] == out["b"].left
    assert out["a"].top == 300.0 - LH / 2


def test_hidden_and_offscreen_anchors_get_no_label() -> None:
    anchors = [
        Anchor("behind", "x", 100.0, 100.0, visible=False),
        Anchor("off", "x", -5.0, 100.0),
        Anchor("ok", "x", 10.0, 10.0),
    ]
    assert [c.key for c in layout_callouts(anchors, W, H, LW, LH)] == ["ok"]


def test_crowded_anchors_are_stacked_in_height_order() -> None:
    anchors = [Anchor(f"k{i}", "x", 300.0, 300.0 + 0.1 * i) for i in range(10)]
    out = layout_callouts(anchors, W, H, LW, LH)
    _check(out, anchors)
    assert [c.key for c in out] == [f"k{i}" for i in range(10)]


def test_too_many_labels_are_dropped_not_overlapped() -> None:
    anchors = [Anchor(f"k{i}", "x", 50.0, float(i)) for i in range(60)]
    out = layout_callouts(anchors, W, H, LW, LH)
    assert 0 < len(out) < 60
    _check(out, anchors)


@settings(max_examples=60, deadline=None)
@given(
    st.lists(
        st.tuples(st.floats(0.0, W), st.floats(0.0, H), st.booleans()), min_size=0, max_size=30
    )
)
def test_layout_never_overlaps(points: list[tuple[float, float, bool]]) -> None:
    anchors = [Anchor(f"k{i}", "x", x, y, v) for i, (x, y, v) in enumerate(points)]
    _check(layout_callouts(anchors, W, H, LW, LH), anchors)
