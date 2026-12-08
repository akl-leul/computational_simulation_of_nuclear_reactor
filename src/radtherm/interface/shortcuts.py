"""Keyboard shortcuts: one table, used to bind the actions and to show Help → Keyboard shortcuts.

No single-letter global keys, so typing in the parameter panel never triggers an action (Space only
acts while the Flow tab has focus).

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

__all__ = ["SHORTCUTS", "Shortcut", "ShortcutsDialog", "key_for"]


@dataclass(frozen=True)
class Shortcut:
    """One shortcut: action name (internal), key sequence and description."""

    name: str
    key: str
    description: str


SHORTCUTS: tuple[Shortcut, ...] = (
    Shortcut("run", "Ctrl+R", "Run the simulation"),
    Shortcut("pause", "Ctrl+P", "Pause / resume a transient"),
    Shortcut("cancel", "Ctrl+.", "Cancel the run"),
    Shortcut("reset", "Ctrl+Shift+R", "Reset to the loaded case"),
    Shortcut("open", "Ctrl+O", "Open a case file"),
    Shortcut("save", "Ctrl+S", "Save the case as…"),
    Shortcut("export_folder", "Ctrl+E", "Export the full results folder"),
    *(Shortcut(f"tab{n}", f"Ctrl+{n}", f"Result tab {n}") for n in range(1, 8)),
    Shortcut("log", "Ctrl+L", "Run-log viewer"),
    Shortcut("dock", "Ctrl+D", "Show / hide the Parameters panel"),
    Shortcut("theme", "Ctrl+Shift+T", "Toggle light / dark theme"),
    Shortcut("shortcuts", "F1", "This list of shortcuts"),
    Shortcut("fullscreen", "F11", "Full screen"),
    Shortcut("quit", "Ctrl+Q", "Quit"),
    Shortcut("flow_play", "Space", "Play / pause the flow animation (Flow tab focused)"),
)
"""Every shortcut, in the order shown in the help dialog."""


def key_for(name: str) -> str:
    """The key sequence of action ``name``.

    Raises:
        KeyError: If there is no such shortcut.
    """
    for shortcut in SHORTCUTS:
        if shortcut.name == name:
            return shortcut.key
    raise KeyError(f"no shortcut named {name!r}")


class ShortcutsDialog(QDialog):
    """Help → Keyboard shortcuts."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keyboard shortcuts")
        rows = "".join(
            f"<tr><td style='padding-right:16px'><b>{s.key}</b></td><td>{s.description}</td></tr>"
            for s in SHORTCUTS
        )
        self.label = QLabel(f"<table>{rows}</table>")
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.label)
        lay.addWidget(buttons)
