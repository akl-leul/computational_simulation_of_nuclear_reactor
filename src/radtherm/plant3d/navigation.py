"""Camera navigation in the 3D plant: orbit, fly and walk, smooth transitions, zoom levels.

Pure Python + NumPy (no Panda3D, no Qt), so every rule is unit-tested. A :class:`Navigator` turns
one frame of user input (:class:`NavInput`) and the frame time into a camera :class:`Pose`; the
view applies the pose to the Panda3D camera.

* **Orbit** circles a target (drag to rotate, right-drag or WASD to pan, wheel to zoom).
* **Fly** moves freely (drag to look, WASD to move, Q/E down/up, Shift faster).
* **Walk** is a capsule on the ground: WASD, mouse look, Space to jump, C to crouch, Shift to
  run. It collides with the zone's walls and equipment (:class:`WalkWorld`), steps up onto
  anything lower than :data:`STEP_HEIGHT_M` (stairs, kerbs) and stays inside the zone bounds.

Zoom levels run site → containment → vessel → fuel assembly → single rod. The rod is the
hand-off to the existing PyVista rod scene (done by the GUI, not here).

Visual only: these are camera rules, not physics of the plant.

Owner: Siyam S. Buzuneh.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from typing import Literal

import numpy as np
from numpy.typing import NDArray

__all__ = [
    "LEVELS",
    "NAV_MODES",
    "Box",
    "Cylinder",
    "FlyNav",
    "NavInput",
    "NavMode",
    "Navigator",
    "OrbitNav",
    "Pose",
    "Ring",
    "Transition",
    "WalkNav",
    "WalkWorld",
    "breadcrumbs",
    "forward",
    "heading_pitch",
    "parent_level",
]

FloatArray = NDArray[np.float64]
Vec3 = tuple[float, float, float]
NavMode = Literal["orbit", "fly", "walk"]
NAV_MODES: tuple[NavMode, ...] = ("orbit", "fly", "walk")

LEVELS = ("site", "containment", "vessel", "assembly", "rod")
"""The five zoom levels, coarse to fine; ``rod`` is the hand-off to the PyVista rod scene."""
_PARENT = {"containment": "site", "vessel": "containment", "assembly": "vessel", "rod": "assembly"}
_PARENT_EXTRA = {"turbine_hall": "site", "control_room": "site"}

# -- tuning (camera feel; visual constants) ------------------------------------------------------
ROTATE_DEG_PER_PX = 0.25
LOOK_DEG_PER_PX = 0.15
PITCH_LIMIT_DEG = 85.0
ORBIT_MIN_M = 0.5
ORBIT_MAX_M = 1500.0
ZOOM_STEP = 1.15
"""Orbit distance factor per wheel notch."""
PAN_PER_PX = 0.0015
"""Orbit pan per pixel, as a fraction of the orbit distance."""
KEY_PAN_PER_S = 0.6
"""Orbit pan speed with WASD, as a fraction of the orbit distance per second."""
FLY_SPEED_M_S = 12.0
FAST_FACTOR = 4.0
WALK_SPEED_M_S = 1.4
RUN_SPEED_M_S = 3.5
EYE_HEIGHT_M = 1.7
CROUCH_EYE_HEIGHT_M = 1.0
CAPSULE_RADIUS_M = 0.3
CAPSULE_HEIGHT_M = 1.8
STEP_HEIGHT_M = 0.45
GRAVITY_M_S2 = 9.81
JUMP_SPEED_M_S = 4.2
MAX_DT_S = 0.1
"""Longer frames are clamped (a stalled frame must not throw the walker through a wall)."""
TRANSITION_S = 1.2
WHEEL_FLY_S = 0.1
"""Fly mode: a wheel notch moves as far as this many seconds of flight."""
_EPS = 1e-9


# --------------------------------------------------------------------------- poses
def forward(heading_deg: float, pitch_deg: float) -> FloatArray:
    """Unit view direction for a Panda3D heading / pitch (heading 0 looks along +Y)."""
    h, p = math.radians(heading_deg), math.radians(pitch_deg)
    return np.array([-math.sin(h) * math.cos(p), math.cos(h) * math.cos(p), math.sin(p)])


def heading_pitch(direction: FloatArray) -> tuple[float, float]:
    """Inverse of :func:`forward` (degrees)."""
    d = np.asarray(direction, dtype=np.float64)
    horiz = math.hypot(float(d[0]), float(d[1]))
    return (
        math.degrees(math.atan2(-float(d[0]), float(d[1]))),
        math.degrees(math.atan2(float(d[2]), horiz)),
    )


@dataclass(frozen=True)
class Pose:
    """Camera position and the point it looks at (m, world frame)."""

    pos: Vec3
    target: Vec3

    @property
    def direction(self) -> FloatArray:
        """Unit view direction."""
        d = np.subtract(self.target, self.pos)
        n = float(np.linalg.norm(d))
        return d / n if n > _EPS else np.array([0.0, 1.0, 0.0])

    @property
    def distance(self) -> float:
        """Distance from the camera to its target."""
        return float(np.linalg.norm(np.subtract(self.target, self.pos)))


def _vec(a: FloatArray) -> Vec3:
    return (float(a[0]), float(a[1]), float(a[2]))


@dataclass(frozen=True)
class NavInput:
    """One frame of navigation input, whatever window it came from.

    Attributes:
        keys: Keys held down: ``w a s d q e c space shift``.
        dx, dy: Mouse movement this frame while a button is held (px; +x right, +y down).
        drag: Which button drags: ``"rotate"`` (left), ``"pan"`` (right/middle) or None.
        wheel: Wheel notches this frame (+ away from the user = zoom in).
        jump: Space was pressed this frame (walk).
    """

    keys: frozenset[str] = frozenset()
    dx: float = 0.0
    dy: float = 0.0
    drag: Literal["rotate", "pan"] | None = None
    wheel: float = 0.0
    jump: bool = False


def _axes(inp: NavInput) -> tuple[float, float, float]:
    """(forward, right, up) intent from WASD / Q-E, each −1, 0 or 1."""
    k = inp.keys
    return (
        float(("w" in k) - ("s" in k)),
        float(("d" in k) - ("a" in k)),
        float(("e" in k) - ("q" in k)),
    )


# --------------------------------------------------------------------------- orbit / fly
@dataclass
class OrbitNav:
    """Orbit about a target: yaw (heading), pitch and distance."""

    target: FloatArray
    heading_deg: float
    pitch_deg: float
    distance_m: float

    @classmethod
    def from_pose(cls, pose: Pose) -> OrbitNav:
        """The orbit that reproduces ``pose``."""
        h, p = heading_pitch(pose.direction)
        dist = min(max(pose.distance, ORBIT_MIN_M), ORBIT_MAX_M)
        return cls(np.asarray(pose.target, dtype=np.float64), h, p, dist)

    def pose(self) -> Pose:
        """Current camera pose."""
        pos = self.target - forward(self.heading_deg, self.pitch_deg) * self.distance_m
        return Pose(_vec(pos), _vec(self.target))

    def update(self, inp: NavInput, dt_s: float) -> Pose:
        """Apply one frame of input."""
        if inp.drag == "rotate":
            self.heading_deg = (self.heading_deg - inp.dx * ROTATE_DEG_PER_PX) % 360.0
            self.pitch_deg = _clamp(
                self.pitch_deg - inp.dy * ROTATE_DEG_PER_PX, -PITCH_LIMIT_DEG, PITCH_LIMIT_DEG
            )
        right, up = _right_up(self.heading_deg, self.pitch_deg)
        if inp.drag == "pan":
            step = PAN_PER_PX * self.distance_m
            self.target = self.target - right * inp.dx * step + up * inp.dy * step
        fwd_in, right_in, up_in = _axes(inp)
        if fwd_in or right_in or up_in:
            flat = forward(self.heading_deg, 0.0)
            step = KEY_PAN_PER_S * self.distance_m * dt_s
            z = np.array([0.0, 0.0, 1.0])
            self.target = self.target + (flat * fwd_in + right * right_in + z * up_in) * step
        if inp.wheel:
            self.distance_m = _clamp(
                self.distance_m / ZOOM_STEP**inp.wheel, ORBIT_MIN_M, ORBIT_MAX_M
            )
        return self.pose()


def _right_up(heading_deg: float, pitch_deg: float) -> tuple[FloatArray, FloatArray]:
    f = forward(heading_deg, pitch_deg)
    right = np.cross(f, [0.0, 0.0, 1.0])
    right = right / max(float(np.linalg.norm(right)), _EPS)
    return right, np.cross(right, f)


def _clamp(x: float, lo: float, hi: float) -> float:
    return min(max(x, lo), hi)


@dataclass
class FlyNav:
    """Free flight: position, heading, pitch."""

    pos: FloatArray
    heading_deg: float
    pitch_deg: float

    @classmethod
    def from_pose(cls, pose: Pose) -> FlyNav:
        """Fly on from ``pose``."""
        h, p = heading_pitch(pose.direction)
        return cls(np.asarray(pose.pos, dtype=np.float64), h, p)

    def pose(self) -> Pose:
        """Current camera pose (looking 10 m ahead)."""
        f = forward(self.heading_deg, self.pitch_deg)
        return Pose(_vec(self.pos), _vec(self.pos + f * 10.0))

    def update(self, inp: NavInput, dt_s: float) -> Pose:
        """Apply one frame of input."""
        if inp.drag is not None:
            self.heading_deg = (self.heading_deg - inp.dx * LOOK_DEG_PER_PX) % 360.0
            self.pitch_deg = _clamp(
                self.pitch_deg - inp.dy * LOOK_DEG_PER_PX, -PITCH_LIMIT_DEG, PITCH_LIMIT_DEG
            )
        fwd_in, right_in, up_in = _axes(inp)
        speed = FLY_SPEED_M_S * (FAST_FACTOR if "shift" in inp.keys else 1.0)
        right, _ = _right_up(self.heading_deg, self.pitch_deg)
        move = forward(self.heading_deg, self.pitch_deg) * fwd_in + right * right_in
        move = move + np.array([0.0, 0.0, up_in])
        self.pos = self.pos + move * speed * min(dt_s, MAX_DT_S)
        if inp.wheel:
            step = inp.wheel * speed * WHEEL_FLY_S
            self.pos = self.pos + forward(self.heading_deg, self.pitch_deg) * step
        return self.pose()


# --------------------------------------------------------------------------- walk
@dataclass(frozen=True)
class Box:
    """Axis-aligned solid box (m, world frame)."""

    lo: Vec3
    hi: Vec3
    name: str = ""


@dataclass(frozen=True)
class Cylinder:
    """Solid vertical cylinder."""

    centre: tuple[float, float]
    radius: float
    z0: float
    z1: float
    name: str = ""


@dataclass(frozen=True)
class Ring:
    """Thick vertical ring wall (e.g. the containment wall), solid between the two radii."""

    centre: tuple[float, float]
    r_in: float
    r_out: float
    z0: float
    z1: float


@dataclass(frozen=True)
class WalkWorld:
    """What a walker collides with in one zone.

    Attributes:
        bounds: (x_min, y_min, x_max, y_max) the walker may not leave.
        boxes, cylinders, rings: Solid obstacles. A box or cylinder whose top is within
            :data:`STEP_HEIGHT_M` of the feet is stepped onto instead.
        start: Feet position for walk mode when the camera is somewhere else.
    """

    bounds: tuple[float, float, float, float]
    boxes: tuple[Box, ...] = ()
    cylinders: tuple[Cylinder, ...] = ()
    rings: tuple[Ring, ...] = ()
    start: Vec3 = (0.0, 0.0, 0.0)

    def floor_at(self, x: float, y: float, feet_z: float) -> float:
        """Highest walkable surface under (x, y) that the feet can reach (ground is z = 0)."""
        r = CAPSULE_RADIUS_M
        best = 0.0
        for b in self.boxes:
            top = b.hi[2]
            inside = b.lo[0] - r < x < b.hi[0] + r and b.lo[1] - r < y < b.hi[1] + r
            if inside and top <= feet_z + STEP_HEIGHT_M:
                best = max(best, top)
        for c in self.cylinders:
            if (
                c.z1 <= feet_z + STEP_HEIGHT_M
                and math.hypot(x - c.centre[0], y - c.centre[1]) < c.radius + r
            ):
                best = max(best, c.z1)
        return best

    def blocked(self, x: float, y: float, feet_z: float) -> bool:
        """Whether a capsule standing at (x, y, feet_z) overlaps an obstacle or leaves bounds."""
        r = CAPSULE_RADIUS_M
        x0, y0, x1, y1 = self.bounds
        if not (x0 + r <= x <= x1 - r and y0 + r <= y <= y1 - r):
            return True
        z0, z1 = feet_z + STEP_HEIGHT_M, feet_z + CAPSULE_HEIGHT_M

        def overlaps(lo: float, hi: float) -> bool:
            return lo < z1 and hi > z0

        for b in self.boxes:
            if overlaps(b.lo[2], b.hi[2]) and _box_hit(b, x, y, r):
                return True
        for c in self.cylinders:
            dist = math.hypot(x - c.centre[0], y - c.centre[1])
            if overlaps(c.z0, c.z1) and dist < c.radius + r:
                return True
        for g in self.rings:
            dist = math.hypot(x - g.centre[0], y - g.centre[1])
            if overlaps(g.z0, g.z1) and g.r_in - r < dist < g.r_out + r:
                return True
        return False


def _box_hit(b: Box, x: float, y: float, r: float) -> bool:
    cx = min(max(x, b.lo[0]), b.hi[0])
    cy = min(max(y, b.lo[1]), b.hi[1])
    return (x - cx) ** 2 + (y - cy) ** 2 < r * r


@dataclass
class WalkNav:
    """A walker: feet position, view heading/pitch, vertical speed, crouch."""

    world: WalkWorld
    feet: FloatArray
    heading_deg: float
    pitch_deg: float = 0.0
    vz_m_s: float = 0.0
    crouched: bool = False

    @classmethod
    def from_pose(cls, pose: Pose, world: WalkWorld) -> WalkNav:
        """Stand under ``pose`` if that spot is free, else at the world's start point."""
        h, _ = heading_pitch(pose.direction)
        x, y = pose.pos[0], pose.pos[1]
        z = world.floor_at(x, y, pose.pos[2] - EYE_HEIGHT_M)
        if world.blocked(x, y, z):
            x, y, z = world.start
            z = world.floor_at(x, y, z)
        return cls(world, np.array([x, y, z]), h, 0.0)

    @property
    def eye_height_m(self) -> float:
        """Eye above the feet (lower when crouched)."""
        return CROUCH_EYE_HEIGHT_M if self.crouched else EYE_HEIGHT_M

    @property
    def on_ground(self) -> bool:
        """Whether the feet rest on a floor."""
        floor = self.world.floor_at(float(self.feet[0]), float(self.feet[1]), float(self.feet[2]))
        return self.feet[2] <= floor + 1e-6 and self.vz_m_s <= 0.0

    def pose(self) -> Pose:
        """Camera at eye height, looking along heading/pitch."""
        eye = self.feet + np.array([0.0, 0.0, self.eye_height_m])
        return Pose(_vec(eye), _vec(eye + forward(self.heading_deg, self.pitch_deg) * 10.0))

    def update(self, inp: NavInput, dt_s: float) -> Pose:
        """Apply one frame: look, move with collision (axis by axis, so walls slide), fall."""
        dt = min(max(dt_s, 0.0), MAX_DT_S)
        if inp.drag is not None:
            self.heading_deg = (self.heading_deg - inp.dx * LOOK_DEG_PER_PX) % 360.0
            self.pitch_deg = _clamp(
                self.pitch_deg - inp.dy * LOOK_DEG_PER_PX, -PITCH_LIMIT_DEG, PITCH_LIMIT_DEG
            )
        self.crouched = "c" in inp.keys
        fwd_in, right_in, _ = _axes(inp)
        speed = RUN_SPEED_M_S if "shift" in inp.keys and not self.crouched else WALK_SPEED_M_S
        flat = forward(self.heading_deg, 0.0)
        right = np.array([flat[1], -flat[0], 0.0])
        move = flat * fwd_in + right * right_in
        n = float(np.linalg.norm(move))
        if n > _EPS:
            move = move / n * speed * dt
            for axis in (0, 1):  # separate axes: sliding along walls
                trial = self.feet.copy()
                trial[axis] += move[axis]
                floor = self.world.floor_at(float(trial[0]), float(trial[1]), float(trial[2]))
                z = max(float(trial[2]), floor) if self.on_ground else float(trial[2])
                if floor - self.feet[2] > STEP_HEIGHT_M + 1e-9:
                    continue
                if not self.world.blocked(float(trial[0]), float(trial[1]), z):
                    trial[2] = z
                    self.feet = trial
        if (inp.jump or "space" in inp.keys) and self.on_ground:
            self.vz_m_s = JUMP_SPEED_M_S
        floor = self.world.floor_at(float(self.feet[0]), float(self.feet[1]), float(self.feet[2]))
        if self.feet[2] > floor or self.vz_m_s > 0.0:
            self.vz_m_s -= GRAVITY_M_S2 * dt
            self.feet[2] = max(self.feet[2] + self.vz_m_s * dt, floor)
            if self.feet[2] <= floor:
                self.vz_m_s = 0.0
        return self.pose()


