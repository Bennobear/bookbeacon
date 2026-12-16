import logging
import sys
from pathlib import Path
from queue import Empty, Queue
from urllib.error import URLError

from PySide6.QtCore import Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .config import DEFAULTS, Settings, get_default_paths, load_config, save_config
from .instance import AlreadyRunningError, InstanceLock, activation_name
from .provider_catalog import PROVIDERS
from .service import Status
from .startup import get_startup_status, set_startup_status, startup_supported
from .updates import PROJECT_URL, RELEASES_URL, latest_release
from .worker import RPCWorker


class UpdateChecker(QThread):
    result = Signal(str, str)

    def run(self) -> None:
        try:
            release = latest_release()
            self.result.emit(release.version if release else '', '')
        except (URLError, OSError, ValueError, RuntimeError) as exc:
            self.result.emit('', type(exc).__name__)


class RPCWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f'BookBeacon v{__version__}')
        self.resize(850, 530)
        self.setMinimumSize(780, 500)
        self.ini_path, self.log_path = get_default_paths()
        self.config = load_config(self.ini_path)
        self.logs: Queue[logging.LogRecord] = Queue()
        self.statuses: Queue[Status] = Queue()
        self.worker = RPCWorker(self.ini_path, self.log_path, self.logs, self.statuses)
        self.quitting = False
        self.minimize_on_connect = False
        self.inputs: dict[str, QLineEdit] = {}
        self.checks: dict[str, QCheckBox] = {}
        self.numbers: dict[str, QSpinBox] = {}
        self.checker: UpdateChecker | None = None
        self.manual_update_check = False
        self._build_ui()
        self._setup_tray()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._refresh)
        self.timer.start(200)
        if self.config.getboolean('check_updates'):
            self._check_updates(automatic=True)

    def _entry(self, form: QFormLayout, key: str, label: str) -> QLineEdit:
        entry = QLineEdit(self.config[key])
        self.inputs[key] = entry
        form.addRow(QLabel(label))
        form.addRow(entry)
        return entry

    def _check(self, layout: QVBoxLayout, key: str, label: str, tooltip: str = '') -> QCheckBox:
        check = QCheckBox(label)
        check.setChecked(self.config.getboolean(key, fallback=DEFAULTS[key] == 'true'))
        check.setToolTip(tooltip)
        self.checks[key] = check
        layout.addWidget(check)
        return check

    def _number(self, form: QFormLayout, key: str, label: str) -> None:
        spin = QSpinBox()
        spin.setRange(5, 86400)
        spin.setSuffix(' s')
        spin.setSingleStep(5 if key == 'polling_rate' else 30)
        spin.setValue(self.config.getint(key, fallback=int(DEFAULTS[key])))
        self.numbers[key] = spin
        form.addRow(label, spin)

    @staticmethod
    def _section(title: str) -> QGroupBox:
        group = QGroupBox(title)
        group.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        return group

    def _build_ui(self) -> None:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 10, 20, 14)
        layout.setSpacing(10)
        root.setStyleSheet("""
            QGroupBox {
                border: none;
                margin-top: 21px;
                padding-top: 2px;
                font-weight: 600;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top center;
                padding: 2px 6px;
                font-size: 13px;
            }
            QGroupBox QLabel, QGroupBox QCheckBox {
                font-weight: normal;
            }
            QLineEdit, QSpinBox, QPushButton {
                min-height: 23px;
            }
            QCheckBox { spacing: 7px; }
            QPlainTextEdit { font-size: 11px; }
            QPushButton#connectButton {
                background-color: #7042b8;
                color: white;
                border: 1px solid #7042b8;
                border-radius: 5px;
                padding: 4px 14px;
                font-weight: 600;
            }
            QPushButton#connectButton:hover { background-color: #8154ca; }
            QPushButton#connectButton:disabled {
                background-color: #777078;
                border-color: #777078;
            }
        """)
        self.update_banner = QLabel()
        self.update_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.update_banner.setOpenExternalLinks(True)
        self.update_banner.setStyleSheet('font-weight: 600;')
        self.update_banner.setTextFormat(Qt.TextFormat.RichText)
        self.update_banner.hide()
        layout.addWidget(self.update_banner)

        columns = QHBoxLayout()
        columns.setSpacing(22)
        left = QVBoxLayout()
        center = QVBoxLayout()
        right = QVBoxLayout()
        for column in (left, center, right):
            column.setSpacing(6)
            columns.addLayout(column, 1)
        layout.addLayout(columns, 1)
        connection = self._section('Reading Server Settings')
        form = QFormLayout(connection)
        form.setContentsMargins(0, 0, 0, 0)
        form.setVerticalSpacing(5)
        self.provider_combo = QComboBox()
        for provider_id, definition in PROVIDERS.items():
            self.provider_combo.addItem(definition.name, provider_id)
        self.provider_id = self.config.get('provider', 'bookorbit')
        if self.provider_id not in PROVIDERS:
            self.provider_id = 'bookorbit'
        self.provider_combo.setCurrentIndex(self.provider_combo.findData(self.provider_id))
        form.addRow('Provider', self.provider_combo)
        self.host_entry = QLineEdit()
        form.addRow(QLabel('Server URL'))
        form.addRow(self.host_entry)
        self.username_label = QLabel('Username')
        self.username_entry = QLineEdit()
        form.addRow(self.username_label)
        form.addRow(self.username_entry)
        self.secret_label = QLabel('API key')
        self.secret_entry = QLineEdit()
        self.secret_entry.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(self.secret_label)
        form.addRow(self.secret_entry)
        self.reveal_secret = QCheckBox('Show API key')
        self.reveal_secret.toggled.connect(
            lambda checked: self.secret_entry.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        form.addRow(self.reveal_secret)
        self._load_provider_fields()
        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        left.addWidget(connection)
        status = self._section('Connection Status')
        status_layout = QFormLayout(status)
        status_layout.setContentsMargins(0, 0, 0, 0)
        status_layout.setVerticalSpacing(4)
        self.server_label = QLabel('Disconnected')
        self.discord_label = QLabel('Disconnected')
        self.server_name = QLabel(PROVIDERS[self.provider_id].name)
        status_layout.addRow(self.server_name, self.server_label)
        status_layout.addRow('Discord', self.discord_label)
        left.addWidget(status)
        activity = self._section('Reading Activity')
        activity_layout = QVBoxLayout(activity)
        activity_layout.setContentsMargins(0, 0, 0, 0)
        activity_layout.setSpacing(5)
        self.book_title = QLabel('No recent reading activity')
        self.book_title.setTextFormat(Qt.TextFormat.PlainText)
        self.book_title.setWordWrap(True)
        self.book_title.setStyleSheet('font-size: 15px; font-weight: 600;')
        self.author = QLabel('')
        self.author.setTextFormat(Qt.TextFormat.PlainText)
        self.author.setWordWrap(True)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.hide()
        self.last_sync = QLabel('Waiting for reading activity')
        self.last_sync.setWordWrap(True)
        for widget in (self.book_title, self.author, self.progress, self.last_sync):
            activity_layout.addWidget(widget)
        presence = self._section('Rich Presence Settings')
        presence_layout = QVBoxLayout(presence)
        presence_layout.setContentsMargins(0, 0, 0, 0)
        presence_layout.setSpacing(7)
        for key_name, label in (
            ('show_book_title', 'Show book title'),
            ('show_author', 'Show author'),
            ('show_reading_progress', 'Show reading progress'),
            ('show_book_cover', 'Show book cover'),
        ):
            self._check(presence_layout, key_name, label)
        privacy = self._check(
            presence_layout,
            'show_generic_status',
            'Hide book details',
            'Display generic reading activity on Discord.',
        )
        privacy.toggled.connect(self._privacy_changed)
        center.addWidget(presence)
        artwork = self._section('Artwork')
        artwork_layout = QVBoxLayout(artwork)
        artwork_layout.setContentsMargins(0, 0, 0, 0)
        artwork_layout.setSpacing(5)
        self._check(
            artwork_layout,
            'use_openlibrary',
            'Allow Open Library metadata lookup',
            'Uses the ISBN to look up public artwork, book links and page counts.',
        )
        self._check(
            artwork_layout,
            'use_metadata_fallback',
            'Allow additional metadata lookup',
            'Requires Open Library lookup. Sends audiobook ASINs to Audnexus and, '
            'when title and author are shown, searches Open Library by title and author.',
        )
        center.addWidget(artwork)
        center.addWidget(activity)
        center.addStretch()

        timing = self._section('Advanced Settings')
        timing_form = QFormLayout(timing)
        timing_form.setContentsMargins(0, 0, 0, 0)
        timing_form.setVerticalSpacing(6)
        self._number(timing_form, 'polling_rate', 'Polling rate')
        self._number(timing_form, 'inactivity_timeout', 'Idle timeout')
        self.numbers['inactivity_timeout'].setToolTip(
            'Clear presence after this many seconds without a reading sync.'
        )
        reset = QPushButton('Reset timing defaults')
        reset.clicked.connect(self._reset_timing)
        timing_form.addRow(reset)
        application = self._section('System Settings')
        application_layout = QVBoxLayout(application)
        application_layout.setContentsMargins(0, 0, 0, 0)
        application_layout.setSpacing(7)
        self.startup_check = QCheckBox('Open BookBeacon on Startup')
        self.startup_check.setEnabled(startup_supported())
        try:
            self.startup_check.setChecked(get_startup_status())
        except OSError:
            self.startup_check.setEnabled(False)
            self.startup_check.setToolTip('Could not read Windows startup settings.')
        if not startup_supported():
            self.startup_check.setToolTip('Automatic startup is currently supported on Windows.')
        self.startup_check.toggled.connect(self._startup_changed)
        application_layout.addWidget(self.startup_check)
        self._check(
            application_layout,
            'start_minimized',
            'Start Minimized (If Connected)',
            'Only minimize automatically when launched at Windows sign-in.',
        )
        self._check(application_layout, 'close_to_tray', 'Close Button Minimizes to Tray')
        right.addWidget(application)
        right.addWidget(timing)
        files = QHBoxLayout()
        ini_button = QPushButton('Open INI')
        ini_button.clicked.connect(self._open_ini)
        log_button = QPushButton('Open log')
        log_button.clicked.connect(self._open_log)
        files.addWidget(ini_button)
        files.addWidget(log_button)
        right.addLayout(files)
        right.addStretch()

        logs = self._section('Activity Log')
        logs_layout = QVBoxLayout(logs)
        logs_layout.setContentsMargins(0, 0, 0, 0)
        logs_layout.setSpacing(6)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMinimumHeight(95)
        self.log_view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.log_view.document().setMaximumBlockCount(1000)
        logs_layout.addWidget(self.log_view, 1)
        log_buttons = QHBoxLayout()
        copy = QPushButton('Copy logs')
        copy.clicked.connect(lambda: QApplication.clipboard().setText(self.log_view.toPlainText()))
        clear = QPushButton('Clear view')
        clear.clicked.connect(self.log_view.clear)
        log_buttons.addWidget(copy)
        log_buttons.addWidget(clear)
        logs_layout.addLayout(log_buttons)
        left.addWidget(logs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        self.save_button = QPushButton('Save settings')
        self.save_button.clicked.connect(self._save_clicked)
        footer.addWidget(self.save_button)
        self.connect_button = QPushButton('Connect')
        self.connect_button.setMinimumWidth(130)
        self.connect_button.setObjectName('connectButton')
        self.connect_button.setDefault(True)
        self.connect_button.clicked.connect(self._toggle)
        footer.addWidget(self.connect_button)
        footer.addStretch(1)
        layout.addLayout(footer)
        self.setCentralWidget(root)
        help_menu = self.menuBar().addMenu('Help')
        help_menu.addAction(
            'Project on GitHub', lambda: QDesktopServices.openUrl(QUrl(PROJECT_URL))
        )
        help_menu.addAction('Release notes', lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL)))
        help_menu.addAction('Check for updates', lambda: self._check_updates())
        help_menu.addAction('Open configuration folder', self._open_folder)
        help_menu.addAction('About BookBeacon', self._about)
        self._privacy_changed(privacy.isChecked())

    def _startup_changed(self, enabled: bool) -> None:
        try:
            set_startup_status(enabled)
        except OSError as exc:
            self.startup_check.blockSignals(True)
            try:
                self.startup_check.setChecked(get_startup_status())
            except OSError:
                self.startup_check.setChecked(not enabled)
            finally:
                self.startup_check.blockSignals(False)
            QMessageBox.warning(self, 'Startup settings', str(exc))

    def _reset_timing(self) -> None:
        self.numbers['polling_rate'].setValue(5)
        self.numbers['inactivity_timeout'].setValue(300)

    def _open_ini(self) -> None:
        self._open_file(self.ini_path)

    def _open_log(self) -> None:
        self._open_file(self.log_path)

    def _open_file(self, path: str) -> None:
        if not Path(path).is_file():
            QMessageBox.information(self, 'BookBeacon', 'The file does not exist yet.')
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _privacy_changed(self, hidden: bool) -> None:
        for key in (
            'show_book_title',
            'show_author',
            'show_reading_progress',
            'show_book_cover',
            'use_openlibrary',
            'use_metadata_fallback',
        ):
            self.checks[key].setEnabled(not hidden)

    def _setup_tray(self) -> None:
        base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parents[2]))
        icon = QIcon(str(base / 'images/icons/icon.png'))
        if icon.isNull():
            icon = self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        self.setWindowIcon(icon)
        self.tray = QSystemTrayIcon(icon, self)
        menu = QMenu(self)
        menu.addAction('Open BookBeacon', self._show_window)
        self.tray_connect = menu.addAction('Connect', self._toggle)
        menu.addSeparator()
        menu.addAction('Quit', self._quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_window()

    def _show_window(self) -> None:
        self.minimize_on_connect = False
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _load_provider_fields(self) -> None:
        definition = PROVIDERS[self.provider_id]
        prefix = self.provider_id
        self.host_entry.setText(self.config[f'{prefix}_host'])
        self.host_entry.setPlaceholderText(definition.placeholder)
        self.username_label.setVisible(definition.password_auth)
        self.username_entry.setVisible(definition.password_auth)
        self.username_entry.setText(
            self.config[f'{prefix}_username'] if definition.password_auth else ''
        )
        label = 'Password' if definition.password_auth else 'API key'
        self.secret_label.setText(label)
        self.reveal_secret.setChecked(False)
        self.reveal_secret.setText(f'Show {label.lower()}')
        key = 'password' if definition.password_auth else 'api_key'
        self.secret_entry.setText(self.config[f'{prefix}_{key}'])

    def _store_provider_fields(self) -> None:
        prefix = self.provider_id
        self.config['provider'] = prefix
        self.config[f'{prefix}_host'] = self.host_entry.text().strip()
        if PROVIDERS[prefix].password_auth:
            self.config[f'{prefix}_username'] = self.username_entry.text().strip()
            self.config[f'{prefix}_password'] = self.secret_entry.text()
        else:
            self.config[f'{prefix}_api_key'] = self.secret_entry.text().strip()

    def _provider_changed(self, index: int) -> None:
        provider_id = self.provider_combo.itemData(index)
        if not isinstance(provider_id, str) or provider_id not in PROVIDERS:
            return
        self._store_provider_fields()
        self.provider_id = provider_id
        self._load_provider_fields()
        self.server_name.setText(PROVIDERS[provider_id].name)

    def _save(self) -> None:
        self._store_provider_fields()
        for key, entry in self.inputs.items():
            self.config[key] = entry.text().strip()
        for key, check in self.checks.items():
            self.config[key] = str(check.isChecked()).lower()
        for key, spin in self.numbers.items():
            self.config[key] = str(spin.value())
        Settings.from_config(self.config)
        save_config(self.ini_path, self.config)

    def _save_clicked(self) -> None:
        try:
            self._save()
            QMessageBox.information(
                self,
                'BookBeacon',
                'Settings saved. Reconnect to apply.' if self.worker.running else 'Settings saved.',
            )
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Configuration', str(exc))

    def _toggle(self) -> None:
        if self.worker.running:
            self.minimize_on_connect = False
            self.worker.stop()
            self.connect_button.setEnabled(False)
            self.tray_connect.setEnabled(False)
            self.connect_button.setText('Disconnecting…')
            return
        if self.quitting:
            return
        try:
            self._save()
            self.worker.start()
            self.server_label.setText('Connecting…')
            self.discord_label.setText('Connecting…')
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, 'Configuration', str(exc))
        self._refresh()

    def _display_status(self, status: Status) -> None:
        self.server_label.setText('Connected' if status.server else 'Disconnected')
        self.discord_label.setText('Connected' if status.discord else 'Disconnected')
        self.tray.setToolTip(f'BookBeacon — {status.message}')
        if self.minimize_on_connect:
            self.minimize_on_connect = False
            if status.server and status.discord and self.tray.isVisible() and not self.quitting:
                self.hide()
        activity = status.activity
        self.book_title.setText(activity.title if activity else 'No recent reading activity')
        self.author.setText(activity.author if activity else '')
        has_progress = activity is not None and activity.percentage is not None
        self.progress.setVisible(has_progress)
        if activity:
            if activity.percentage is not None:
                self.progress.setValue(round(activity.percentage))
            self.last_sync.setText(
                'Last sync: ' + activity.updated_at.astimezone().strftime('%H:%M:%S')
            )
        else:
            self.last_sync.setText(status.message)

    def _refresh(self) -> None:
        while True:
            try:
                self.log_view.appendPlainText(self.logs.get_nowait().getMessage())
            except Empty:
                break
        while True:
            try:
                self._display_status(self.statuses.get_nowait())
            except Empty:
                break
        self.provider_combo.setEnabled(not self.worker.running)
        if not self.worker.running:
            self.minimize_on_connect = False
            self.connect_button.setEnabled(True)
            self.tray_connect.setEnabled(True)
            self.connect_button.setText('Connect')
            self.tray_connect.setText('Connect')
            self.server_label.setText('Disconnected')
            self.discord_label.setText('Disconnected')
            if self.quitting and not (self.checker and self.checker.isRunning()):
                QApplication.quit()
        elif self.connect_button.isEnabled():
            self.connect_button.setText('Disconnect')
            self.tray_connect.setText('Disconnect')

    def _check_updates(self, *, automatic: bool = False) -> None:
        if self.checker and self.checker.isRunning():
            return
        self.manual_update_check = not automatic
        self.checker = UpdateChecker(self)
        self.checker.result.connect(self._update_result)
        self.checker.start()

    def _update_result(self, version: str, error: str) -> None:
        if not version and not self.manual_update_check:
            self.update_banner.hide()
            return
        if version:
            self.update_banner.setText(
                f'<a href="{RELEASES_URL}">Update available: v{__version__} → v{version}</a>'
            )
        elif error:
            self.update_banner.setText('Could not check for updates. Try again later.')
        else:
            self.update_banner.setText('No newer stable release found.')
        self.update_banner.show()

    def _open_folder(self) -> None:
        folder = Path(self.ini_path).parent
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _about(self) -> None:
        QMessageBox.about(
            self,
            'About BookBeacon',
            f'BookBeacon v{__version__}\nDiscord Rich Presence for readers and listeners.\n\n'
            'Based on Jellyfin RPC by Ken Sible.\n' + PROJECT_URL,
        )

    def _quit(self) -> None:
        self.quitting = True
        self.minimize_on_connect = False
        self.worker.stop()
        self.hide()
        self.tray.hide()
        self._refresh()

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()
        if self.tray.isVisible() and self.checks['close_to_tray'].isChecked():
            self.hide()
        else:
            self._quit()


