"""Plant runtime: fixed-step physics on a worker thread, a command queue and the state bus.

* :class:`StateBus`: the latest :class:`PlantState` plus a ring buffer of trend samples, behind a
  lock. Readers only copy references, so they never hold up the physics thread.
* :class:`PlantRuntime`: applies queued commands, advances the model in fixed steps of Δt
  (20 ms of plant time) at the chosen time scale, and publishes every step. Plant time follows
  wall time × scale. If the thread falls behind, it catches up at most
  ``max_steps_per_tick`` steps at once and then slips (plant time runs slower, never jumps).
* The hot rod runs on its own worker: each finished chunk of plant time is handed over with its
  boundary samples, and the result comes back into the published state with the next physics
  step (so it lags by at least one step, 20 ms). The physics thread never waits for it.

:meth:`PlantRuntime.run_for` advances synchronously (no threads): the CLI and the tests use it.

Owner: Mulisa T. Chali.
"""

from __future__ import annotations

import dataclasses
import logging
import queue
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

from radtherm.plant.commands import Command, Pause, Resume, SetTimeScale, Step
from radtherm.plant.config import PlantConfig
from radtherm.plant.hot_channel import BoundarySample, HotChannelAdapter, RodResult
from radtherm.plant.model import PlantModel
from radtherm.plant.state import HotRodStatus, PlantState
from radtherm.utils.exceptions import PlantError, RadthermError

__all__ = ["PlantRuntime", "StateBus", "TrendSample"]

_log = logging.getLogger(__name__)

MAX_STEPS_PER_TICK = 600
"""Most physics steps one loop iteration may run (12 s of plant time at Δt = 20 ms)."""
IDLE_SLEEP_S = 0.002
_TIME_EPS_S = 1e-9
JOIN_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class TrendSample:
    """One trend point (plant time s and the values the trends plot)."""

    time_s: float
    power_fraction: float
    fission_fraction: float
    decay_heat_fraction: float
    reactivity_pcm: float
    fuel_K: float
    average_coolant_K: float
    core_outlet_K: float
    core_inlet_K: float
    core_flow_kg_s: float

    @classmethod
    def of(cls, s: PlantState) -> TrendSample:
        """Sample a state."""
        return cls(
            s.time_s,
            s.power_fraction,
            s.n,
            s.decay_heat_fraction,
            s.reactivity_pcm,
            s.fuel_K,
            s.average_coolant_K,
            s.core_outlet_K,
            s.core_inlet_K,
            s.core_flow_kg_s,
        )


class StateBus:
    """Latest state + trend ring buffer + event log, thread-safe."""

    def __init__(self, initial: PlantState, trend_interval_s: float, trend_points: int) -> None:
        self._lock = threading.Lock()
        self._latest = initial
        self._version = 0
        self._interval = trend_interval_s
        self._trends: deque[TrendSample] = deque([TrendSample.of(initial)], maxlen=trend_points)
        self._next_trend = initial.time_s + trend_interval_s
        self._events: deque[tuple[float, str]] = deque(maxlen=trend_points)

    def publish(self, state: PlantState) -> None:
        """Make ``state`` the latest; add a trend point when due and log its events."""
        with self._lock:
            self._latest = state
            self._version += 1
            if state.time_s >= self._next_trend - 1e-9:
                self._trends.append(TrendSample.of(state))
                self._next_trend += self._interval
            for text in state.events:
                self._events.append((state.time_s, text))

    def latest(self) -> PlantState:
        """The newest state."""
        with self._lock:
            return self._latest

    @property
    def version(self) -> int:
        """Number of publishes so far."""
        with self._lock:
            return self._version

    def trends(self) -> list[TrendSample]:
        """A copy of the trend buffer, oldest first."""
        with self._lock:
            return list(self._trends)

    def events(self) -> list[tuple[float, str]]:
        """A copy of the event log (plant time, text), oldest first."""
        with self._lock:
            return list(self._events)


