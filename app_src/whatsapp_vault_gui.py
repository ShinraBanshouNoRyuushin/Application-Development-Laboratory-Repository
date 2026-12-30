import csv
import ctypes
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from db_guard import ProtectedDatabase
from gdrive_client import (
    drive_file_web_url,
    generate_pkce_pair,
    load_client_secrets_json,
    parse_drive_folder_id,
)
from trace_logger import TraceLogger
from vault_engine import (
    DEFAULT_CONFIG,
    build_gdrive_client,
    download_drive_file_for_preview,
    get_app_base_dir,
    get_explorer_chats,
    get_explorer_files,
    get_local_cache_dir,
    get_protected_db,
    load_config,
    recategorize_google_drive_vault,
    save_config,
    sync_google_drive_vault,
)


APP_NAME = "WhatsApp Vault Studio"
APP_VERSION = "3.0.0"

EXPLORER_COLUMNS = [
    ("file_name", "File Name"),
    ("chat_name", "Chat / Group"),
    ("category", "Category"),
    ("date_time", "Date & Time"),
    ("month", "Month"),
    ("size_bytes", "Size"),
    ("direction", "Direction"),
    ("sender_jid", "Sender JID"),
    ("mime_type", "MIME Type"),
    ("caption", "Caption"),
    ("message_id", "Message ID"),
    ("duration_sec", "Duration (s)"),
    ("dimensions", "Dimensions"),
    ("drive_file_id", "Drive File ID"),
]


DARK_QSS = """
QMainWindow, QDialog, QWidget {
    background-color: #0b1120;
    color: #e2e8f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #1e293b;
    border-radius: 8px;
    background-color: #0f172a;
    padding: 8px;
}
QTabBar::tab {
    background-color: #111827;
    color: #94a3b8;
    border: 1px solid #1e293b;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 9px 18px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #0f172a;
    color: #10b981;
    border-color: #10b981;
}
QTabBar::tab:hover:!selected {
    background-color: #1e293b;
    color: #f1f5f9;
}
QGroupBox {
    border: 1px solid #1e293b;
    border-radius: 8px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: #34d399;
    background-color: #0d1526;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
}
QLineEdit, QSpinBox, QTextEdit {
    background-color: #0b1222;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 22px;
    selection-background-color: #10b981;
}
QSpinBox {
    min-height: 30px;
    min-width: 96px;
    padding: 4px 10px;
}
QLineEdit:focus, QSpinBox:focus, QTextEdit:focus {
    border: 1px solid #10b981;
}
QPushButton {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #273549;
    border-color: #10b981;
}
QPushButton:pressed {
    background-color: #0f172a;
}
QPushButton#PrimaryBtn {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton#PrimaryBtn:hover {
    background-color: #10b981;
}
QPushButton#DangerBtn {
    background-color: #991b1b;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton#DangerBtn:hover {
    background-color: #dc2626;
}
QTableWidget, QListWidget {
    background-color: #0b1222;
    alternate-background-color: #0f182c;
    border: 1px solid #1e293b;
    border-radius: 6px;
    gridline-color: #1e293b;
    outline: none;
}
QHeaderView::section {
    background-color: #131f35;
    color: #cbd5e1;
    border: none;
    border-right: 1px solid #1e293b;
    border-bottom: 1px solid #1e293b;
    padding: 7px 10px;
    font-weight: 600;
}
QProgressBar {
    background-color: #111827;
    border: 1px solid #1e293b;
    border-radius: 7px;
    text-align: center;
    color: #f8fafc;
    font-weight: 600;
    min-height: 22px;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #34d399);
    border-radius: 6px;
}
QCheckBox {
    spacing: 8px;
    color: #e2e8f0;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0b1222;
}
QCheckBox::indicator:checked {
    background-color: #10b981;
    border-color: #34d399;
}
/* Professional sleek scrollbars */
QScrollBar:vertical {
    background: #0b1222;
    width: 10px;
    margin: 2px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #334155;
    min-height: 30px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #10b981;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #0b1222;
    height: 10px;
    margin: 2px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #334155;
    min-width: 30px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background: #10b981;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
"""


def format_bytes(num: int) -> str:
    n = float(num or 0)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0 or unit == "TB":
            return f"{n:.2f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024.0
    return f"{n:.2f} TB"


def format_eta(seconds: float) -> str:
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s}s"
    m, sec = divmod(s, 60)
    if m < 60:
        return f"{m}m {sec:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h {m:02d}m"


def get_resource_icon_path() -> str:
    candidates = [
        os.path.join(getattr(sys, "_MEIPASS", ""), "app_icon.ico"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_icon.ico"),
        os.path.join(get_app_base_dir(), "app_icon.ico"),
    ]
    for p in candidates:
        if p and os.path.exists(p):
            return p
    return ""


def maybe_relaunch_as_admin(cfg: Dict[str, Any]) -> bool:
    if os.name != "nt" or not cfg.get("always_admin", False):
        return False
    try:
        if ctypes.windll.shell32.IsUserAnAdmin():
            return False
        params = subprocess.list2cmdline(sys.argv[1:])
        exe = sys.executable
        if not getattr(sys, "frozen", False):
            params = subprocess.list2cmdline([os.path.abspath(__file__)] + sys.argv[1:])
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)
        return rc > 32
    except Exception:
        return False


class SortableTableItem(QTableWidgetItem):
    """Numeric/timestamp-aware QTableWidgetItem so column sorting is exact."""

    def __init__(self, text: str, sort_key: Any = None):
        super().__init__(text)
        self._sort_key = text.lower() if sort_key is None else sort_key

    def __lt__(self, other: QTableWidgetItem) -> bool:
        if isinstance(other, SortableTableItem):
            try:
                return self._sort_key < other._sort_key
            except TypeError:
                return str(self._sort_key) < str(other._sort_key)
        return super().__lt__(other)


class AuthorizeWorker(QThread):
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, cfg: Dict[str, Any], parent: Optional[QObject] = None):
        super().__init__(parent)
        self.cfg = cfg

    def run(self) -> None:
        try:
            client = build_gdrive_client(self.cfg)
            about = client.authorize_interactive(timeout_sec=180)
            self.finished_ok.emit(about)
        except Exception as exc:
            self.failed.emit(str(exc))


class DownloadPreviewWorker(QThread):
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, cfg: Dict[str, Any], drive_file_id: str, file_name: str, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.cfg = cfg
        self.drive_file_id = drive_file_id
        self.file_name = file_name

    def run(self) -> None:
        try:
            local_p = download_drive_file_for_preview(self.cfg, self.drive_file_id, self.file_name)
            self.finished_ok.emit(local_p)
        except Exception as exc:
            self.failed.emit(str(exc))


