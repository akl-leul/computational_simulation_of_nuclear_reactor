"""Friendly error dialog: title, summary, problems, hints, details and a link to the log folder.

Owner: Leul A. Kassahun.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from radtherm.services.errors import ErrorReport
from radtherm.utils.paths import user_log_dir

__all__ = ["ErrorDialog", "open_log_folder"]

DETAILS_HEIGHT_PX = 220


def open_log_folder() -> bool:
    """Open the per-user log folder in the file manager."""
    folder = user_log_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))


class ErrorDialog(QDialog):
    """Non-modal dialog for one :class:`ErrorReport`."""

    def __init__(self, report: ErrorReport, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.report = report
        self.setWindowTitle(report.title)
        self.setObjectName("errorDialog")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)

        title = QLabel(f"<b>{report.title}</b>")
        self.body = QLabel(report.text)
        self.body.setWordWrap(True)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details = QPlainTextEdit(report.traceback)
        self.details.setReadOnly(True)
        self.details.setFixedHeight(DETAILS_HEIGHT_PX)
        self.details.setVisible(False)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.close)
        self.details_button = QPushButton("Show details")
        self.details_button.setCheckable(True)
        self.details_button.setEnabled(bool(report.traceback))
        self.details_button.toggled.connect(self._toggle_details)
        self.log_button = QPushButton("Open log folder")
        self.log_button.clicked.connect(lambda: open_log_folder())
        for button in (self.details_button, self.log_button):
            buttons.addButton(button, QDialogButtonBox.ButtonRole.ActionRole)

        lay = QVBoxLayout(self)
        lay.addWidget(title)
        lay.addWidget(self.body)
        lay.addWidget(self.details)
        lay.addWidget(buttons)

    def _toggle_details(self, on: bool) -> None:
        self.details.setVisible(on)
        self.details_button.setText("Hide details" if on else "Show details")
        self.adjustSize()
