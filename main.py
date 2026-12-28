import sys
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QLockFile
from config import FOLDER
from gui.dashboard import Dashboard


def main(firebase=None):
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    lock = QLockFile(str(FOLDER / 'dashboard.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.warning(None, 'HCM-UTE', 'Kiểm tra cửa sổ đang mở hoặc quyền ghi thư mục data.')
        return
    window = Dashboard(firebase)
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
