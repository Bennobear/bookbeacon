"""Small Qt GUI; no HTTP or Discord protocol logic in widgets."""
import logging
import sys
from pathlib import Path
from queue import Empty, Queue

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon, QCloseEvent
from PySide6.QtWidgets import (QApplication, QCheckBox, QFormLayout, QLineEdit,
    QMainWindow, QMenu, QPushButton, QSpinBox, QSystemTrayIcon, QPlainTextEdit,
    QVBoxLayout, QWidget, QMessageBox)

from .config import Settings, get_default_paths, load_config, save_config
from .worker import RPCWorker


class RPCWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle('BookOrbit RPC')
        self.resize(540, 620)
        self.ini_path, log_path = get_default_paths()
        self.config = load_config(self.ini_path)
        self.logs: Queue[logging.LogRecord] = Queue()
        self.worker = RPCWorker(self.ini_path, log_path, self.logs)
        self.quitting = False
        self.inputs: dict[str, QLineEdit] = {}
        self.checks: dict[str, QCheckBox] = {}
        self.numbers: dict[str, QSpinBox] = {}
        self._build_ui()
        self._setup_tray()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh)
        self.timer.start(250)

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        form = QFormLayout()
        for key, label in [('bookorbit_host', 'Server URL'), ('bookorbit_api_key', 'API key'), ('discord_client_id', 'Discord application ID')]:
            entry = QLineEdit(self.config[key])
            if key == 'bookorbit_api_key':
                entry.setEchoMode(QLineEdit.EchoMode.Password)
            self.inputs[key] = entry
            form.addRow(label, entry)
        for key, label in [('polling_rate', 'Polling interval (seconds)'), ('inactivity_timeout', 'Idle timeout (seconds)')]:
            spin = QSpinBox()
            spin.setRange(5, 86400)
            spin.setValue(self.config.getint(key))
            self.numbers[key] = spin
            form.addRow(label, spin)
        for key, label in [('show_book_title', 'Show title'), ('show_author', 'Show author'), ('show_reading_progress', 'Show progress'), ('show_generic_status', 'Hide book details'), ('show_book_cover', 'Show cover'), ('show_bookorbit_logo', 'Show app logo'), ('use_openlibrary', 'Allow public ISBN cover lookup'), ('start_minimized', 'Start minimized')]:
            check = QCheckBox(label)
            check.setChecked(self.config.getboolean(key))
            self.checks[key] = check
            form.addRow(check)
        layout.addLayout(form)
        self.connect_button = QPushButton('Connect')
        self.connect_button.clicked.connect(self._toggle)
        layout.addWidget(self.connect_button)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.document().setMaximumBlockCount(500)
        layout.addWidget(self.log_view)
        self.setCentralWidget(root)

    def _setup_tray(self) -> None:
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
        icon = QIcon(str(base / 'images/icons/icon.png'))
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu(self)
        menu.addAction('Open', self.showNormal)
        menu.addAction('Connect / Disconnect', self._toggle)
        menu.addAction('Quit', self._quit)
        self.tray.setContextMenu(menu)
        if QSystemTrayIcon.isSystemTrayAvailable() and not icon.isNull():
            self.tray.show()

    def _save(self) -> None:
        for key, entry in self.inputs.items():
            self.config[key] = entry.text().strip()
        for key, check in self.checks.items():
            self.config[key] = str(check.isChecked()).lower()
        for key, spin in self.numbers.items():
            self.config[key] = str(spin.value())
        Settings.from_config(self.config)
        save_config(self.ini_path, self.config)

    def _toggle(self) -> None:
        if self.worker.running:
            self.worker.stop()
            self.connect_button.setEnabled(False)
            self.connect_button.setText('Disconnecting…')
            return
        try:
            self._save()
            self.worker.start()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Configuration', str(exc))
        self._refresh()

    def _refresh(self) -> None:
        while True:
            try:
                self.log_view.appendPlainText(self.logs.get_nowait().getMessage())
            except Empty:
                break
        if not self.worker.running:
            self.connect_button.setEnabled(True)
            self.connect_button.setText('Connect')
            if self.quitting:
                QApplication.quit()
        elif self.connect_button.isEnabled():
            self.connect_button.setText('Disconnect')

    def _quit(self) -> None:
        self.quitting = True
        self.worker.stop()
        self.hide()
        self._refresh()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        if self.tray.isVisible():
            self.hide()
        else:
            self._quit()


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = RPCWindow()
    if window.config['bookorbit_host'] and window.config['discord_client_id']:
        window._toggle()
    if not (window.config.getboolean('start_minimized') and window.worker.running and window.tray.isVisible()):
        window.show()
    sys.exit(app.exec())
