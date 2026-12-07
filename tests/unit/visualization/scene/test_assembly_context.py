"""The visual-only 17×17 assembly context and the shared lattice."""

import numpy as np
import pytest

from radtherm.config import load_preset
from radtherm.validation.suite import with_values
from radtherm.visualization import lattice
from radtherm.visualization.blueprint import sheets
from radtherm.visualization.lattice import LATTICE_SIZE, LatticeCell
from radtherm.visualization.scene.assembly_context import (
    ILLUSTRATIVE_SPACER_GRID_COUNT,
    build_assembly,
    lattice_offsets,
    spacer_grid_positions,
)

SCALE = 0.05


def test_shared_lattice() -> None:
    """2D sheets and 3D context use the one lattice module (Phase 09 behaviour unchanged)."""
    assert sheets.lattice_pattern is lattice.lattice_pattern
    assert sheets.LatticeCell is lattice.LatticeCell
    assert sheets.GUIDE_TUBE_POSITIONS is lattice.GUIDE_TUBE_POSITIONS


def test_assembly_counts() -> None:
    case = load_preset("pwr_reference")
    ctx = build_assembly(case, axial_scale=SCALE, resolution=8)
    assert len(ctx.fuel_positions) == 263
    assert len(ctx.guide_positions) == 24
    total = len(ctx.fuel_positions) + len(ctx.guide_positions) + 1 + 1  # + instrument + simulated
    assert total == LATTICE_SIZE**2 == 289
    assert (0.0, 0.0) not in ctx.fuel_positions  # the simulated rod is drawn by the scene
    assert ctx.illustrative_spacers
    assert len(ctx.spacer_z_m) == ILLUSTRATIVE_SPACER_GRID_COUNT
    # The instrument tube is the lattice centre (8, 8), one pitch right of the default rod (8, 7).
    p = case.geometry.rod_pitch_m
    assert ctx.instrument_position == pytest.approx((p, 0.0))
    for mesh in (ctx.fuel_rods, ctx.guide_tubes, ctx.instrument_tube, ctx.spacer_grids):
        assert mesh.n_points > 0
    half = LATTICE_SIZE * p / 2.0
    xmin, xmax, ymin, ymax = ctx.nozzles.bounds[:4]
    assert xmax - xmin == pytest.approx(2 * half) and ymax - ymin == pytest.approx(2 * half)


def test_simulated_rod_position() -> None:
    p = 0.0126
    groups = lattice_offsets(p, (0, 0))
    assert groups[LatticeCell.SIMULATED] == [(0.0, 0.0)]
    xs = [x for x, _ in groups[LatticeCell.FUEL]]
    ys = [y for _, y in groups[LatticeCell.FUEL]]
    assert min(xs) == pytest.approx(0.0) and max(xs) == pytest.approx(16 * p)
    assert max(ys) == pytest.approx(0.0) and min(ys) == pytest.approx(-16 * p)
    with pytest.raises(ValueError, match="guide-tube or instrument"):
        lattice_offsets(p, (8, 8))


def test_spacer_grids_from_config() -> None:
    base = load_preset("pwr_reference")
    z, illustrative = spacer_grid_positions(base)
    length = base.geometry.heated_length_m
    assert illustrative
    assert np.allclose(z, (np.arange(8) + 0.5) * length / 8)
    case = with_values(
        base,
        **{
            "operating.local_losses.spacer_grid_count": 3,
            "operating.local_losses.spacer_grid_positions_m": [0.5, 1.5, 2.5],
        },
    )
    z, illustrative = spacer_grid_positions(case)
    assert not illustrative and z == (0.5, 1.5, 2.5)
    ctx = build_assembly(case, axial_scale=SCALE, resolution=8)
    assert ctx.spacer_z_m == (0.5, 1.5, 2.5) and not ctx.illustrative_spacers