class SyncWorker(QThread):
    progress = Signal(int, int, str, float)
    finished_ok = Signal(dict)
    failed = Signal(str)

    def __init__(self, cfg: Dict[str, Any], logger: TraceLogger, stop_event: threading.Event, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.cfg = cfg
        self.logger = logger
        self.stop_event = stop_event

    def run(self) -> None:
        try:
            res = sync_google_drive_vault(
                self.cfg,
                logger=self.logger,
                progress_cb=lambda d, t, msg, eta: self.progress.emit(d, t, msg, eta),
                stop_event=self.stop_event,
            )
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class RecategorizeWorker(QThread):
    finished_ok = Signal(int)
    failed = Signal(str)

    def __init__(self, cfg: Dict[str, Any], logger: TraceLogger, stop_event: threading.Event, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.cfg = cfg
        self.logger = logger
        self.stop_event = stop_event

    def run(self) -> None:
        try:
            moved = recategorize_google_drive_vault(self.cfg, logger=self.logger, stop_event=self.stop_event)
            self.finished_ok.emit(moved)
        except Exception as exc:
            self.failed.emit(str(exc))


class CloudWatcherWorker(QObject):
    trigger_sync = Signal()

    def __init__(self, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.trigger_sync.emit)

    def configure(self, enabled: bool, interval_minutes: int) -> None:
        self.timer.stop()
        if enabled:
            ms = max(1, int(interval_minutes or 15)) * 60 * 1000
            self.timer.start(ms)


class DriveFolderPickerDialog(QDialog):
    """Native Google Drive folder browser dialog."""

    def __init__(self, cfg: Dict[str, Any], title: str = "Select Google Drive Folder", parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(560, 440)
        self.cfg = cfg
        self.client = build_gdrive_client(cfg)
        self.stack: List[tuple] = [("root", "My Drive")]
        self.selected_id = ""
        self.selected_name = ""

        lay = QVBoxLayout(self)
        top_row = QHBoxLayout()
        self.up_btn = QPushButton("Up")
        self.up_btn.clicked.connect(self._go_up)
        self.path_lbl = QLabel("My Drive")
        self.path_lbl.setStyleSheet("font-weight: 600; color: #34d399;")
        top_row.addWidget(self.up_btn)
        top_row.addWidget(self.path_lbl, 1)
        lay.addLayout(top_row)

        self.folder_list = QListWidget()
        self.folder_list.itemDoubleClicked.connect(self._open_item)
        lay.addWidget(self.folder_list, 1)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self._accept_selection)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

        self._load_current()

    def _load_current(self) -> None:
        fid, _ = self.stack[-1]
        self.path_lbl.setText(" / ".join(name for _, name in self.stack))
        self.up_btn.setEnabled(len(self.stack) > 1)
        self.folder_list.clear()
        try:
            children = self.client.list_children(fid, folders_only=True)
            for ch in children:
                it = QListWidgetItem(ch.get("name", ""))
                it.setData(Qt.ItemDataRole.UserRole, ch["id"])
                self.folder_list.addItem(it)
        except Exception as exc:
            QMessageBox.warning(self, "Google Drive Error", str(exc))

    def _go_up(self) -> None:
        if len(self.stack) > 1:
            self.stack.pop()
            self._load_current()

    def _open_item(self, item: QListWidgetItem) -> None:
        fid = item.data(Qt.ItemDataRole.UserRole)
        if fid:
            self.stack.append((fid, item.text()))
            self._load_current()

    def _accept_selection(self) -> None:
        cur = self.folder_list.currentItem()
        if cur:
            self.selected_id = cur.data(Qt.ItemDataRole.UserRole)
            self.selected_name = cur.text()
        else:
            self.selected_id, self.selected_name = self.stack[-1]
        self.accept()


class StatCard(QFrame):
    def __init__(self, title: str, value: str = "0", accent: str = "#10b981"):
        super().__init__()
        self.setStyleSheet(
            f"QFrame {{ background-color: #111c33; border: 1px solid #1e293b; border-left: 4px solid {accent}; border-radius: 8px; padding: 10px; }}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("color: #94a3b8; font-size: 12px; font-weight: 600; border: none;")
        self.v_lbl = QLabel(value)
        self.v_lbl.setStyleSheet("color: #f8fafc; font-size: 20px; font-weight: 700; border: none;")
        lay.addWidget(t_lbl)
        lay.addWidget(self.v_lbl)

    def set_value(self, value: str) -> None:
        self.v_lbl.setText(value)


class MainWindow(QMainWindow):
    log_signal = Signal(str, str)

    def __init__(self, cfg: Optional[Dict[str, Any]] = None, self_test_mode: bool = False):
        super().__init__()
        self.self_test_mode = self_test_mode
        self.cfg = cfg if cfg is not None else load_config()
        self.stop_event = threading.Event()
        self.sync_worker: Optional[SyncWorker] = None
        self.recat_worker: Optional[RecategorizeWorker] = None
        self.auth_worker: Optional[AuthorizeWorker] = None
        self.preview_worker: Optional[DownloadPreviewWorker] = None

        log_path = os.path.join(get_local_cache_dir(self.cfg), "vault_studio.log")
        self.logger = TraceLogger(log_file=log_path, ui_callback=lambda lvl, msg: self.log_signal.emit(lvl, msg))
        self.log_signal.connect(self._append_log)

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.resize(1180, 760)
        icon_p = get_resource_icon_path()
        if icon_p:
            self.app_icon = QIcon(icon_p)
            self.setWindowIcon(self.app_icon)
        else:
            self.app_icon = QIcon()

        self._build_ui()
        self._setup_tray()

        self.cloud_watcher = CloudWatcherWorker(self)
        self.cloud_watcher.trigger_sync.connect(self._start_sync)
        self.cloud_watcher.configure(bool(self.cfg.get("cloud_auto_sync")), int(self.cfg.get("cloud_sync_interval_minutes", 15)))

        self._refresh_dashboard_stats()
        self._refresh_explorer()
        self._refresh_contacts()
        self._update_cloud_badge()

    def _setup_tray(self) -> None:
        if self.self_test_mode or not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(self.app_icon, self)
        menu = QMenu()
        act_show = menu.addAction("Open WhatsApp Vault Studio")
        act_show.triggered.connect(self.showNormal)
        act_sync = menu.addAction("Sync Google Drive Now")
        act_sync.triggered.connect(self._start_sync)
        menu.addSeparator()
        act_quit = menu.addAction("Quit")
        act_quit.triggered.connect(QApplication.instance().quit)
        self.tray.setContextMenu(menu)
        self.tray.setToolTip(f"{APP_NAME} v{APP_VERSION}")
        self.tray.show()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        main_lay = QVBoxLayout(root)
        main_lay.setContentsMargins(14, 12, 14, 12)
        main_lay.setSpacing(10)

        # Header Bar
        hdr = QHBoxLayout()
        title_lbl = QLabel(f"{APP_NAME}  v{APP_VERSION}")
        title_lbl.setStyleSheet("font-size: 19px; font-weight: 700; color: #f8fafc;")
        hdr.addWidget(title_lbl)
        hdr.addStretch(1)
        self.cloud_badge = QLabel("Google Drive: Not Connected")
        self.cloud_badge.setStyleSheet(
            "background-color: #1e293b; color: #fbbf24; border: 1px solid #f59e0b; border-radius: 14px; padding: 5px 14px; font-weight: 600;"
        )
        hdr.addWidget(self.cloud_badge)
        main_lay.addLayout(hdr)

        # Tabs
        self.tabs = QTabWidget()
        self.tab_dashboard = self._build_dashboard_tab()
        self.tab_explorer = self._build_explorer_tab()
        self.tab_contacts = self._build_contacts_tab()
        self.tab_settings = self._build_settings_tab()

        self.tabs.addTab(self.tab_dashboard, "Dashboard & Sync")
        self.tabs.addTab(self.tab_explorer, "Vault Explorer")
        self.tabs.addTab(self.tab_contacts, "Contacts & LID Mapper")
        self.tabs.addTab(self.tab_settings, "Settings & Google Drive")
        main_lay.addWidget(self.tabs, 1)

    def _build_dashboard_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(12)

        cards = QHBoxLayout()
        self.card_files = StatCard("Indexed Cloud Files", "0", "#10b981")
        self.card_chats = StatCard("Chats & Groups", "0", "#38bdf8")
        self.card_size = StatCard("Total Vault Size", "0 B", "#a78bfa")
        self.card_db = StatCard("Protected Local DB", "Healthy", "#34d399")
        for c in (self.card_files, self.card_chats, self.card_size, self.card_db):
            cards.addWidget(c)
        lay.addLayout(cards)

        btn_row = QHBoxLayout()
        self.btn_sync = QPushButton("Sync Google Drive Now")
        self.btn_sync.setObjectName("PrimaryBtn")
        self.btn_sync.clicked.connect(self._start_sync)

        self.btn_refile = QPushButton("Recategorize / Refile Pending")
        self.btn_refile.clicked.connect(self._start_recategorize)

        self.btn_stop = QPushButton("Stop")
        self.btn_stop.setObjectName("DangerBtn")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop_sync)

        btn_row.addWidget(self.btn_sync)
        btn_row.addWidget(self.btn_refile)
        btn_row.addWidget(self.btn_stop)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        # Progress bar + ETA readout
        prog_row = QHBoxLayout()
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.eta_label = QLabel("ETA: --")
        self.eta_label.setMinimumWidth(130)
        self.eta_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.eta_label.setStyleSheet("color: #34d399; font-weight: 700; padding-left: 8px;")
        prog_row.addWidget(self.progress_bar, 1)
        prog_row.addWidget(self.eta_label)
        lay.addLayout(prog_row)

        self.status_lbl = QLabel("Ready for Cloud-to-Cloud Google Drive sync (zero media download bandwidth).")
        self.status_lbl.setStyleSheet("color: #94a3b8;")
        lay.addWidget(self.status_lbl)

        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        lay.addWidget(self.log_box, 1)
        return w

    def _build_explorer_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(8)

        top = QHBoxLayout()
        self.chat_filter = QLineEdit()
        self.chat_filter.setPlaceholderText("Filter chats or groups...")
        self.chat_filter.textChanged.connect(self._filter_chat_list)

        self.global_search = QLineEdit()
        self.global_search.setPlaceholderText("Global search across ALL chats (filename, category, date, caption)...")
        self.global_search.textChanged.connect(self._populate_explorer_table)

        btn_csv = QPushButton("Export CSV")
        btn_csv.clicked.connect(self._export_csv)
        btn_ref = QPushButton("Refresh")
        btn_ref.clicked.connect(self._refresh_explorer)

        top.addWidget(self.chat_filter, 2)
        top.addWidget(self.global_search, 4)
        top.addWidget(btn_csv)
        top.addWidget(btn_ref)
        lay.addLayout(top)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.chat_list = QListWidget()
        self.chat_list.setMinimumWidth(240)
        self.chat_list.currentItemChanged.connect(self._populate_explorer_table)
        splitter.addWidget(self.chat_list)

        self.file_table = QTableWidget(0, len(EXPLORER_COLUMNS))
        self.file_table.setHorizontalHeaderLabels([lbl for _, lbl in EXPLORER_COLUMNS])
        self.file_table.setAlternatingRowColors(True)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.file_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.file_table.setSortingEnabled(True)
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self._explorer_row_menu)
        self.file_table.cellDoubleClicked.connect(self._open_explorer_row_default)

        hdr = self.file_table.horizontalHeader()
        hdr.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        hdr.customContextMenuRequested.connect(self._explorer_header_menu)
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        hdr.setStretchLastSection(True)
        self._apply_visible_columns()

        splitter.addWidget(self.file_table)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        lay.addWidget(splitter, 1)

        tip = QLabel("Tip: Click any column header to sort. Right-click a column header to show/hide WhatsApp DB columns. Double-click a file to open in Google Drive.")
        tip.setStyleSheet("color: #64748b; font-size: 12px;")
        lay.addWidget(tip)
        return w

    def _build_contacts_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        top = QHBoxLayout()
        self.contact_search = QLineEdit()
        self.contact_search.setPlaceholderText("Filter JID, phone, LID, or display name...")
        self.contact_search.textChanged.connect(self._refresh_contacts)
        btn_save = QPushButton("Save Custom Overrides")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_contact_overrides)
        top.addWidget(self.contact_search, 1)
        top.addWidget(btn_save)
        lay.addLayout(top)

        self.contacts_table = QTableWidget(0, 4)
        self.contacts_table.setHorizontalHeaderLabels(["JID / Phone", "Resolved Display Name (Editable)", "LID", "Source"])
        self.contacts_table.horizontalHeader().setStretchLastSection(True)
        self.contacts_table.setAlternatingRowColors(True)
        self.contacts_table.setSortingEnabled(True)
        lay.addWidget(self.contacts_table, 1)
        return w

    def _build_settings_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setSpacing(12)

        # 1. Google Drive OAuth 2.0
        g_oauth = QGroupBox("Google Drive API v3 Authorization (OAuth 2.0 PKCE)")
        fl_oauth = QGridLayout(g_oauth)
        self.ed_client_id = QLineEdit(self.cfg.get("gdrive_client_id", ""))
        self.ed_client_id.setPlaceholderText("Paste your Google Cloud Desktop OAuth Client ID")
        self.ed_client_secret = QLineEdit(self.cfg.get("gdrive_client_secret", ""))
        self.ed_client_secret.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_client_secret.setPlaceholderText("Paste your Google Cloud OAuth Client Secret")

        btn_show_sec = QPushButton("Show")
        btn_show_sec.setCheckable(True)
        btn_show_sec.toggled.connect(
            lambda chk: (
                self.ed_client_secret.setEchoMode(QLineEdit.EchoMode.Normal if chk else QLineEdit.EchoMode.Password),
                btn_show_sec.setText("Hide" if chk else "Show"),
            )
        )
        btn_import_secret = QPushButton("Import client_secret.json...")
        btn_import_secret.clicked.connect(self._import_client_secret_json)

        self.btn_authorize = QPushButton("Authorize Google Drive")
        self.btn_authorize.setObjectName("PrimaryBtn")
        self.btn_authorize.clicked.connect(self._authorize_gdrive)

        self.btn_disconnect = QPushButton("Disconnect")
        self.btn_disconnect.setObjectName("DangerBtn")
        self.btn_disconnect.clicked.connect(self._disconnect_gdrive)

        self.auth_status_lbl = QLabel("Not authorized")
        self.auth_status_lbl.setStyleSheet("color: #fbbf24; font-weight: 600;")

        fl_oauth.addWidget(QLabel("OAuth Client ID:"), 0, 0)
        fl_oauth.addWidget(self.ed_client_id, 0, 1, 1, 2)
        fl_oauth.addWidget(btn_import_secret, 0, 3)
        fl_oauth.addWidget(QLabel("OAuth Client Secret:"), 1, 0)
        fl_oauth.addWidget(self.ed_client_secret, 1, 1, 1, 2)
        fl_oauth.addWidget(btn_show_sec, 1, 3)
        act_row = QHBoxLayout()
        act_row.addWidget(self.btn_authorize)
        act_row.addWidget(self.btn_disconnect)
        act_row.addWidget(self.auth_status_lbl, 1)
        fl_oauth.addLayout(act_row, 2, 0, 1, 4)
        lay.addWidget(g_oauth)

        # 2. Google Drive Folders
        g_folders = QGroupBox("Google Drive Cloud Folders (FolderSync Source -> Organized Vault)")
        fl_f = QGridLayout(g_folders)
        self.ed_src_folder = QLineEdit(self.cfg.get("gdrive_source_folder_id", ""))
        self.ed_src_folder.setPlaceholderText("Google Drive Folder ID or URL for FolderSync Master WhatsApp folder")
        btn_browse_src = QPushButton("Browse Drive...")
        btn_browse_src.clicked.connect(lambda: self._browse_drive_folder("source"))

        self.ed_vault_folder = QLineEdit(self.cfg.get("gdrive_vault_folder_id", ""))
        self.ed_vault_folder.setPlaceholderText("Google Drive Folder ID or URL for Organized Vault Root")
        btn_browse_vault = QPushButton("Browse Drive...")
        btn_browse_vault.clicked.connect(lambda: self._browse_drive_folder("vault"))

        fl_f.addWidget(QLabel("FolderSync Source Folder:"), 0, 0)
        fl_f.addWidget(self.ed_src_folder, 0, 1)
        fl_f.addWidget(btn_browse_src, 0, 2)
        fl_f.addWidget(QLabel("Organized Vault Root:"), 1, 0)
        fl_f.addWidget(self.ed_vault_folder, 1, 1)
        fl_f.addWidget(btn_browse_vault, 1, 2)
        lay.addWidget(g_folders)

        # 3. Local Cache & 64-Digit Backup Key
        g_local = QGroupBox("Local Protected Cache & WhatsApp 64-Digit Encryption Key")
        fl_l = QGridLayout(g_local)
        self.ed_cache_dir = QLineEdit(self.cfg.get("local_cache_dir", ""))
        self.ed_cache_dir.setPlaceholderText("Blank = Fast local _local_cache next to EXE")
        btn_browse_cache = QPushButton("Browse...")
        btn_browse_cache.clicked.connect(self._browse_local_cache)
        btn_import_cfg = QPushButton("Import config.json...")
        btn_import_cfg.clicked.connect(self._import_config_json)

        self.ed_key_hex = QLineEdit(self.cfg.get("crypt15_key_hex", ""))
        self.ed_key_hex.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_key_hex.textChanged.connect(self._validate_key_indicator)
        btn_show_key = QPushButton("Show")
        btn_show_key.setCheckable(True)
        btn_show_key.toggled.connect(
            lambda chk: (
                self.ed_key_hex.setEchoMode(QLineEdit.EchoMode.Normal if chk else QLineEdit.EchoMode.Password),
                btn_show_key.setText("Hide" if chk else "Show"),
            )
        )
        self.key_valid_lbl = QLabel("")
        self._validate_key_indicator()

        fl_l.addWidget(QLabel("Local Cache (_state / _staging):"), 0, 0)
        fl_l.addWidget(self.ed_cache_dir, 0, 1)
        fl_l.addWidget(btn_browse_cache, 0, 2)
        fl_l.addWidget(btn_import_cfg, 0, 3)
        fl_l.addWidget(QLabel("64-Digit Backup Key:"), 1, 0)
        fl_l.addWidget(self.ed_key_hex, 1, 1)
        fl_l.addWidget(btn_show_key, 1, 2)
        fl_l.addWidget(self.key_valid_lbl, 1, 3)
        lay.addWidget(g_local)

        # 4. Sync Filters, DB Protection & Elevation
        g_opts = QGroupBox("Sync Filters, Anti-Corruption Database & Elevation")
        gl_o = QGridLayout(g_opts)
        self.chk_media = QCheckBox("Sync Media (Images, Videos, Documents, Audio)")
        self.chk_media.setChecked(bool(self.cfg.get("sync_media", True)))
        self.chk_dbs = QCheckBox("Sync Databases (msgstore.db.crypt15)")
        self.chk_dbs.setChecked(bool(self.cfg.get("sync_databases", True)))
        self.chk_wa = QCheckBox("Sync wa.db.crypt15 (Auto-resolve Contact Names)")
        self.chk_wa.setChecked(bool(self.cfg.get("sync_wa_db", True)))
        self.chk_keep_db = QCheckBox("Keep older Databases in _Database_Archive (never overwrite)")
        self.chk_keep_db.setChecked(bool(self.cfg.get("keep_db_archive", True)))
        self.chk_sent = QCheckBox("Include 'Sent' subfolder")
        self.chk_sent.setChecked(bool(self.cfg.get("include_sent_folder", True)))
        self.chk_stickers = QCheckBox("Skip WhatsApp Stickers (STK-* / .was)")
        self.chk_stickers.setChecked(bool(self.cfg.get("skip_stickers", False)))
        self.chk_refile = QCheckBox("Auto-refile _Pending_Next_Backup & renamed chats")
        self.chk_refile.setChecked(bool(self.cfg.get("auto_refile_pending", True)))
        self.chk_auto_sync = QCheckBox("Background Cloud Auto-Sync")
        self.chk_auto_sync.setChecked(bool(self.cfg.get("cloud_auto_sync", False)))
        self.chk_admin = QCheckBox("Always launch as Administrator (UAC)")
        self.chk_admin.setChecked(bool(self.cfg.get("always_admin", False)))

        gl_o.addWidget(self.chk_media, 0, 0)
        gl_o.addWidget(self.chk_dbs, 0, 1)
        gl_o.addWidget(self.chk_wa, 1, 0)
        gl_o.addWidget(self.chk_keep_db, 1, 1)
        gl_o.addWidget(self.chk_sent, 2, 0)
        gl_o.addWidget(self.chk_stickers, 2, 1)
        gl_o.addWidget(self.chk_refile, 3, 0)
        gl_o.addWidget(self.chk_auto_sync, 3, 1)
        gl_o.addWidget(self.chk_admin, 4, 0)

        spin_row = QHBoxLayout()
        spin_row.setSpacing(14)
        self.sp_interval = QSpinBox()
        self.sp_interval.setRange(1, 1440)
        self.sp_interval.setValue(int(self.cfg.get("cloud_sync_interval_minutes", 15) or 15))
        self.sp_interval.setMinimumHeight(32)

        self.sp_workers = QSpinBox()
        self.sp_workers.setRange(1, 16)
        self.sp_workers.setValue(int(self.cfg.get("cloud_workers", 6) or 6))
        self.sp_workers.setMinimumHeight(32)

        btn_heal = QPushButton("Verify & Heal Databases")
        btn_heal.clicked.connect(self._verify_and_heal_db)

        spin_row.addWidget(QLabel("Auto-Sync Interval (min):"))
        spin_row.addWidget(self.sp_interval)
        spin_row.addWidget(QLabel("Cloud Workers:"))
        spin_row.addWidget(self.sp_workers)
        spin_row.addStretch(1)
        spin_row.addWidget(btn_heal)
        gl_o.addLayout(spin_row, 5, 0, 1, 2)
        lay.addWidget(g_opts)

        # Save Row
        save_row = QHBoxLayout()
        save_row.addStretch(1)
        btn_save = QPushButton("Save Settings")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_settings_from_ui)
        save_row.addWidget(btn_save)
        lay.addLayout(save_row)
        lay.addStretch(1)

        scroll.setWidget(container)
        return scroll

    def _append_log(self, level: str, msg: str) -> None:
        colors = {"INFO": "#cbd5e1", "SUCCESS": "#34d399", "WARN": "#fbbf24", "ERROR": "#f87171"}
        color = colors.get(level, "#cbd5e1")
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_box.append(f"<span style='color:#64748b'>[{ts}]</span> <span style='color:{color}'>[{level}] {msg}</span>")

    def _validate_key_indicator(self) -> None:
        clean = re.sub(r"[^0-9a-fA-F]", "", self.ed_key_hex.text())
        if len(clean) == 64:
            self.key_valid_lbl.setText("Valid 64-hex")
            self.key_valid_lbl.setStyleSheet("color: #34d399; font-weight: 600;")
        elif not clean:
            self.key_valid_lbl.setText("Optional")
            self.key_valid_lbl.setStyleSheet("color: #94a3b8;")
        else:
            self.key_valid_lbl.setText(f"{len(clean)}/64 hex")
            self.key_valid_lbl.setStyleSheet("color: #f87171; font-weight: 600;")

    def _update_cloud_badge(self) -> None:
        client = build_gdrive_client(self.cfg)
        if client.is_authorized():
            self.cloud_badge.setText("Google Drive: Authorized")
            self.cloud_badge.setStyleSheet(
                "background-color: #064e3b; color: #34d399; border: 1px solid #10b981; border-radius: 14px; padding: 5px 14px; font-weight: 600;"
            )
            self.auth_status_lbl.setText("Authorized (token active)")
            self.auth_status_lbl.setStyleSheet("color: #34d399; font-weight: 600;")
        else:
            self.cloud_badge.setText("Google Drive: Not Connected")
            self.cloud_badge.setStyleSheet(
                "background-color: #1e293b; color: #fbbf24; border: 1px solid #f59e0b; border-radius: 14px; padding: 5px 14px; font-weight: 600;"
            )
            self.auth_status_lbl.setText("Not authorized")
            self.auth_status_lbl.setStyleSheet("color: #fbbf24; font-weight: 600;")

    def _refresh_dashboard_stats(self) -> None:
        db = get_protected_db(self.cfg)
        st = db.get_stats()
        self.card_files.set_value(f"{st['synced_files']:,}")
        self.card_chats.set_value(f"{st['chat_count']:,}")
        self.card_size.set_value(format_bytes(st["total_bytes"]))
        self.card_db.set_value(f"Healthy ({st['snapshot_count']} snaps)")

    def _apply_visible_columns(self) -> None:
        vis = set(self.cfg.get("visible_columns") or [c[0] for c in EXPLORER_COLUMNS[:6]])
        for idx, (key, _) in enumerate(EXPLORER_COLUMNS):
            self.file_table.setColumnHidden(idx, key not in vis)

    def _explorer_header_menu(self, pos) -> None:
        menu = QMenu(self)
        vis = set(self.cfg.get("visible_columns") or [c[0] for c in EXPLORER_COLUMNS[:6]])
        for idx, (key, label) in enumerate(EXPLORER_COLUMNS):
            act = QAction(label, menu)
            act.setCheckable(True)
            act.setChecked(not self.file_table.isColumnHidden(idx))
            act.toggled.connect(lambda checked, i=idx, k=key: self._toggle_column(i, k, checked))
            menu.addAction(act)
        menu.exec(self.file_table.horizontalHeader().mapToGlobal(pos))

    def _toggle_column(self, col_idx: int, key: str, checked: bool) -> None:
        self.file_table.setColumnHidden(col_idx, not checked)
        vis = [k for i, (k, _) in enumerate(EXPLORER_COLUMNS) if not self.file_table.isColumnHidden(i)]
        self.cfg["visible_columns"] = vis
        save_config(self.cfg)

    def _refresh_explorer(self) -> None:
        self._all_chats = get_explorer_chats(self.cfg)
        self._filter_chat_list()
        self._populate_explorer_table()

    def _filter_chat_list(self) -> None:
        q = self.chat_filter.text().strip().lower()
        self.chat_list.blockSignals(True)
        self.chat_list.clear()
        total_cnt = sum(c for _, c in getattr(self, "_all_chats", []))
        all_item = QListWidgetItem(f"All Chats ({total_cnt})")
        all_item.setData(Qt.ItemDataRole.UserRole, "__ALL__")
        self.chat_list.addItem(all_item)
        for name, cnt in getattr(self, "_all_chats", []):
            if q and q not in name.lower():
                continue
            it = QListWidgetItem(f"{name} ({cnt})")
            it.setData(Qt.ItemDataRole.UserRole, name)
            self.chat_list.addItem(it)
        self.chat_list.setCurrentRow(0)
        self.chat_list.blockSignals(False)

    def _populate_explorer_table(self) -> None:
        cur_item = self.chat_list.currentItem()
        chat_sel = cur_item.data(Qt.ItemDataRole.UserRole) if cur_item else "__ALL__"
        search = self.global_search.text().strip()
        rows = get_explorer_files(self.cfg, chat_name=chat_sel, search_text=search)

        self.file_table.setSortingEnabled(False)
        self.file_table.setRowCount(len(rows))
        for r_idx, row in enumerate(rows):
            dims = f"{row.get('width', 0)}x{row.get('height', 0)}" if row.get("width") and row.get("height") else ""
            values = [
                (row.get("file_name", ""), row.get("file_name", "").lower()),
                (row.get("chat_name", ""), row.get("chat_name", "").lower()),
                (row.get("category", ""), row.get("category", "").lower()),
                (row.get("date_time", ""), int(row.get("timestamp_ms") or 0)),
                (row.get("month", ""), row.get("month", "")),
                (format_bytes(int(row.get("size_bytes") or 0)), int(row.get("size_bytes") or 0)),
                (row.get("direction", ""), row.get("direction", "").lower()),
                (row.get("sender_jid", ""), row.get("sender_jid", "").lower()),
                (row.get("mime_type", ""), row.get("mime_type", "").lower()),
                (row.get("caption", ""), row.get("caption", "").lower()),
                (row.get("message_id", ""), row.get("message_id", "")),
                (str(row.get("duration_sec") or ""), int(row.get("duration_sec") or 0)),
                (dims, dims),
                (row.get("drive_file_id", ""), row.get("drive_file_id", "")),
            ]
            for c_idx, (txt, skey) in enumerate(values):
                item = SortableTableItem(str(txt), skey)
                if c_idx == 0:
                    item.setData(Qt.ItemDataRole.UserRole, row)
                self.file_table.setItem(r_idx, c_idx, item)
        self.file_table.setSortingEnabled(True)

    def _get_selected_row_data(self) -> Optional[Dict[str, Any]]:
        r = self.file_table.currentRow()
        if r < 0:
            return None
        it = self.file_table.item(r, 0)
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def _open_explorer_row_default(self, row_idx: int, col_idx: int) -> None:
        it = self.file_table.item(row_idx, 0)
        data = it.data(Qt.ItemDataRole.UserRole) if it else None
        if not data:
            return
        url = data.get("drive_web_link") or drive_file_web_url(data.get("drive_file_id", ""))
        if url:
            webbrowser.open(url)
        elif data.get("local_path") and os.path.exists(data["local_path"]):
            os.startfile(data["local_path"]) if os.name == "nt" else webbrowser.open(f"file://{data['local_path']}")

    def _explorer_row_menu(self, pos) -> None:
        data = self._get_selected_row_data()
        if not data:
            return
        menu = QMenu(self)
        act_open_drive = menu.addAction("Open in Google Drive")
        act_dl_open = menu.addAction("Download & Open Locally")
        act_copy_link = menu.addAction("Copy Google Drive Link")
        chosen = menu.exec(self.file_table.viewport().mapToGlobal(pos))
        url = data.get("drive_web_link") or drive_file_web_url(data.get("drive_file_id", ""))
        if chosen == act_open_drive and url:
            webbrowser.open(url)
        elif chosen == act_copy_link and url:
            QApplication.clipboard().setText(url)
            self.logger.info("Copied Google Drive link to clipboard.")
        elif chosen == act_dl_open and data.get("drive_file_id"):
            self.preview_worker = DownloadPreviewWorker(self.cfg, data["drive_file_id"], data.get("file_name", "file"), self)
            self.preview_worker.finished_ok.connect(
                lambda p: os.startfile(p) if os.name == "nt" else webbrowser.open(f"file://{p}")
            )
            self.preview_worker.failed.connect(lambda err: QMessageBox.warning(self, "Download Failed", err))
            self.preview_worker.start()

    def _export_csv(self) -> None:
        out_path, _ = QFileDialog.getSaveFileName(self, "Export Vault Explorer CSV", "whatsapp_vault_export.csv", "CSV Files (*.csv)")
        if not out_path:
            return
        rows = get_explorer_files(self.cfg)
        with open(out_path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([lbl for _, lbl in EXPLORER_COLUMNS])
            for r in rows:
                dims = f"{r.get('width', 0)}x{r.get('height', 0)}" if r.get("width") and r.get("height") else ""
                writer.writerow([
                    r.get("file_name", ""), r.get("chat_name", ""), r.get("category", ""),
                    r.get("date_time", ""), r.get("month", ""), r.get("size_bytes", 0),
                    r.get("direction", ""), r.get("sender_jid", ""), r.get("mime_type", ""),
                    r.get("caption", ""), r.get("message_id", ""), r.get("duration_sec", 0),
                    dims, r.get("drive_file_id", ""),
                ])
        self.logger.success(f"Exported {len(rows)} rows to {out_path}")

    def _refresh_contacts(self) -> None:
        q = self.contact_search.text().strip().lower()
        db = get_protected_db(self.cfg)
        rows = db.query_all("SELECT jid, display_name, lid, source FROM contacts_lid ORDER BY display_name COLLATE NOCASE ASC")
        filtered = [r for r in rows if not q or q in f"{r['jid']} {r['display_name']} {r['lid']}".lower()]
        self.contacts_table.setSortingEnabled(False)
        self.contacts_table.setRowCount(len(filtered))
        for i, r in enumerate(filtered):
            it_jid = QTableWidgetItem(r["jid"])
            it_jid.setFlags(it_jid.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_name = QTableWidgetItem(r["display_name"])
            it_lid = QTableWidgetItem(r["lid"])
            it_lid.setFlags(it_lid.flags() & ~Qt.ItemFlag.ItemIsEditable)
            it_src = QTableWidgetItem(r["source"])
            it_src.setFlags(it_src.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.contacts_table.setItem(i, 0, it_jid)
            self.contacts_table.setItem(i, 1, it_name)
            self.contacts_table.setItem(i, 2, it_lid)
            self.contacts_table.setItem(i, 3, it_src)
        self.contacts_table.setSortingEnabled(True)

    def _save_contact_overrides(self) -> None:
        cmap = dict(self.cfg.get("contacts_map") or {})
        db = get_protected_db(self.cfg)
        for i in range(self.contacts_table.rowCount()):
            jid = self.contacts_table.item(i, 0).text().strip()
            name = self.contacts_table.item(i, 1).text().strip()
            if jid and name:
                cmap[jid] = name
                db.upsert_contact_lid({"jid": jid, "display_name": name, "phone": jid.split("@")[0], "lid": "", "source": "override"})
        self.cfg["contacts_map"] = cmap
        save_config(self.cfg)
        self.logger.success("Saved contact & LID name overrides.")

    def _import_client_secret_json(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Import Google Cloud client_secret.json", "", "JSON Files (*.json)")
        if not p:
            return
        try:
            cid, csec = load_client_secrets_json(p)
            self.ed_client_id.setText(cid)
            self.ed_client_secret.setText(csec)
            self.logger.success("Imported Google Cloud OAuth Client ID and Secret.")
        except Exception as exc:
            QMessageBox.warning(self, "Invalid JSON", str(exc))

    def _import_config_json(self) -> None:
        p, _ = QFileDialog.getOpenFileName(self, "Import Existing config.json", "", "JSON Files (*.json)")
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                self.cfg.update(loaded)
                save_config(self.cfg)
                self.ed_key_hex.setText(self.cfg.get("crypt15_key_hex", ""))
                self.ed_cache_dir.setText(self.cfg.get("local_cache_dir", ""))
                self.logger.success("Imported config.json settings.")
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", str(exc))

    def _browse_local_cache(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Select Local Cache Directory")
        if d:
            self.ed_cache_dir.setText(d)

    def _browse_drive_folder(self, which: str) -> None:
        self._save_settings_from_ui(silent=True)
        client = build_gdrive_client(self.cfg)
        if not client.is_authorized():
            QMessageBox.information(self, "Authorize First", "Please authorize Google Drive before browsing Drive folders.")
            return
        dlg = DriveFolderPickerDialog(self.cfg, "Select FolderSync Source Folder" if which == "source" else "Select Organized Vault Root", self)
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_id:
            if which == "source":
                self.ed_src_folder.setText(dlg.selected_id)
                self.cfg["gdrive_source_folder_name"] = dlg.selected_name
            else:
                self.ed_vault_folder.setText(dlg.selected_id)
                self.cfg["gdrive_vault_folder_name"] = dlg.selected_name

    def _authorize_gdrive(self) -> None:
        self._save_settings_from_ui(silent=True)
        if not self.cfg.get("gdrive_client_id"):
            QMessageBox.warning(self, "Missing Client ID", "Please enter your OAuth Client ID or import client_secret.json first.")
            return
        self.btn_authorize.setEnabled(False)
        self.auth_status_lbl.setText("Waiting for browser authorization...")
        self.auth_worker = AuthorizeWorker(self.cfg, self)
        self.auth_worker.finished_ok.connect(self._on_auth_ok)
        self.auth_worker.failed.connect(self._on_auth_fail)
        self.auth_worker.start()

    def _on_auth_ok(self, about: Dict[str, Any]) -> None:
        self.btn_authorize.setEnabled(True)
        user = about.get("user") or {}
        email = user.get("emailAddress") or user.get("displayName") or "Connected"
        self.cloud_badge.setText(f"Google Drive: {email}")
        self.cloud_badge.setStyleSheet(
            "background-color: #064e3b; color: #34d399; border: 1px solid #10b981; border-radius: 14px; padding: 5px 14px; font-weight: 600;"
        )
        self.auth_status_lbl.setText(f"Connected as {email}")
        self.auth_status_lbl.setStyleSheet("color: #34d399; font-weight: 600;")
        self.logger.success(f"Authorized Google Drive account: {email}")

    def _on_auth_fail(self, err: str) -> None:
        self.btn_authorize.setEnabled(True)
        self.auth_status_lbl.setText("Authorization failed")
        self.auth_status_lbl.setStyleSheet("color: #f87171; font-weight: 600;")
        QMessageBox.warning(self, "Google Drive Authorization Failed", err)

    def _disconnect_gdrive(self) -> None:
        build_gdrive_client(self.cfg).disconnect()
        self._update_cloud_badge()
        self.logger.info("Disconnected Google Drive account token.")

    def _verify_and_heal_db(self) -> None:
        db = get_protected_db(self.cfg)
        res = db.verify_and_heal()
        self._refresh_dashboard_stats()
        QMessageBox.information(self, "Database Integrity Check", res.get("detail", "Complete"))

    def _save_settings_from_ui(self, silent: bool = False) -> None:
        self.cfg["gdrive_client_id"] = self.ed_client_id.text().strip()
        self.cfg["gdrive_client_secret"] = self.ed_client_secret.text().strip()
        self.cfg["gdrive_source_folder_id"] = parse_drive_folder_id(self.ed_src_folder.text())
        self.cfg["gdrive_vault_folder_id"] = parse_drive_folder_id(self.ed_vault_folder.text())
        self.cfg["local_cache_dir"] = self.ed_cache_dir.text().strip()
        self.cfg["crypt15_key_hex"] = self.ed_key_hex.text().strip()
        self.cfg["sync_media"] = self.chk_media.isChecked()
        self.cfg["sync_databases"] = self.chk_dbs.isChecked()
        self.cfg["sync_wa_db"] = self.chk_wa.isChecked()
        self.cfg["keep_db_archive"] = self.chk_keep_db.isChecked()
        self.cfg["include_sent_folder"] = self.chk_sent.isChecked()
        self.cfg["skip_stickers"] = self.chk_stickers.isChecked()
        self.cfg["auto_refile_pending"] = self.chk_refile.isChecked()
        self.cfg["cloud_auto_sync"] = self.chk_auto_sync.isChecked()
        self.cfg["always_admin"] = self.chk_admin.isChecked()
        self.cfg["cloud_sync_interval_minutes"] = self.sp_interval.value()
        self.cfg["cloud_workers"] = self.sp_workers.value()
        save_config(self.cfg)
        self.cloud_watcher.configure(bool(self.cfg["cloud_auto_sync"]), int(self.cfg["cloud_sync_interval_minutes"]))
        if not silent:
            self.logger.success("Saved settings to config.json.")

    def _start_sync(self) -> None:
        if self.sync_worker and self.sync_worker.isRunning():
            return
        self._save_settings_from_ui(silent=True)
        self.stop_event.clear()
        self.btn_sync.setEnabled(False)
        self.btn_refile.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.progress_bar.setValue(0)
        self.eta_label.setText("ETA: calculating...")
        self.sync_worker = SyncWorker(self.cfg, self.logger, self.stop_event, self)
        self.sync_worker.progress.connect(self._on_sync_progress)
        self.sync_worker.finished_ok.connect(self._on_sync_done)
        self.sync_worker.failed.connect(self._on_sync_fail)
        self.sync_worker.start()

    def _on_sync_progress(self, done: int, total: int, msg: str, eta_sec: float) -> None:
        pct = int((done / max(1, total)) * 100)
        self.progress_bar.setValue(pct)
        self.eta_label.setText(f"ETA: {format_eta(eta_sec)}")
        self.status_lbl.setText(msg)

    def _on_sync_done(self, res: Dict[str, Any]) -> None:
        self.btn_sync.setEnabled(True)
        self.btn_refile.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.progress_bar.setValue(100)
        self.eta_label.setText("ETA: Done")
        self.status_lbl.setText(
            f"Sync complete — copied: {res.get('copied', 0)}, skipped: {res.get('skipped', 0)}, errors: {res.get('errors', 0)}"
        )
        self.logger.success(self.status_lbl.text())
        self._refresh_dashboard_stats()
        self._refresh_explorer()
        self._refresh_contacts()

    def _on_sync_fail(self, err: str) -> None:
        self.btn_sync.setEnabled(True)
        self.btn_refile.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.eta_label.setText("ETA: --")
        self.status_lbl.setText(f"Sync failed: {err}")
        self.logger.error(err)

    def _start_recategorize(self) -> None:
        if self.recat_worker and self.recat_worker.isRunning():
            return
        self._save_settings_from_ui(silent=True)
        self.stop_event.clear()
        self.btn_refile.setEnabled(False)
        self.recat_worker = RecategorizeWorker(self.cfg, self.logger, self.stop_event, self)
        self.recat_worker.finished_ok.connect(
            lambda m: (
                self.btn_refile.setEnabled(True),
                self.logger.success(f"Refile complete: {m} files moved server-side."),
                self._refresh_explorer(),
            )
        )
        self.recat_worker.failed.connect(lambda e: (self.btn_refile.setEnabled(True), self.logger.error(e)))
        self.recat_worker.start()

    def closeEvent(self, event) -> None:
        self.stop_event.set()
        self.logger.close()
        super().closeEvent(event)

    def _stop_sync(self) -> None:
        self.stop_event.set()
        self.logger.warn("Stop requested — finishing active cloud call...")


def run_self_test(log_path: str, screenshot_path: str = "") -> int:
    lines: List[str] = []
    try:
        # 1. PKCE & URL Parser & Client Secrets
        v, c = generate_pkce_pair()
        assert len(v) >= 43 and len(c) >= 43 and v != c, "PKCE generation failed"
        assert parse_drive_folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz") == "1AbCdEfGhIjKlMnOpQrStUvWxYz"
        with tempfile.TemporaryDirectory() as tmp:
            sec_json = os.path.join(tmp, "client_secret.json")
            with open(sec_json, "w", encoding="utf-8") as f:
                json.dump({"installed": {"client_id": "test-cid-123", "client_secret": "test-sec-456"}}, f)
            cid, csec = load_client_secrets_json(sec_json)
            assert cid == "test-cid-123" and csec == "test-sec-456"

            # 2. ProtectedDatabase + Zero-Data-Loss Corruption Healing
            db = ProtectedDatabase(os.path.join(tmp, "_state"))
            db.upsert_synced_file(
                {
                    "file_key": "drive:file123",
                    "rel_path": "Family/Images/2026-12/IMG-20261230-WA0001.jpg",
                    "file_name": "IMG-20261230-WA0001.jpg",
                    "chat_id": "919999999999@s.whatsapp.net",
                    "chat_name": "Family",
                    "category": "Images",
                    "month": "2026-12",
                    "timestamp_ms": 1798599000000,
                    "date_time": "2026-12-30 08:10:00",
                    "size_bytes": 245760,
                    "direction": "Received",
                    "drive_file_id": "file123",
                    "drive_md5": "abc123md5",
                    "drive_web_link": drive_file_web_url("file123"),
                    "drive_parent_id": "parent999",
                }
            )
            db.create_verified_snapshot()
            # Deliberately corrupt SQLite header and verify automatic zero-data-loss heal
            with open(db.db_path, "wb") as cf:
                cf.write(b"CORRUPTED_HEADER_BYTES" * 64)
            heal_res = db.verify_and_heal()
            assert heal_res["healthy"] and heal_res["healed"], f"DB heal failed: {heal_res}"
            rows = db.query_all("SELECT * FROM synced_files")
            assert len(rows) == 1 and rows[0]["drive_file_id"] == "file123", "Data lost after heal"
            lines.append(f"DB_GUARD_HEAL_OK: {heal_res['detail']}")

            # 3. Offscreen Qt GUI + 4 Tabs + SpinBox anti-cutoff + Optional Screenshot
            cfg = dict(DEFAULT_CONFIG)
            cfg["local_cache_dir"] = tmp
            app = QApplication.instance() or QApplication([])
            app.setStyleSheet(DARK_QSS)
            win = MainWindow(cfg=cfg, self_test_mode=True)
            tab_names = [win.tabs.tabText(i) for i in range(win.tabs.count())]
            assert len(tab_names) == 4, f"Expected 4 tabs, got {tab_names}"
            assert win.sp_interval.minimumHeight() >= 30 and win.sp_workers.minimumHeight() >= 30
            win.show()
            app.processEvents()
            if screenshot_path:
                os.makedirs(os.path.dirname(os.path.abspath(screenshot_path)), exist_ok=True)
                win.grab().save(screenshot_path)
                lines.append(f"SCREENSHOT_SAVED: {screenshot_path}")
            win.close()
            win.logger.close()

        lines.append(f"APP_VERSION: {APP_VERSION}")
        lines.append(f"TABS: {tab_names}")
        lines.append("SELF_TEST_PASS")
        if log_path:
            os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
            with open(log_path, "w", encoding="utf-8") as lf:
                lf.write("\n".join(lines) + "\n")
        print("\n".join(lines))
        return 0
    except Exception as exc:
        err_msg = f"SELF_TEST_FAIL: {exc}"
        if log_path:
            os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
            with open(log_path, "w", encoding="utf-8") as lf:
                lf.write(err_msg + "\n")
        print(err_msg, file=sys.stderr)
        return 1


def main() -> int:
    if "--self-test" in sys.argv:
        idx = sys.argv.index("--self-test")
        log_path = sys.argv[idx + 1] if idx + 1 < len(sys.argv) and not sys.argv[idx + 1].startswith("--") else "self_test_v300.log"
        shot_path = ""
        if "--screenshot" in sys.argv:
            sidx = sys.argv.index("--screenshot")
            if sidx + 1 < len(sys.argv):
                shot_path = sys.argv[sidx + 1]
        return run_self_test(log_path, shot_path)

    cfg = load_config()
    if maybe_relaunch_as_admin(cfg):
        return 0

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setStyleSheet(DARK_QSS)
    icon_p = get_resource_icon_path()
    if icon_p:
        app.setWindowIcon(QIcon(icon_p))

    win = MainWindow(cfg=cfg)
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
