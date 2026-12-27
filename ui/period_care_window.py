from PySide6.QtWidgets import QDialog, QVBoxLayout
from ui.period_care_page import PeriodCarePage


class PeriodCareWindow(QDialog):
    """Optional standalone dialog wrapper around PeriodCarePage for compatibility."""

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MIZU — Period Care")
        self.resize(840, 620)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.page = PeriodCarePage(manager)
        layout.addWidget(self.page)
