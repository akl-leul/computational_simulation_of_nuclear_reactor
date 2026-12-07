"""17×17 PWR assembly lattice pattern, shared by the blueprint sheets and the 3D scene.

Visual context only: the model is one rod and its subchannel. The guide-tube layout is the
standard Westinghouse-type 17×17 pattern (24 guide tubes, 1 central instrument tube), marked
VERIFY (Siyam/Imran).

Owner: Siyam S. Buzuneh (moved here from ``blueprint/sheets.py`` in Phase 10).
"""

from __future__ import annotations

from enum import StrEnum

__all__ = [
    "GUIDE_TUBE_POSITIONS",
    "INSTRUMENT_TUBE_POSITION",
    "LATTICE_SIZE",
    "SIMULATED_ROD_DEFAULT",
    "LatticeCell",
    "lattice_pattern",
]

LATTICE_SIZE = 17
GUIDE_TUBE_POSITIONS: tuple[tuple[int, int], ...] = (
    (2, 5), (2, 8), (2, 11),
    (3, 3), (3, 13),
    (5, 2), (5, 5), (5, 8), (5, 11), (5, 14),
    (8, 2), (8, 5), (8, 11), (8, 14),
    (11, 2), (11, 5), (11, 8), (11, 11), (11, 14),
    (13, 3), (13, 13),
    (14, 5), (14, 8), (14, 11),
)  # fmt: skip
"""(row, column) of the 24 guide tubes, counted from 0 at the top left."""
INSTRUMENT_TUBE_POSITION = (8, 8)
SIMULATED_ROD_DEFAULT = (8, 7)
"""Q5: a fuel position next to the centre."""


class LatticeCell(StrEnum):
    """Content of one lattice position."""

    FUEL = "fuel rod"
    GUIDE_TUBE = "guide tube"
    INSTRUMENT_TUBE = "instrument tube"
    SIMULATED = "simulated rod (this model)"


def lattice_pattern(
    simulated_rod: tuple[int, int] = SIMULATED_ROD_DEFAULT,
) -> tuple[tuple[LatticeCell, ...], ...]:
    """The 17×17 pattern, rows from the top.

    Raises:
        ValueError: If ``simulated_rod`` is off the lattice or not a fuel position.
    """
    row, col = simulated_rod
    if not (0 <= row < LATTICE_SIZE and 0 <= col < LATTICE_SIZE):
        raise ValueError(f"simulated rod {simulated_rod} is outside the 17×17 lattice")
    if simulated_rod in GUIDE_TUBE_POSITIONS or simulated_rod == INSTRUMENT_TUBE_POSITION:
        raise ValueError(
            f"simulated rod {simulated_rod} is a guide-tube or instrument-tube position; "
            "choose a fuel position"
        )
    guides = set(GUIDE_TUBE_POSITIONS)

    def cell(r: int, c: int) -> LatticeCell:
        if (r, c) == simulated_rod:
            return LatticeCell.SIMULATED
        if (r, c) == INSTRUMENT_TUBE_POSITION:
            return LatticeCell.INSTRUMENT_TUBE
        if (r, c) in guides:
            return LatticeCell.GUIDE_TUBE
        return LatticeCell.FUEL

    return tuple(tuple(cell(r, c) for c in range(LATTICE_SIZE)) for r in range(LATTICE_SIZE))