# --------------------------------------------------------------------------- transitions
def _smoothstep(t: float) -> float:
    t = _clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


@dataclass(frozen=True)
class Transition:
    """A smooth camera move from ``start`` to ``end`` over ``duration_s`` (ease in and out)."""

    start: Pose
    end: Pose
    duration_s: float = TRANSITION_S

    def at(self, elapsed_s: float) -> Pose:
        """Pose after ``elapsed_s`` (``end`` once done)."""
        if self.duration_s <= 0.0:
            return self.end
        f = _smoothstep(elapsed_s / self.duration_s)
        pos = np.add(self.start.pos, f * np.subtract(self.end.pos, self.start.pos))
        tgt = np.add(self.start.target, f * np.subtract(self.end.target, self.start.target))
        return Pose(_vec(pos), _vec(tgt))

    def done(self, elapsed_s: float) -> bool:
        """Whether the move has finished."""
        return elapsed_s >= self.duration_s


# --------------------------------------------------------------------------- levels
def parent_level(zone: str) -> str | None:
    """The zoom level above ``zone`` (None at the site)."""
    return _PARENT.get(zone) or _PARENT_EXTRA.get(zone)


def breadcrumbs(zone: str) -> tuple[str, ...]:
    """Levels from the site down to ``zone`` (``("site", "containment", "vessel")``)."""
    trail = [zone]
    while (up := parent_level(trail[-1])) is not None:
        trail.append(up)
    return tuple(reversed(trail))


