"""GUI bootstrap (``radtherm-gui``).

The PySide6 main window is implemented in Phase 12. Until then this entry point only reports
that the GUI is not available yet; it deliberately imports no Qt modules.
"""

from __future__ import annotations

import sys

__all__ = ["main"]

EXIT_NOT_IMPLEMENTED = 2


def main() -> int:
    """Launch the desktop GUI (placeholder until Phase 12)."""
    print("RADTHERM GUI arrives in Phase 12.", file=sys.stderr)
    return EXIT_NOT_IMPLEMENTED