class PlantRuntime:
    """Runs the plant model in plant time; see the module docstring."""

    def __init__(
        self,
        cfg: PlantConfig,
        *,
        hot_rod: bool = True,
        clock: Callable[[], float] = time.monotonic,
        power_fraction: float = 1.0,
        turbine_online: bool = True,
        rod_auto: bool = False,
    ) -> None:
        """Start from the steady state ``model.initial_state(power_fraction, …)``.

        Raises:
            PlantError: If that steady state is outside the model.
        """
        self.cfg = cfg
        self.model = PlantModel(cfg)
        self.dt_s = cfg.runtime.time_step_s
        state = self.model.initial_state(
            power_fraction, turbine_online=turbine_online, rod_auto=rod_auto
        )
        self.adapter: HotChannelAdapter | None = None
        if hot_rod:
            self.adapter = HotChannelAdapter(
                cfg, BoundarySample.from_state(state, cfg.core_flow_kg_s)
            )
            state = dataclasses.replace(state, hot_rod=self.adapter.status)
        points = round(cfg.runtime.trend_buffer_s / cfg.runtime.trend_interval_s) + 1
        self.bus = StateBus(state, cfg.runtime.trend_interval_s, points)
        self._state = state
        self._commands: queue.Queue[Command] = queue.Queue()
        self._clock = clock
        self.time_scale = 1.0
        self.paused = False
        self._pending_steps = 0
        self.error: str = ""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rod_samples: list[BoundarySample] = [self._sample(state)]
        self._rod_jobs: queue.Queue[list[BoundarySample] | None] = queue.Queue()
        self._rod_thread: threading.Thread | None = None
        self._rod_status: HotRodStatus | None = None
        self._rod_result: tuple[RodResult, HotRodStatus] | None = (
            (self.adapter.steady, self.adapter.status) if self.adapter is not None else None
        )
        self._rod_lock = threading.Lock()
        self._rod_alarm_sent = False
        self._next_chunk_end_s = cfg.hot_channel.chunk_s

    # -- commands -----------------------------------------------------------------------------
    def submit(self, command: Command) -> None:
        """Queue a command; it is applied before the next physics step."""
        self._commands.put(command)

    def _drain(self) -> None:
        while True:
            try:
                cmd = self._commands.get_nowait()
            except queue.Empty:
                return
            if isinstance(cmd, Pause):
                self.paused = True
            elif isinstance(cmd, Resume):
                self.paused = False
            elif isinstance(cmd, SetTimeScale):
                self.time_scale = cmd.scale
            elif isinstance(cmd, Step):
                self._pending_steps += cmd.steps
            else:
                self._state = self.model.apply(self._state, cmd)
            _log.info("plant command at t = %.2f s: %s", self._state.time_s, cmd.describe())

    # -- stepping -----------------------------------------------------------------------------
    def _sample(self, state: PlantState) -> BoundarySample:
        return BoundarySample.from_state(state, self.cfg.core_flow_kg_s)

    def _step_once(self) -> None:
        # events of the commands applied since the last step are published with this step
        state = self.model.step(self._state, self.dt_s)
        events = (*self._state.events, *state.events)
        with self._rod_lock:
            rod = self._rod_status
        if rod is not None:
            if rod.frozen and not self._rod_alarm_sent:
                self._rod_alarm_sent = True
                events = (*events, rod.message)
            state = dataclasses.replace(state, hot_rod=rod)
        state = dataclasses.replace(state, events=events)
        self.bus.publish(state)
        self._state = dataclasses.replace(state, events=()) if events else state
        if self.adapter is not None:
            self._rod_samples.append(self._sample(state))
            if state.time_s >= self._next_chunk_end_s - _TIME_EPS_S:
                self._next_chunk_end_s += self.cfg.hot_channel.chunk_s
                samples = self._rod_samples
                self._rod_samples = [samples[-1]]
                if self._rod_thread is None:
                    self._advance_rod(samples)  # synchronous mode (run_for)
                else:
                    self._rod_jobs.put(samples)

    def _advance_rod(self, samples: list[BoundarySample]) -> None:
        """Runs on the hot-rod worker (or inline in run_for); only touches the rod status."""
        assert self.adapter is not None
        status = self.adapter.advance(samples)
        result: RodResult = self.adapter.last_result or self.adapter.steady
        with self._rod_lock:
            self._rod_status = status
            self._rod_result = (result, status)

    def hot_rod_result(self) -> tuple[RodResult, HotRodStatus] | None:
        """The hot rod's latest field result and the status computed from it (None: no rod).

        The pair is taken together, so the status's peak temperatures are those of the
        result's last time step (the steady result before the first chunk completes).
        """
        with self._rod_lock:
            return self._rod_result

    def run_for(self, plant_seconds: float) -> PlantState:
        """Advance synchronously by ``plant_seconds`` (commands applied first; no threads).

        Raises:
            PlantError: If the model leaves its range.
            RuntimeError: If the worker thread is running.
        """
        if self._thread is not None:
            raise RuntimeError("run_for() cannot be used while the runtime thread runs")
        self._drain()
        for _ in range(round(plant_seconds / self.dt_s)):
            self._step_once()
            self._drain()
        return self._state

    @property
    def state(self) -> PlantState:
        """The current state (the physics thread's own copy)."""
        return self._state

    # -- threads ------------------------------------------------------------------------------
    def start(self) -> None:
        """Start the physics thread (and the hot-rod worker)."""
        if self._thread is not None:
            return
        self._stop.clear()
        if self.adapter is not None:
            self._rod_thread = threading.Thread(target=self._rod_loop, name="hot-rod", daemon=True)
            self._rod_thread.start()
        self._thread = threading.Thread(target=self._loop, name="plant-runtime", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop both threads and wait for them."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(JOIN_TIMEOUT_S)
            self._thread = None
        if self._rod_thread is not None:
            self._rod_jobs.put(None)
            self._rod_thread.join(JOIN_TIMEOUT_S)
            self._rod_thread = None

    @property
    def running(self) -> bool:
        """Whether the physics thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def _loop(self) -> None:
        last = self._clock()
        owed = 0.0
        try:
            while not self._stop.is_set():
                self._drain()
                now = self._clock()
                if not self.paused:
                    owed += (now - last) * self.time_scale
                last = now
                steps = int(owed / self.dt_s) + self._pending_steps
                self._pending_steps = 0
                if steps > MAX_STEPS_PER_TICK:
                    owed = 0.0  # fell behind: slip instead of jumping
                    steps = MAX_STEPS_PER_TICK
                else:
                    owed -= int(owed / self.dt_s) * self.dt_s
                for _ in range(steps):
                    self._step_once()
                if steps == 0:
                    time.sleep(IDLE_SLEEP_S)
        except RadthermError as exc:
            self.error = str(exc)
            _log.error("plant runtime stopped: %s", exc)
            self.bus.publish(
                dataclasses.replace(self._state, events=(f"PLANT MODEL STOPPED: {exc}",))
            )

    def _rod_loop(self) -> None:
        while True:
            samples = self._rod_jobs.get()
            if samples is None:
                return
            try:
                self._advance_rod(samples)
            except PlantError as exc:  # pragma: no cover - the adapter freezes instead
                _log.error("hot rod worker: %s", exc)
