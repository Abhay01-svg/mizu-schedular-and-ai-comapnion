import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from core.app_controller import AppController


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("MIZU Desktop AI Companion")
    app.setQuitOnLastWindowClosed(False)
    controller = AppController(Path(__file__).resolve().parent)
    controller.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
