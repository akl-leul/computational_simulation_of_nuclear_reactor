"""Picking, hover/selection highlight, x-ray, per-part cutaway and callout anchors (M8).

Works on a built :class:`~radtherm.plant3d.world.PlantWorld` and the ShowBase that renders it.
Picking casts a ray from the camera through the screen point against the visible geometry and
returns the nearest pickable key (:func:`~radtherm.plant3d.info.key_of_node`). Highlights are
colour-scale tints (the PBR pipeline has no outline pass); x-ray makes the outer shells
(containment, turbine hall, vessel, steam generators, pressurizer) see-through; the per-part
cutaway switches a part to its pre-built, capped cutaway mesh.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from radtherm.plant3d.callouts import Anchor, Callout
from radtherm.plant3d.info import key_of_node
from radtherm.plant3d.navigation import Pose

if TYPE_CHECKING:
    from radtherm.plant3d.world import PlantWorld

HOVER_TINT = (1.25, 1.25, 1.1, 1.0)
"""Colour scale of the part under the mouse."""

SELECT_TINT = (1.5, 1.35, 0.75, 1.0)
"""Colour scale of the selected part(s)."""

XRAY_ALPHA = 0.22
"""Opacity of the outer shells in x-ray mode."""

XRAY_KEYS = ("containment", "turbine_hall", "vessel", "pressurizer")
"""Shells made see-through by x-ray (plus every steam generator)."""

FOCUS_DISTANCE = 2.6
"""Focus distance in bounding radii."""

FOCUS_MIN_M = 3.0
"""Closest focus distance (m)."""

LABEL_TEXT_PX = 12.0
"""Callout text height (px)."""

LABEL_PAD_PX = 4.0
"""Callout text inset from the label box (px)."""

LABEL_BOX_RGBA = (0.06, 0.08, 0.1, 0.78)
LABEL_TEXT_RGBA = (0.95, 0.95, 0.92, 1.0)
LEADER_RGBA = (0.95, 0.85, 0.45, 1.0)
LABEL_BIN_BOX, LABEL_BIN_TEXT, LABEL_BIN_LEADER = 0, 1, 2
CAPTION_FRACTION = 0.035
"""Caption letter height as a fraction of the view height."""
CAPTION_MIN_PX = 10.0
CAPTION_LINES = 2
"""The caption bar has room for this many lines."""
CAPTION_LINE_GAP = 1.25
CAPTION_WRAP = 0.92
"""Caption lines wrap at this fraction of the view width."""
"""Draw order of the callout parts (the text must come after its translucent box)."""


class Interaction:
    """Interaction state of one plant world.

    Args:
        world: The built world.
        base: The ShowBase that renders it (camera, lens and window).
    """

    def __init__(self, world: PlantWorld, base: Any) -> None:
        from panda3d.core import (
            CollisionHandlerQueue,
            CollisionNode,
            CollisionRay,
            CollisionTraverser,
            GeomNode,
        )

        self.world = world
        self.base = base
        self._ray = CollisionRay()
        node = CollisionNode("plant_pick_ray")
        node.addSolid(self._ray)
        node.setFromCollideMask(GeomNode.getDefaultCollideMask())
        node.setIntoCollideMask(0)
        self._ray_np = base.cam.attachNewNode(node)
        self._queue = CollisionHandlerQueue()
        self._trav = CollisionTraverser("plant_pick")
        self._trav.addCollider(self._ray_np, self._queue)
        self.hovered: str | None = None
        self.selected: tuple[str, ...] = ()
        self.xray = False
        self.cut: set[str] = set()
        self.overlay: Any = None
        self.caption_node: Any = None
        self.caption = ""
        self.shown_callouts: list[Callout] = []

    # -- nodes ------------------------------------------------------------------------------
    def nodes_of(self, key: str) -> list[Any]:
        """Scene nodes of a pickable key (empty if the world has none)."""
        w = self.world
        if key.startswith("bank:"):
            bank = w.bank_names.index(key.split(":", 1)[1])
            return [h for h, b in w.clusters.values() if b == bank]
        if key.startswith("assembly"):
            i = int(key.removeprefix("assembly"))
            return [w.assemblies[i]] if i < len(w.assemblies) else []
        node = w.nodes.get(key)
        return [node] if node is not None else []

    def _key_of(self, np_: Any) -> str | None:
        while not np_.isEmpty() and np_ != self.world.root:
            key = key_of_node(np_.getName())
            if key is not None:
                return key
            np_ = np_.getParent()
        return None

    # -- picking ----------------------------------------------------------------------------
    def pick(self, nx: float, ny: float) -> str | None:
        """Nearest visible pickable under a screen point.

        Args:
            nx: Horizontal position, −1 (left) … 1 (right).
            ny: Vertical position, −1 (bottom) … 1 (top).
        """
        from panda3d.core import Point2

        self._ray.setFromLens(self.base.camNode, Point2(nx, ny))
        self._trav.traverse(self.world.root)
        self._queue.sortEntries()
        for i in range(self._queue.getNumEntries()):
            into = self._queue.getEntry(i).getIntoNodePath()
            if into.isHidden():
                continue
            key = self._key_of(into)
            if key is None or (self.xray and key in self._xray_keys()):
                continue  # see-through shells do not block the parts inside
            return key
        return None

    # -- highlight ----------------------------------------------------------------------------
    def _tint(self, key: str, tint: tuple[float, float, float, float] | None) -> None:
        for n in self.nodes_of(key):
            if tint is None:
                n.clearColorScale()
                if self.xray and key in self._xray_keys():
                    n.setAlphaScale(XRAY_ALPHA)
            else:
                n.setColorScale(*tint[:3], XRAY_ALPHA if self._is_xrayed(key) else tint[3])

    def _is_xrayed(self, key: str) -> bool:
        return self.xray and key in self._xray_keys()

    def _restyle(self, key: str) -> None:
        if key in self.selected:
            self._tint(key, SELECT_TINT)
        elif key == self.hovered:
            self._tint(key, HOVER_TINT)
        else:
            self._tint(key, None)

    def hover(self, key: str | None) -> None:
        """Tint the part under the mouse (``None`` clears)."""
        old, self.hovered = self.hovered, key
        for k in {old, key} - {None}:
            assert k is not None
            self._restyle(k)

    def select(self, keys: tuple[str, ...] | list[str]) -> None:
        """Select parts (a card's part, or a whole system for system highlight)."""
        old, self.selected = set(self.selected), tuple(keys)
        for k in old | set(self.selected):
            self._restyle(k)

    # -- x-ray and cutaway ---------------------------------------------------------------------
    def _xray_keys(self) -> tuple[str, ...]:
        return XRAY_KEYS + tuple(f"sg{k + 1}" for k in range(self.world.loops))

    def set_xray(self, on: bool) -> None:
        """Make the outer shells see-through (or solid again)."""
        from panda3d.core import TransparencyAttrib

        self.xray = on
        for key in self._xray_keys():
            for n in self.nodes_of(key):
                if on:
                    n.setTransparency(TransparencyAttrib.MAlpha)
                    n.setDepthWrite(False)
                    n.setBin("transparent", 10)
                else:
                    n.clearTransparency()
                    n.clearDepthWrite()
                    n.clearBin()
            self._restyle(key)

    def has_cutaway(self, key: str) -> bool:
        """The part has a pre-built cutaway mesh."""
        return any(not n.find("**/cutaway.*").isEmpty() for n in self.nodes_of(key))

    def set_cutaway(self, key: str, on: bool) -> bool:
        """Show a part cut open (or whole); returns ``False`` if it has no cutaway mesh."""
        if not self.has_cutaway(key):
            return False
        for n in self.nodes_of(key):
            self.world._show_cutaway(n, on)
        self.cut.add(key) if on else self.cut.discard(key)
        return True

    # -- geometry -------------------------------------------------------------------------------
    def bounds(self, key: str) -> tuple[tuple[float, float, float], float] | None:
        """World-space centre and radius of a part (``None`` if it has no geometry)."""
        lo = [math.inf] * 3
        hi = [-math.inf] * 3
        render = self.world.root
        for n in self.nodes_of(key):
            pts = n.getTightBounds(render)
            if pts is None:
                continue
            a, b = pts
            lo = [min(lo[i], a[i]) for i in range(3)]
            hi = [max(hi[i], b[i]) for i in range(3)]
        if lo[0] == math.inf:
            return None
        centre = ((lo[0] + hi[0]) / 2.0, (lo[1] + hi[1]) / 2.0, (lo[2] + hi[2]) / 2.0)
        return centre, 0.5 * math.dist(lo, hi)

    def focus_pose(self, key: str, current: Pose) -> Pose | None:
        """A camera pose that frames a part, keeping the current viewing direction."""
        b = self.bounds(key)
        if b is None:
            return None
        centre, radius = b
        d = current.direction
        dist = max(FOCUS_DISTANCE * radius, FOCUS_MIN_M)
        pos = tuple(centre[i] - d[i] * dist for i in range(3))
        return Pose((pos[0], pos[1], pos[2]), centre)

    def anchors(self, keys: list[str], titles: dict[str, str]) -> list[Anchor]:
        """Screen anchors (px, top-left origin) of parts, for :func:`layout_callouts`."""
        from panda3d.core import Point2, Point3

        win = self.base.win
        w, h = win.getXSize(), win.getYSize()
        lens = self.base.camLens
        cam = self.base.cam
        out = []
        for key in keys:
            b = self.bounds(key)
            if b is None:
                continue
            p_cam = cam.getRelativePoint(self.world.root, Point3(*b[0]))
            p2 = Point2()
            visible = bool(lens.project(p_cam, p2))
            x = (float(p2[0]) + 1.0) * 0.5 * w
            y = (1.0 - float(p2[1])) * 0.5 * h
            out.append(Anchor(key, titles.get(key, key), x, y, visible))
        return out

    def draw_callouts(self, callouts: list[Callout]) -> None:
        """Draw labels and leader lines on the 2D layer (pixel units; empty list clears)."""
        from panda3d.core import CardMaker, LineSegs, TextNode, TransparencyAttrib

        if self.overlay is not None:
            self.overlay.removeNode()
            self.overlay = None
        self.shown_callouts = list(callouts)
        if not callouts:
            return
        # own pixel frame: base.pixel2d keeps a stale scale in off-screen buffers
        win = self.base.win
        self.overlay = self.base.render2d.attachNewNode("plant_callouts")
        self.overlay.setPos(-1.0, 0.0, 1.0)
        self.overlay.setScale(2.0 / win.getXSize(), 1.0, 2.0 / win.getYSize())
        self.overlay.setTransparency(TransparencyAttrib.MAlpha)
        lines = LineSegs("leaders")
        lines.setThickness(1.5)
        lines.setColor(*LEADER_RGBA)
        for c in callouts:
            (x0, y0), (x1, y1) = c.leader
            lines.moveTo(x0, 0.0, -y0)
            lines.drawTo(x1, 0.0, -y1)
            box = CardMaker(f"label_{c.key}")
            box.setFrame(c.left, c.left + c.width, -(c.top + c.height), -c.top)
            card = self.overlay.attachNewNode(box.generate())
            card.setColor(*LABEL_BOX_RGBA)
            card.setBin("fixed", LABEL_BIN_BOX)
            text = TextNode(f"text_{c.key}")
            text.setText(c.text)
            text.setTextColor(*LABEL_TEXT_RGBA)
            t = self.overlay.attachNewNode(text)
            t.setScale(LABEL_TEXT_PX)
            t.setBin("fixed", LABEL_BIN_TEXT)
            t.setPos(c.left + LABEL_PAD_PX, 0.0, -(c.top + c.height / 2.0 + LABEL_TEXT_PX / 3.0))
        self.overlay.attachNewNode(lines.create()).setBin("fixed", LABEL_BIN_LEADER)

    def draw_caption(self, text: str) -> None:
        """A caption bar along the bottom of the view ("" clears it)."""
        from panda3d.core import CardMaker, TextNode, TransparencyAttrib

        if self.caption_node is not None:
            self.caption_node.removeNode()
            self.caption_node = None
        self.caption = text
        if not text:
            return
        win = self.base.win
        w, h = win.getXSize(), win.getYSize()
        node = self.base.render2d.attachNewNode("plant_caption")
        node.setPos(-1.0, 0.0, 1.0)
        node.setScale(2.0 / w, 1.0, 2.0 / h)
        node.setTransparency(TransparencyAttrib.MAlpha)
        size = max(CAPTION_MIN_PX, CAPTION_FRACTION * h)
        bar_h = CAPTION_LINES * size * CAPTION_LINE_GAP + 2.0 * LABEL_PAD_PX
        bar = CardMaker("caption_bar")
        bar.setFrame(0.0, w, -h, -h + bar_h)
        card = node.attachNewNode(bar.generate())
        card.setColor(*LABEL_BOX_RGBA)
        card.setBin("fixed", LABEL_BIN_BOX)
        tn = TextNode("caption_text")
        tn.setText(text)
        tn.setAlign(TextNode.ACenter)
        tn.setWordwrap(w * CAPTION_WRAP / size)
        tn.setTextColor(*LABEL_TEXT_RGBA)
        t = node.attachNewNode(tn)
        t.setScale(size)
        t.setPos(w / 2.0, 0.0, -h + bar_h - LABEL_PAD_PX - size)
        t.setBin("fixed", LABEL_BIN_TEXT)
        self.caption_node = node

    def destroy(self) -> None:
        """Remove the pick ray, labels, caption and every tint, x-ray and cutaway."""
        self.draw_callouts([])
        self.draw_caption("")
        for key in list(self.cut):
            self.set_cutaway(key, False)
        self.select(())
        self.hover(None)
        if self.xray:
            self.set_xray(False)
        self._ray_np.removeNode()
