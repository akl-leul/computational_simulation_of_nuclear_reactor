"""Background simulation runs: a worker on a ``QThread`` with progress, pause and cancel.

The solver runs on the worker thread; results (immutable) reach the GUI thread through queued
signals. Pause blocks the solver *between* steps by waiting on an event inside the solver's own
progress callback, and Cancel uses the solver's cancel hook (a transient returns its partial
result). No core code changes are needed for either. VTK and matplotlib are only ever touched on
the GUI thread.

Owner: Leul A. Kassahun · Mulisa T. Chali (pause / cancel tests).
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from enum import Enum

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot

from radtherm.services.errors import describe
from radtherm.services.simulation_service import Mode, SimulationService
from radtherm.services.types import RadthermCase, RadthermError, TransientProgress, TransientResult
from radtherm.utils.logging_setup import new_run_id

__all__ = ["RunController", "RunState", "SimulationWorker"]

_LOG = logging.getLogger(__name__)


class RunState(Enum):
    """State of the run controls."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    DONE = "done"


class SimulationWorker(QObject):
    """Runs one simulation; lives on a worker thread.

    Signals:
        progress(step, n_steps, time_s, end_time_s): After every transient step.
        finished(result): The run completed.
        cancelled(result): The run was cancelled; ``result`` is the partial transient result.
        failed(report): The run raised; an ``ErrorReport`` (the traceback is also logged).
    """

    progress = Signal(int, int, float, float)
    finished = Signal(object)
    cancelled = Signal(object)
    failed = Signal(object)

    def __init__(
        self, service: SimulationService, case: RadthermCase, mode: Mode, run_id: str
    ) -> None:
        super().__init__()
        self.service = service
        self.case = case
        self.mode: Mode = mode
        self.run_id = run_id
        self._running = threading.Event()
        self._running.set()
        self._cancel = threading.Event()

    # thread-safe controls (called from the GUI thread)
    def pause(self) -> None:
        """Block the solver after its current step."""
        self._running.clear()

    def resume(self) -> None:
        """Let a paused solver continue."""
        self._running.set()

    def cancel(self) -> None:
        """Stop after the current step (also releases a pause)."""
        self._cancel.set()
        self._running.set()

    def _on_progress(self, p: TransientProgress) -> None:
        self.progress.emit(p.step, p.n_steps, p.time_s, p.end_time_s)
        self._running.wait()

    @Slot()
    def run(self) -> None:
        """Run the simulation and emit exactly one of finished / cancelled / failed."""
        # A QThread is not a Python thread, so a tracer installed for new threads (coverage,
        # debuggers) never reaches it; adopt it here. No-op when none is installed.
        tracer = threading.gettrace()
        if tracer is not None:
            sys.settrace(tracer)  # applies to frames started from here on
        self._execute()

    def _execute(self) -> None:
        try:
            result = self.service.run(
                self.case,
                self.mode,
                run_id=self.run_id,
                progress=self._on_progress,
                cancel=self._cancel.is_set,
            )
        except RadthermError as exc:
            _LOG.exception("run %s failed", self.run_id)
            self.failed.emit(describe(exc))
            return
        except Exception as exc:  # the GUI must survive anything; the log keeps the traceback
            _LOG.exception("run %s failed unexpectedly", self.run_id)
            self.failed.emit(describe(exc))
            return
        if isinstance(result, TransientResult) and not result.completed:
            self.cancelled.emit(result)
        else:
            self.finished.emit(result)


class RunController(QObject):
    """Owns the worker thread of the current run and the run state.

    Signals:
        stateChanged(RunState), progress(step, n, t, end), finished(result), cancelled(result),
        failed(report): Re-emitted on the GUI thread (an ``ErrorReport``).
    """

    stateChanged = Signal(object)
    progress = Signal(int, int, float, float)
    finished = Signal(object)
    cancelled = Signal(object)
    failed = Signal(object)

    def __init__(self, service: SimulationService | None = None) -> None:
        super().__init__()
        self.service = service or SimulationService()
        self.state = RunState.IDLE
        self.mode: Mode = "steady"
        self.run_id = ""
        self.started_at = 0.0
        self.elapsed_s = 0.0
        self._thread: QThread | None = None
        self._worker: SimulationWorker | None = None

    @property
    def running(self) -> bool:
        """True while a run is active (running or paused)."""
        return self.state in (RunState.RUNNING, RunState.PAUSED)

    def _set_state(self, state: RunState) -> None:
        self.state = state
        self.stateChanged.emit(state)

    def start(self, case: RadthermCase, mode: Mode) -> str:
        """Start a run on a new worker thread; returns its run ID.

        Raises:
            RuntimeError: If a run is already active.
        """
        if self.running:
            raise RuntimeError("a run is already active")
        self.mode = mode
        self.run_id = new_run_id()
        self.started_at = time.perf_counter()
        thread = QThread()
        worker = SimulationWorker(self.service, case, mode, self.run_id)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self.progress)
        worker.finished.connect(self._on_finished)
        worker.cancelled.connect(self._on_cancelled)
        worker.failed.connect(self._on_failed)
        for signal in (worker.finished, worker.cancelled, worker.failed):
            # Direct: quit from the worker thread, so wait() on the GUI thread cannot deadlock
            # on a queued quit (QThread.quit is thread-safe).
            signal.connect(thread.quit, Qt.ConnectionType.DirectConnection)
        thread.finished.connect(self._on_thread_finished)
        self._thread, self._worker = thread, worker
        self._set_state(RunState.RUNNING)
        _LOG.info("run %s started (%s, case %r)", self.run_id, mode, case.metadata.name)
        thread.start()
        return self.run_id

    def pause(self) -> None:
        """Pause a running transient."""
        if self.state is RunState.RUNNING and self._worker is not None:
            self._worker.pause()
            self._set_state(RunState.PAUSED)

    def resume(self) -> None:
        """Resume a paused transient."""
        if self.state is RunState.PAUSED and self._worker is not None:
            self._worker.resume()
            self._set_state(RunState.RUNNING)

    def cancel(self) -> None:
        """Cancel the active run (it stops after the current step)."""
        if self.running and self._worker is not None:
            self._worker.cancel()

    def reset(self) -> None:
        """Back to IDLE (only when no run is active)."""
        if not self.running:
            self._set_state(RunState.IDLE)

    def wait(self, timeout_ms: int = 60_000) -> bool:
        """Block until the worker thread has ended (for tests and shutdown)."""
        return self._thread.wait(timeout_ms) if self._thread is not None else True

    def _done(self) -> None:
        self.elapsed_s = time.perf_counter() - self.started_at
        self._set_state(RunState.DONE)

    def _on_finished(self, result: object) -> None:
        self._done()
        self.finished.emit(result)

    def _on_cancelled(self, result: object) -> None:
        self._done()
        self.cancelled.emit(result)

    def _on_failed(self, report: object) -> None:
        self._done()
        self.failed.emit(report)

    def _on_thread_finished(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
        if self._worker is not None:
            self._worker.deleteLater()
        self._thread = None
        self._worker = None