def _activate_existing() -> bool:
    # The first instance may still be constructing its window/listener.
    for _ in range(5):
        socket = QLocalSocket()
        socket.connectToServer(activation_name())
        if socket.waitForConnected(200):
            socket.disconnectFromServer()
            return True
        QThread.msleep(100)
    return False


def _run_window(app: QApplication, startup_launch: bool) -> int:
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
    name = activation_name()
    # Only the OS lock owner may remove an old socket left by a crash.
    QLocalServer.removeServer(name)
    if not server.listen(name):
        logging.getLogger('RPC').warning('Could not create window activation listener')
    window = RPCWindow()

    def activate() -> None:
        while server.hasPendingConnections():
            socket = server.nextPendingConnection()
            if socket is not None:
                socket.close()
                socket.deleteLater()
            if not window.quitting:
                window._show_window()

    server.newConnection.connect(activate)
    window.show()
    try:
        Settings.from_config(window.config)
    except ValueError:
        pass
    else:
        window.minimize_on_connect = (
            startup_launch
            and window.config.getboolean('start_minimized', fallback=False)
            and window.tray.isVisible()
        )
        window._toggle()
    try:
        return app.exec()
    finally:
        server.close()


def main() -> None:
    startup_launch = '--startup' in sys.argv[1:]
    app = QApplication([arg for arg in sys.argv if arg != '--startup'])
    app.setApplicationName('BookBeacon')
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    try:
        with InstanceLock():
            result = _run_window(app, startup_launch)
    except AlreadyRunningError:
        if not startup_launch and not _activate_existing():
            QMessageBox.information(None, 'BookBeacon', 'BookBeacon is already running.')
        return
    except OSError as exc:
        QMessageBox.warning(None, 'BookBeacon', str(exc))
        return
    sys.exit(result)


if __name__ == '__main__':
    main()
