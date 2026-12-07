"""SimulationService: the facade that the CLI and (from Phase 12) the GUI use to run the core.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from radtherm.config.case import RadthermCase
from radtherm.config.loader import load_case, load_preset
from radtherm.domain.results import SteadyResult, TransientResult
from radtherm.io.export import write_steady_results, write_transient_results
from radtherm.physics.properties import PropertyProvider
from radtherm.solver.steady import SteadySolver
from radtherm.solver.transient import CancelCallback, ProgressCallback, TransientSolver
from radtherm.utils.exceptions import ConfigError
from radtherm.utils.logging_setup import run_context

__all__ = ["Mode", "SimulationService"]

Mode = Literal["steady", "transient"]


class SimulationService:
    """Stateless facade over case loading, solving and export."""

    def load(self, *, config: Path | str | None = None, preset: str | None = None) -> RadthermCase:
        """Load a case from a TOML file or a named preset (exactly one of the two).

        Raises:
            ConfigError: If neither or both are given, or the case is invalid.
        """
        if config is not None and preset is None:
            return load_case(config)
        if preset is not None and config is None:
            return load_preset(preset)
        raise ConfigError("give exactly one of a config file or a preset name")

    def run_steady(
        self,
        case: RadthermCase,
        *,
        provider: PropertyProvider | None = None,
        run_id: str | None = None,
    ) -> SteadyResult:
        """Solve the coupled steady state of ``case``."""
        return SteadySolver(provider).solve(case, run_id=run_id)

    def run(
        self,
        case: RadthermCase,
        mode: Mode,
        *,
        run_id: str | None = None,
        progress: ProgressCallback | None = None,
        cancel: CancelCallback | None = None,
    ) -> SteadyResult | TransientResult:
        """Run ``case`` in ``mode`` (the GUI entry point).

        Raises:
            ConfigError: For transient mode without a scenario, or an unknown mode.
        """
        if run_id is None:
            return self._run(case, mode, run_id, progress, cancel)
        with run_context(run_id):
            return self._run(case, mode, run_id, progress, cancel)

    def _run(
        self,
        case: RadthermCase,
        mode: Mode,
        run_id: str | None,
        progress: ProgressCallback | None,
        cancel: CancelCallback | None,
    ) -> SteadyResult | TransientResult:
        if mode == "steady":
            return self.run_steady(case, run_id=run_id)
        if mode == "transient":
            if case.scenario.kind == "none":
                raise ConfigError(
                    "transient mode needs a scenario: choose one under 'Transient scenario'"
                )
            return self.run_transient(case, run_id=run_id, progress=progress, cancel=cancel)
        raise ConfigError(f"unknown mode {mode!r}: use 'steady' or 'transient'")

    def export_steady(self, result: SteadyResult, out_dir: Path | str) -> list[Path]:
        """Write the steady CSV and JSON files; returns the paths written."""
        return write_steady_results(result, out_dir)

    def run_transient(
        self,
        case: RadthermCase,
        *,
        provider: PropertyProvider | None = None,
        run_id: str | None = None,
        progress: ProgressCallback | None = None,
        cancel: CancelCallback | None = None,
    ) -> TransientResult:
        """Run the case's transient scenario from the nominal steady state."""
        return TransientSolver(provider).solve(
            case, run_id=run_id, progress=progress, cancel=cancel
        )

    def export_transient(
        self, result: TransientResult, out_dir: Path | str, *, snapshots: bool = False
    ) -> list[Path]:
        """Write the transient history CSV, JSON summary and optional axial snapshots."""
        return write_transient_results(result, out_dir, snapshots=snapshots)
