"""SimulationService: the facade that the CLI and (from Phase 12) the GUI use to run the core.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from pathlib import Path

from radtherm.config.case import RadthermCase
from radtherm.config.loader import load_case, load_preset
from radtherm.domain.results import SteadyResult
from radtherm.io.export import write_steady_results
from radtherm.physics.properties import PropertyProvider
from radtherm.solver.steady import SteadySolver
from radtherm.utils.exceptions import ConfigError

__all__ = ["SimulationService"]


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

    def export_steady(self, result: SteadyResult, out_dir: Path | str) -> list[Path]:
        """Write the steady CSV and JSON files; returns the paths written."""
        return write_steady_results(result, out_dir)