# --------------------------------------------------------------------------- navigator
@dataclass
class Navigator:
    """Current navigation mode and controller, plus any running transition.

    Args:
        pose: Starting camera pose.
        world: Walk colliders of the current zone.
    """

    pose: Pose
    world: WalkWorld
    mode: NavMode = "orbit"
    _ctrl: OrbitNav | FlyNav | WalkNav = field(init=False)
    _transition: Transition | None = field(default=None, init=False)
    _elapsed_s: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        self._ctrl = self._make(self.mode, self.pose)

    def _make(self, mode: NavMode, pose: Pose) -> OrbitNav | FlyNav | WalkNav:
        if mode == "orbit":
            return OrbitNav.from_pose(pose)
        if mode == "fly":
            return FlyNav.from_pose(pose)
        return WalkNav.from_pose(pose, self.world)

    @property
    def moving(self) -> bool:
        """Whether a transition is running."""
        return self._transition is not None

    def set_mode(self, mode: NavMode) -> Pose:
        """Switch mode, keeping the view where it is (walk drops to the floor)."""
        self.mode = mode
        self._transition = None
        self._ctrl = self._make(mode, self.pose)
        self.pose = self._ctrl.pose()
        return self.pose

    def go_to(
        self, pose: Pose, world: WalkWorld | None = None, duration_s: float = TRANSITION_S
    ) -> None:
        """Move smoothly to ``pose`` (a zone change or teleport); walk mode lands as orbit."""
        if world is not None:
            self.world = world
        if self.mode == "walk":
            self.mode = "orbit"
        self._transition = Transition(self.pose, pose, duration_s)
        self._elapsed_s = 0.0

    def jump_to(self, pose: Pose) -> None:
        """Set the pose at once (restoring a saved view)."""
        self._transition = None
        self.pose = pose
        self._ctrl = self._make(self.mode, pose)
        self.pose = self._ctrl.pose()

    def update(self, inp: NavInput, dt_s: float) -> Pose:
        """Advance one frame; input is ignored while a transition runs."""
        if self._transition is not None:
            self._elapsed_s += dt_s
            self.pose = self._transition.at(self._elapsed_s)
            if self._transition.done(self._elapsed_s):
                self._transition = None
                self._ctrl = self._make(self.mode, self.pose)
            return self.pose
        self.pose = self._ctrl.update(inp, dt_s)
        return self.pose

    @property
    def controller(self) -> OrbitNav | FlyNav | WalkNav:
        """The active controller (for tests and the status line)."""
        return self._ctrl


def with_target(pose: Pose, target: Vec3) -> Pose:
    """``pose`` looking at ``target`` instead."""
    return replace(pose, target=target)
