import sys
import json
import re
import os
import subprocess
import platform
import time
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
from collections import defaultdict

from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QListWidget, QListWidgetItem, QLineEdit, QLabel,
    QInputDialog, QMessageBox, QScrollArea, QFrame, QSplitter,
    QDialog, QFormLayout, QDialogButtonBox, QTextEdit, QCheckBox,
    QComboBox, QMenu, QSystemTrayIcon
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QGuiApplication, QAction, QShortcut, QKeySequence


DATA_FILE = "commands.json"
LOG_FILE = "command_hub.log"

# ---------------- LOGGING SETUP ----------------
def setup_logging():
    logger = logging.getLogger("CommandHub")
    logger.setLevel(logging.DEBUG)

    # Prevent duplicate handlers on reload
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        '%(asctime)s | %(levelname)-7s | %(name)s | %(filename)s:%(lineno)d %(funcName)s() | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # File handler - rotating 2MB x 5 files
    try:
        fh = RotatingFileHandler(LOG_FILE, maxBytes=2*1024*1024, backupCount=5, encoding='utf-8')
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(formatter)
        logger.addHandler(fh)
    except Exception as e:
        print(f"Failed to setup file logger: {e}")

    # Console handler
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(logging.INFO)
    ch.setFormatter(formatter)
    logger.addHandler(ch)

    logger.info("="*60)
    logger.info("Command Hub started")
    logger.info(f"Platform: {platform.system()} {platform.release()} | Python: {platform.python_version()}")
    logger.info(f"Data file: {os.path.abspath(DATA_FILE)} | Log file: {os.path.abspath(LOG_FILE)}")
    return logger

logger = setup_logging()

# ---------------- Helpers ----------------
def extract_placeholders(text):
    """Find <var>, {{var}} patterns"""
    patterns = []
    patterns += re.findall(r"<([^<>\n{}]+)>", text)
    patterns += re.findall(r"\{\{([^}{]+)\}\}", text)
    seen = set()
    uniq = []
    for p in patterns:
        p = p.strip()
        if p and p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


class VariableFillDialog(QDialog):
    def __init__(self, command_text, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Fill Variables")
        self.setMinimumWidth(480)
        self.placeholders = extract_placeholders(command_text)
        self.original = command_text
        self.inputs = {}
        logger.debug(f"VariableFillDialog opened for command: {command_text} | Placeholders: {self.placeholders}")

        layout = QVBoxLayout(self)
        info = QLabel(f"Command has <b>{len(self.placeholders)}</b> variable(s):<br><code>{command_text}</code>")
        info.setWordWrap(True)
        info.setTextFormat(Qt.TextFormat.RichText)
        layout.addWidget(info)

        form = QFormLayout()
        for ph in self.placeholders:
            le = QLineEdit()
            le.setPlaceholderText(f"Enter value for {ph}")
            self.inputs[ph] = le
            form.addRow(f"{ph}:", le)
        layout.addLayout(form)

        self.preview = QLabel()
        self.preview.setObjectName("commandText")
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet("padding:8px; background:#0e121a; border-radius:6px; border:1px solid #1e2736;")
        layout.addWidget(QLabel("Preview:"))
        layout.addWidget(self.preview)

        for le in self.inputs.values():
            le.textChanged.connect(self.update_preview)
        self.update_preview()

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def update_preview(self):
        result = self.original
        for ph, le in self.inputs.items():
            val = le.text() if le.text() else f"<{ph}>"
            result = result.replace(f"<{ph}>", val).replace(f"{{{{{ph}}}}}", val)
        self.preview.setText(result)
        self.final_command = result

    def get_final(self):
        return getattr(self, 'final_command', self.original)


class CommandEditDialog(QDialog):
    def __init__(self, parent=None, existing=None):
        super().__init__(parent)
        self.setWindowTitle("Edit Command" if existing else "New Command")
        self.setMinimumSize(520, 420)
        
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_edit = QLineEdit()
        self.command_edit = QTextEdit()
        self.command_edit.setPlaceholderText("e.g. ssh <user>@<ip> -p <port>")
        self.command_edit.setMinimumHeight(90)
        self.desc_edit = QLineEdit()
        self.desc_edit.setPlaceholderText("What does this do? (optional)")
        self.tags_edit = QLineEdit()
        self.tags_edit.setPlaceholderText("Tags comma separated, e.g. docker, prod, network")
        self.fav_check = QCheckBox("Mark as Favorite ★")

        if existing:
            self.name_edit.setText(existing.get("name",""))
            self.command_edit.setPlainText(existing.get("command",""))
            self.desc_edit.setText(existing.get("description",""))
            self.tags_edit.setText(", ".join(existing.get("tags",[])))
            self.fav_check.setChecked(existing.get("favorite", False))

        form.addRow("Name:", self.name_edit)
        form.addRow("Command:", self.command_edit)
        form.addRow("Description:", self.desc_edit)
        form.addRow("Tags:", self.tags_edit)
        form.addRow("", self.fav_check)

        layout.addLayout(form)
        
        hint = QLabel("Tip: Use <var> for variables. Example: <ip> , <user>, <port> – app will ask for values when copying.")
        hint.setWordWrap(True)
        hint.setObjectName("hintLabel")
        layout.addWidget(hint)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)


    def get_data(self):
        tags = [t.strip() for t in self.tags_edit.text().split(",") if t.strip()]
        return {
            "name": self.name_edit.text().strip(),
            "command": self.command_edit.toPlainText().strip(),
            "description": self.desc_edit.text().strip(),
            "tags": tags,
            "favorite": self.fav_check.isChecked(),
        }


class LogViewerDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Logs - command_hub.log")
        self.setMinimumSize(800, 500)
        layout = QVBoxLayout(self)
        
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setStyleSheet("font-family: Consolas; font-size: 11px; background: #0a0e14; color: #c9d1d9;")
        layout.addWidget(self.text_edit)

        btn_row = QHBoxLayout()
        refresh_btn = QPushButton("Refresh")
        refresh_btn.clicked.connect(self.load_logs)
        clear_btn = QPushButton("Clear Log File")
        clear_btn.clicked.connect(self.clear_logs)
        open_folder_btn = QPushButton("Open Log Folder")
        open_folder_btn.clicked.connect(self.open_folder)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)

        btn_row.addWidget(refresh_btn)
        btn_row.addWidget(clear_btn)
        btn_row.addWidget(open_folder_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self.load_logs()

    def load_logs(self):
        try:
            if os.path.exists(LOG_FILE):
                with open(LOG_FILE, "r", encoding="utf-8", errors="ignore") as f:
                    # last 500 lines for performance
                    lines = f.readlines()[-800:]
                    self.text_edit.setPlainText("".join(lines))
                    self.text_edit.verticalScrollBar().setValue(self.text_edit.verticalScrollBar().maximum())
            else:
                self.text_edit.setPlainText("Log file not found yet.")
        except Exception as e:
            self.text_edit.setPlainText(f"Failed to load log: {e}")
            logger.exception("Failed to load logs in viewer")

    def clear_logs(self):
        if QMessageBox.question(self, "Clear Logs", "Clear log file? This cannot be undone.") == QMessageBox.StandardButton.Yes:
            try:
                open(LOG_FILE, "w").close()
                logger.info("Log file cleared by user")
                self.load_logs()
            except Exception as e:
                QMessageBox.warning(self, "Failed", str(e))

    def open_folder(self):
        folder = os.path.dirname(os.path.abspath(LOG_FILE)) or "."
        try:
            if platform.system() == "Windows":
                os.startfile(folder)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            QMessageBox.information(self, "Log Folder", f"Logs at: {os.path.abspath(LOG_FILE)}\nError opening folder: {e}")


class CommandHub(QWidget):
    def __init__(self):
        super().__init__()
        logger.info("Initializing CommandHub UI")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint)
        self.setWindowOpacity(0.97)
        self.setGeometry(100, 80, 1280, 780)
        self.setMinimumSize(1024, 600)

        self.data = {}
        self.current_category = None
        self.old_pos = None
        self.favorites_only = False
        self.always_on_top = False
        self.tray_icon = None

        self.init_ui()
        self.load_data()
        self.init_tray()
        self.init_shortcuts()
        logger.info("UI Initialized successfully")

    # ---------------- UI ----------------
    def init_ui(self):
        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(8)

        # TOP BAR
        top_bar = QHBoxLayout()
        self.title = QLabel("Command Hub")
        self.title.setStyleSheet("font-size: 15px; font-weight: bold; color: #00ffff; background: transparent;")
        
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setFixedSize(32, 32)
        self.pin_btn.setCheckable(True)
        self.pin_btn.setToolTip("Always on top")
        self.pin_btn.clicked.connect(self.toggle_always_on_top)

        self.log_btn = QPushButton("📄")
        self.log_btn.setFixedSize(32, 32)
        self.log_btn.setToolTip("View Logs")
        self.log_btn.clicked.connect(self.show_logs)

        self.min_btn = QPushButton("—")
        self.min_btn.setFixedSize(32, 32)
        self.min_btn.clicked.connect(self.showMinimized)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(32, 32)
        self.close_btn.clicked.connect(self.close_to_tray)

        top_bar.addWidget(self.title)
        top_bar.addStretch()
        top_bar.addWidget(self.log_btn)
        top_bar.addWidget(self.pin_btn)
        top_bar.addWidget(self.min_btn)
        top_bar.addWidget(self.close_btn)

        # CONTENT SPLITTER
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)

        # LEFT PANEL
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        left_layout.setContentsMargins(0,0,0,0)
        left_layout.setSpacing(8)

        left_header = QHBoxLayout()
        left_header.addWidget(QLabel("Categories"))
        self.cat_count = QLabel("0")
        self.cat_count.setObjectName("countLabel")
        left_header.addStretch()
        left_header.addWidget(self.cat_count)

        # --- FIX: Category list to avoid double rectangle ---
        self.category_list = QListWidget()
        self.category_list.setObjectName("categoryList") # for specific styling
        self.category_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.category_list.customContextMenuRequested.connect(self.show_category_menu)
        self.category_list.clicked.connect(self.on_category_selected)
        # Prevent focus dotted rectangle (part of double box issue)
        self.category_list.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        # --- END FIX ---

        left_btns = QHBoxLayout()
        self.add_category_btn = QPushButton("+ Category")
        self.add_category_btn.clicked.connect(self.add_category)
        left_btns.addWidget(self.add_category_btn)

        io_layout = QHBoxLayout()
        self.import_btn = QPushButton("Import")
        self.import_btn.clicked.connect(self.import_data)
        self.export_btn = QPushButton("Export MD")
        self.export_btn.clicked.connect(self.export_markdown)
        io_layout.addWidget(self.import_btn)
        io_layout.addWidget(self.export_btn)

        left_layout.addLayout(left_header)
        left_layout.addWidget(self.category_list, 1)
        left_layout.addLayout(left_btns)
        left_layout.addLayout(io_layout)

        # RIGHT PANEL
        right_widget = QWidget()
        right_layout = QVBoxLayout(right_widget)
        right_layout.setContentsMargins(0,0,0,0)
        right_layout.setSpacing(8)

        # Search + filters row - NOW WITH SCOPE
        search_row = QHBoxLayout()
        self.search_bar = QLineEdit()
        self.search_bar.setPlaceholderText("🔍 Search across...  (Ctrl+F) - try: docker, ssh, ls")
        self.search_bar.textChanged.connect(self.filter_commands)
        
        # NEW: Scope selector for global vs current
        self.search_scope_combo = QComboBox()
        self.search_scope_combo.addItems(["Current Category", "All Categories"])
        self.search_scope_combo.setFixedWidth(145)
        self.search_scope_combo.setToolTip("Search in current category only, or across ALL categories")
        self.search_scope_combo.currentIndexChanged.connect(self.on_scope_changed)

        self.fav_filter_btn = QPushButton("★ Fav")
        self.fav_filter_btn.setCheckable(True)
        self.fav_filter_btn.setFixedWidth(60)
        self.fav_filter_btn.clicked.connect(self.toggle_fav_filter)

        self.tag_filter = QComboBox()
        self.tag_filter.setMinimumWidth(110)
        self.tag_filter.addItem("All Tags")
        self.tag_filter.currentIndexChanged.connect(self.filter_commands)

        self.sort_combo = QComboBox()
        self.sort_combo.addItems(["Name A-Z", "Most Used", "Recently Used", "Newest"])
        self.sort_combo.setFixedWidth(125)
        self.sort_combo.currentIndexChanged.connect(self.filter_commands)

        search_row.addWidget(self.search_bar, 1)
        search_row.addWidget(self.search_scope_combo)
        search_row.addWidget(self.fav_filter_btn)
        search_row.addWidget(self.tag_filter)
        search_row.addWidget(self.sort_combo)

        # Scroll Area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setObjectName("commandScroll")

        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("scrollContent")
        self.commands_container = QVBoxLayout(self.scroll_content)
        self.commands_container.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.commands_container.setSpacing(10)
        self.commands_container.setContentsMargins(6, 6, 10, 6)

        self.scroll.setWidget(self.scroll_content)

        bottom_row = QHBoxLayout()
        self.add_command_btn = QPushButton("＋  New Command  (Ctrl+N)")
        self.add_command_btn.setObjectName("primaryButton")
        self.add_command_btn.clicked.connect(self.add_command)

        self.count_label = QLabel("0 commands")
        self.count_label.setObjectName("countLabel")
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("statusLabel")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        bottom_row.addWidget(self.add_command_btn)
        bottom_row.addStretch()
        bottom_row.addWidget(self.count_label)
        bottom_row.addWidget(self.status_label)

        right_layout.addLayout(search_row)
        right_layout.addWidget(self.scroll, 1)
        right_layout.addLayout(bottom_row)

        splitter.addWidget(left_widget)
        splitter.addWidget(right_widget)
        splitter.setSizes([280, 920])

        main_layout.addLayout(top_bar)
        main_layout.addWidget(splitter, 1)

        self.setLayout(main_layout)

    def init_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            logger.warning("System tray not available")
            return
        try:
            self.tray_icon = QSystemTrayIcon(self)
            self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))
            self.tray_icon.setToolTip("Command Hub V3")
            
            tray_menu = QMenu()
            show_action = QAction("Show", self)
            show_action.triggered.connect(self.show_from_tray)
            log_action = QAction("View Logs", self)
            log_action.triggered.connect(self.show_logs)
            quit_action = QAction("Quit", self)
            quit_action.triggered.connect(QApplication.instance().quit)
            tray_menu.addAction(show_action)
            tray_menu.addAction(log_action)
            tray_menu.addSeparator()
            tray_menu.addAction(quit_action)

            self.tray_icon.setContextMenu(tray_menu)
            self.tray_icon.activated.connect(self.on_tray_activated)
            self.tray_icon.show()
            logger.info("System tray initialized")
        except Exception as e:
            logger.exception(f"Failed to init tray: {e}")

    def init_shortcuts(self):
        QShortcut(QKeySequence("Ctrl+F"), self, activated=lambda: self.search_bar.setFocus())
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self.add_command)
        QShortcut(QKeySequence("Escape"), self, activated=lambda: self.search_bar.clear())
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.close_to_tray)
        QShortcut(QKeySequence("Ctrl+L"), self, activated=self.show_logs)
        logger.debug("Shortcuts initialized")

    # ---------------- WINDOW BEHAVIOR ----------------
    def toggle_always_on_top(self):
        try:
            self.always_on_top = self.pin_btn.isChecked()
            flags = self.windowFlags()
            if self.always_on_top:
                self.setWindowFlags(flags | Qt.WindowType.WindowStaysOnTopHint)
                self.pin_btn.setStyleSheet("background: #00ffff; color: black;")
                logger.info("Always on top ENABLED")
            else:
                self.setWindowFlags(flags & ~Qt.WindowType.WindowStaysOnTopHint)
                self.pin_btn.setStyleSheet("")
                logger.info("Always on top DISABLED")
            self.show()
        except Exception as e:
            logger.exception(f"toggle_always_on_top failed: {e}")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if self.old_pos and event.buttons() == Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self.old_pos
            self.move(self.x() + delta.x(), self.y() + delta.y())
            self.old_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        self.old_pos = None

    def close_to_tray(self):
        try:
            if self.tray_icon and self.tray_icon.isVisible():
                self.hide()
                self.tray_icon.showMessage("Command Hub", "Minimized to tray. Click to restore.",
                                           QSystemTrayIcon.MessageIcon.Information, 2000)
                logger.info("Minimized to tray")
            else:
                logger.info("Closing application (no tray)")
                self.close()
        except Exception as e:
            logger.exception(f"close_to_tray error: {e}")
            self.close()

    def show_from_tray(self):
        self.show()
        self.activateWindow()
        logger.info("Restored from tray")

    def on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_from_tray()

    def closeEvent(self, event):
        if self.tray_icon and self.tray_icon.isVisible():
            event.ignore()
            self.close_to_tray()
        else:
            logger.info("Application closing")
            event.accept()

    def show_logs(self):
        logger.info("Log viewer opened")
        dlg = LogViewerDialog(self)
        dlg.exec()

    def on_scope_changed(self):
        scope = self.search_scope_combo.currentText()
        logger.info(f"Search scope changed to: {scope}")
        if scope == "All Categories":
            self.status_label.setText("Searching ALL categories")
        else:
            cat = self.current_category or "none"
            self.status_label.setText(f"Searching: {cat}")
        self.display_commands()

    # ---------------- DATA ----------------
    def load_data(self):
        logger.info(f"Loading data from {DATA_FILE}")
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            logger.info(f"Loaded {len(raw)} categories from file")
        except FileNotFoundError:
            logger.warning(f"{DATA_FILE} not found, creating default")
            raw = {"General": []}
        except Exception as e:
            logger.exception(f"Failed to load {DATA_FILE}: {e}")
            raw = {"General": []}

        migrated = {}
        total_cmds = 0
        for cat, cmds in raw.items():
            new_cmds = []
            for cmd in cmds:
                if not isinstance(cmd, dict):
                    logger.warning(f"Skipping invalid command entry in {cat}: {cmd}")
                    continue
                new_cmd = {
                    "name": cmd.get("name","Untitled"),
                    "command": cmd.get("command",""),
                    "description": cmd.get("description",""),
                    "tags": cmd.get("tags",[]),
                    "favorite": bool(cmd.get("favorite", False)),
                    "usage_count": int(cmd.get("usage_count", 0)),
                    "last_used": float(cmd.get("last_used", 0)),
                    "created": float(cmd.get("created", time.time()))
                }
                if isinstance(new_cmd["tags"], str):
                    new_cmd["tags"] = [t.strip() for t in new_cmd["tags"].split(",") if t.strip()]
                new_cmds.append(new_cmd)
                total_cmds += 1
            migrated[cat] = new_cmds

        self.data = migrated
        logger.info(f"Migration complete: {len(migrated)} categories, {total_cmds} commands")
        self.refresh_category_list()
        self.refresh_tag_filter()
        self.save_data()

    def refresh_category_list(self):
        try:
            self.category_list.clear()
            for cat, cmds in self.data.items():
                fav_count = sum(1 for c in cmds if c.get("favorite"))
                display = f"{cat}  ({len(cmds)})"
                if fav_count:
                    display += f"  ★{fav_count}"
                item = QListWidgetItem(display)
                item.setData(Qt.ItemDataRole.UserRole, cat)
                item.setToolTip(f"{cat}\n{len(cmds)} commands, {fav_count} favorites")
                self.category_list.addItem(item)
            self.cat_count.setText(f"{len(self.data)} categories")
            logger.debug(f"Category list refreshed: {len(self.data)} categories")
        except Exception as e:
            logger.exception(f"refresh_category_list failed: {e}")

    def refresh_tag_filter(self):
        try:
            all_tags = set()
            for cmds in self.data.values():
                for c in cmds:
                    all_tags.update(c.get("tags",[]))
            current = self.tag_filter.currentText()
            self.tag_filter.blockSignals(True)
            self.tag_filter.clear()
            self.tag_filter.addItem("All Tags")
            for tag in sorted(all_tags):
                self.tag_filter.addItem(tag)
            idx = self.tag_filter.findText(current)
            if idx >= 0:
                self.tag_filter.setCurrentIndex(idx)
            self.tag_filter.blockSignals(False)
            logger.debug(f"Tag filter refreshed: {len(all_tags)} tags")
        except Exception as e:
            logger.exception(f"refresh_tag_filter failed: {e}")

    def save_data(self):
        try:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            logger.debug(f"Data saved to {DATA_FILE}")
        except Exception as e:
            logger.exception(f"Failed to save data: {e}")
            QMessageBox.warning(self, "Save Error", f"Failed to save: {e}")

    # ---------------- CATEGORY ----------------
    def on_category_selected(self):
        try:
            item = self.category_list.currentItem()
            if not item:
                return
            real_name = item.data(Qt.ItemDataRole.UserRole)
            self.current_category = real_name
            logger.info(f"Category selected: {real_name} ({len(self.data.get(real_name, []))} commands)")
            # If scope is All, we switch to Current automatically for better UX? Let's keep All but update status
            self.display_commands()
        except Exception as e:
            logger.exception(f"on_category_selected failed: {e}")

    def show_category_menu(self, pos):
        try:
            item = self.category_list.itemAt(pos)
            if not item:
                return
            real_name = item.data(Qt.ItemDataRole.UserRole)
            menu = QMenu()
            rename_action = QAction("Rename", self)
            delete_action = QAction("Delete", self)
            duplicate_action = QAction("Duplicate", self)
            
            def do_rename():
                logger.info(f"Attempting to rename category: {real_name}")
                new_name, ok = QInputDialog.getText(self, "Rename Category", "New name:", text=real_name)
                if ok and new_name and new_name.strip() != real_name:
                    new_name = new_name.strip()
                    if new_name in self.data:
                        QMessageBox.warning(self, "Exists", "Category already exists!")
                        logger.warning(f"Rename failed - category {new_name} already exists")
                        return
                    self.data[new_name] = self.data.pop(real_name)
                    self.save_data()
                    self.refresh_category_list()
                    self.current_category = new_name
                    self.display_commands()
                    logger.info(f"Category renamed: {real_name} -> {new_name}")

            def do_delete():
                logger.info(f"Attempting to delete category: {real_name}")
                if QMessageBox.question(self, "Delete Category", f"Delete '{real_name}' and all {len(self.data[real_name])} commands?") == QMessageBox.StandardButton.Yes:
                    del self.data[real_name]
                    self.current_category = None
                    self.save_data()
                    self.refresh_category_list()
                    self.clear_commands_layout()
                    logger.info(f"Category deleted: {real_name}")

            def do_dup():
                new_name = real_name + " Copy"
                idx = 1
                while new_name in self.data:
                    idx += 1
                    new_name = f"{real_name} Copy {idx}"
                self.data[new_name] = [dict(c) for c in self.data[real_name]]
                self.save_data()
                self.refresh_category_list()
                logger.info(f"Category duplicated: {real_name} -> {new_name}")

            rename_action.triggered.connect(do_rename)
            delete_action.triggered.connect(do_delete)
            duplicate_action.triggered.connect(do_dup)

            menu.addAction(rename_action)
            menu.addAction(duplicate_action)
            menu.addSeparator()
            menu.addAction(delete_action)
            menu.exec(self.category_list.mapToGlobal(pos))
        except Exception as e:
            logger.exception(f"show_category_menu failed: {e}")

    def add_category(self):
        try:
            text, ok = QInputDialog.getText(self, "New Category", "Enter category name:")
            if ok and text:
                text = text.strip()
                if text and text not in self.data:
                    self.data[text] = []
                    self.save_data()
                    self.refresh_category_list()
                    for i in range(self.category_list.count()):
                        it = self.category_list.item(i)
                        if it.data(Qt.ItemDataRole.UserRole) == text:
                            self.category_list.setCurrentItem(it)
                            self.current_category = text
                            self.display_commands()
                            break
                    logger.info(f"Category added: {text}")
                else:
                    logger.warning(f"Category add failed - empty or exists: {text}")
        except Exception as e:
            logger.exception(f"add_category failed: {e}")

    # ---------------- COMMANDS ----------------
    def clear_commands_layout(self):
        while self.commands_container.count():
            item = self.commands_container.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

    def display_commands(self):
        try:
            self.clear_commands_layout()

            search_text = self.search_bar.text().lower().strip()
            scope_all = self.search_scope_combo.currentText() == "All Categories"
            tag_filter = self.tag_filter.currentText()
            fav_only = self.favorites_only
            sort_mode = self.sort_combo.currentText()

            logger.debug(f"Display commands: scope_all={scope_all}, search='{search_text}', tag={tag_filter}, fav_only={fav_only}, sort={sort_mode}, current_cat={self.current_category}")

            # Build candidate list as (cat_name, cmd_obj, real_idx)
            candidates = []

            if scope_all:
                # GLOBAL SEARCH
                for cat_name, cmds in self.data.items():
                    for real_idx, cmd_obj in enumerate(cmds):
                        if fav_only and not cmd_obj.get("favorite"):
                            continue
                        if tag_filter != "All Tags" and tag_filter not in cmd_obj.get("tags", []):
                            continue
                        if search_text:
                            hay = f"{cmd_obj.get('name','')} {cmd_obj.get('command','')} {cmd_obj.get('description','')} {' '.join(cmd_obj.get('tags',[]))}".lower()
                            if search_text not in hay:
                                continue
                        candidates.append((cat_name, cmd_obj, real_idx))
                
                # If searching all with empty query, limit? We show all but with grouped headers
                if not search_text and not candidates:
                    # fallback show placeholder
                    pass

            else:
                # CURRENT CATEGORY ONLY (old behavior)
                if not self.current_category or self.current_category not in self.data:
                    label = QLabel("👈 Select a category\nor switch to 'All Categories' to search globally")
                    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    label.setStyleSheet("color: #5a6a85; font-size: 14px; padding: 40px; background: transparent;")
                    self.commands_container.addWidget(label)
                    self.count_label.setText("0 commands")
                    return

                for real_idx, cmd_obj in enumerate(self.data[self.current_category]):
                    if fav_only and not cmd_obj.get("favorite"):
                        continue
                    if tag_filter != "All Tags" and tag_filter not in cmd_obj.get("tags", []):
                        continue
                    if search_text:
                        hay = f"{cmd_obj.get('name','')} {cmd_obj.get('command','')} {cmd_obj.get('description','')} {' '.join(cmd_obj.get('tags',[]))}".lower()
                        if search_text not in hay:
                            continue
                    candidates.append((self.current_category, cmd_obj, real_idx))

            # Sorting
            if sort_mode == "Name A-Z":
                candidates.sort(key=lambda x: x[1].get("name","").lower())
            elif sort_mode == "Most Used":
                candidates.sort(key=lambda x: x[1].get("usage_count",0), reverse=True)
            elif sort_mode == "Recently Used":
                candidates.sort(key=lambda x: x[1].get("last_used",0), reverse=True)
            elif sort_mode == "Newest":
                candidates.sort(key=lambda x: x[1].get("created",0), reverse=True)

            if not candidates:
                no_res = QLabel(f"No commands found.\nSearch: '{search_text}'\nScope: {'All Categories' if scope_all else self.current_category}")
                no_res.setAlignment(Qt.AlignmentFlag.AlignCenter)
                no_res.setStyleSheet("color: #5a6a85; padding: 30px; background: transparent;")
                self.commands_container.addWidget(no_res)
                self.count_label.setText("0 / 0 commands")
                logger.info(f"No results for search '{search_text}' scope_all={scope_all}")
                return

            # Render
            if scope_all:
                grouped = defaultdict(list)
                for cat_name, cmd_obj, real_idx in candidates:
                    grouped[cat_name].append((cmd_obj, real_idx))

                total_shown = 0
                for cat_name in sorted(grouped.keys()):
                    items = grouped[cat_name]
                    # Header for each category group
                    header = QLabel(f"📁 {cat_name}  •  {len(items)} matches")
                    header.setObjectName("categoryHeader")
                    self.commands_container.addWidget(header)

                    for cmd_obj, real_idx in items:
                        card = self.make_command_card(cmd_obj, real_idx, category_name=cat_name, show_category=False)
                        self.commands_container.addWidget(card)
                        total_shown += 1

                self.commands_container.addStretch()
                self.count_label.setText(f"{total_shown} matches across {len(grouped)} cats")
                logger.info(f"Displayed {total_shown} commands from {len(grouped)} categories (ALL scope)")

            else:
                for cat_name, cmd_obj, real_idx in candidates:
                    card = self.make_command_card(cmd_obj, real_idx, category_name=cat_name, show_category=False)
                    self.commands_container.addWidget(card)

                self.commands_container.addStretch()
                total_in_cat = len(self.data[self.current_category])
                self.count_label.setText(f"{len(candidates)} / {total_in_cat} commands")
                logger.debug(f"Displayed {len(candidates)}/{total_in_cat} commands for category {self.current_category}")

            self.refresh_tag_filter()

        except Exception as e:
            logger.exception(f"display_commands failed: {e}")
            QMessageBox.warning(self, "Display Error", f"Failed to display commands: {e}")

    def make_command_card(self, cmd, real_idx, category_name="", show_category=False):
        try:
            card = QFrame()
            card.setObjectName("commandCard")
            v = QVBoxLayout(card)
            v.setContentsMargins(12, 10, 12, 10)
            v.setSpacing(6)

            header = QHBoxLayout()
            name_label = QLabel(cmd.get("name","Untitled"))
            name_label.setObjectName("cardTitle")
            name_label.setWordWrap(True)

            # Show category badge when in All mode
            cat_badge = None
            if show_category or self.search_scope_combo.currentText() == "All Categories":
                cat_badge = QLabel(f"{category_name}")
                cat_badge.setObjectName("catBadge")

            fav_btn = QPushButton("★" if cmd.get("favorite") else "☆")
            fav_btn.setFixedSize(28, 28)
            fav_btn.setToolTip("Toggle Favorite")
            fav_btn.setObjectName("favButton" if cmd.get("favorite") else "favButtonOff")
            fav_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.toggle_favorite(cat, idx))

            usage = QLabel(f"used {cmd.get('usage_count',0)}x" if cmd.get("usage_count") else "")
            usage.setObjectName("usageLabel")

            header.addWidget(name_label, 1)
            if cat_badge:
                header.addWidget(cat_badge)
            header.addWidget(usage)
            header.addWidget(fav_btn)

            cmd_text = QLabel(cmd.get("command",""))
            cmd_text.setObjectName("commandText")
            cmd_text.setWordWrap(True)
            cmd_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

            middle = QVBoxLayout()
            middle.setSpacing(4)
            if cmd.get("description"):
                desc = QLabel(cmd.get("description"))
                desc.setObjectName("descLabel")
                desc.setWordWrap(True)
                middle.addWidget(desc)

            if cmd.get("tags"):
                tags_row = QHBoxLayout()
                for tag in cmd.get("tags",[])[:6]:
                    chip = QLabel(f"#{tag}")
                    chip.setObjectName("tagChip")
                    tags_row.addWidget(chip)
                tags_row.addStretch()
                middle.addLayout(tags_row)

            actions = QHBoxLayout()
            copy_btn = QPushButton("📋 Copy")
            copy_btn.setObjectName("copyButton")
            copy_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.copy_command(cat, idx))

            run_btn = QPushButton("▶ Run")
            run_btn.setObjectName("runButton")
            run_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.run_command(cat, idx))

            edit_btn = QPushButton("✎ Edit")
            edit_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.edit_command(cat, idx))

            dup_btn = QPushButton("⎘")
            dup_btn.setToolTip("Duplicate")
            dup_btn.setFixedWidth(32)
            dup_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.duplicate_command(cat, idx))

            del_btn = QPushButton("🗑")
            del_btn.setFixedWidth(32)
            del_btn.setObjectName("deleteButton")
            del_btn.clicked.connect(lambda *, cat=category_name, idx=real_idx: self.delete_command(cat, idx))

            actions.addWidget(copy_btn)
            actions.addWidget(run_btn)
            actions.addStretch()
            actions.addWidget(dup_btn)
            actions.addWidget(edit_btn)
            actions.addWidget(del_btn)

            v.addLayout(header)
            v.addWidget(cmd_text)
            v.addLayout(middle)
            v.addLayout(actions)

            card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            card.customContextMenuRequested.connect(lambda pos, c=category_name, idx=real_idx: self.show_command_menu(pos, card, c, idx))

            placeholders = extract_placeholders(cmd.get("command",""))
            if placeholders:
                tip = QLabel(f"Variables: {', '.join(placeholders)}")
                tip.setObjectName("varHint")
                v.addWidget(tip)

            return card
        except Exception as e:
            logger.exception(f"make_command_card failed for {cmd}: {e}")
            fallback = QLabel(f"Error rendering: {cmd.get('name')}")
            return fallback

    def show_command_menu(self, pos, card, category, idx):
        try:
            menu = QMenu()
            copy_a = QAction("📋 Copy", self)
            copy_a.triggered.connect(lambda: self.copy_command(category, idx))
            edit_a = QAction("✎ Edit", self)
            edit_a.triggered.connect(lambda: self.edit_command(category, idx))
            dup_a = QAction("⎘ Duplicate", self)
            dup_a.triggered.connect(lambda: self.duplicate_command(category, idx))
            fav_a = QAction("★ Toggle Favorite", self)
            fav_a.triggered.connect(lambda: self.toggle_favorite(category, idx))
            del_a = QAction("🗑 Delete", self)
            del_a.triggered.connect(lambda: self.delete_command(category, idx))

            menu.addAction(copy_a)
            menu.addAction(fav_a)
            menu.addSeparator()
            menu.addAction(edit_a)
            menu.addAction(dup_a)
            menu.addSeparator()
            menu.addAction(del_a)
            menu.exec(card.mapToGlobal(pos))
        except Exception as e:
            logger.exception(f"show_command_menu failed: {e}")

    # ---------------- ACTIONS ----------------
    def filter_commands(self):
        self.display_commands()

    def toggle_fav_filter(self):
        try:
            self.favorites_only = self.fav_filter_btn.isChecked()
            if self.favorites_only:
                self.fav_filter_btn.setStyleSheet("background: #ffaa00; color: black; font-weight: bold;")
                logger.info("Favorites filter ENABLED")
            else:
                self.fav_filter_btn.setStyleSheet("")
                logger.info("Favorites filter DISABLED")
            self.display_commands()
        except Exception as e:
            logger.exception(f"toggle_fav_filter failed: {e}")

    def copy_command(self, category, idx):
        try:
            if not category or category not in self.data:
                logger.warning(f"copy_command invalid category: {category}")
                return
            if idx < 0 or idx >= len(self.data[category]):
                logger.warning(f"copy_command invalid idx {idx} for category {category}")
                return

            cmd_obj = self.data[category][idx]
            raw_command = cmd_obj.get("command","")
            logger.info(f"Copy requested: [{category}] {cmd_obj.get('name')} -> {raw_command[:100]}")

            placeholders = extract_placeholders(raw_command)
            final_command = raw_command
            if placeholders:
                logger.debug(f"Command has placeholders: {placeholders}")
                dlg = VariableFillDialog(raw_command, self)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    final_command = dlg.get_final()
                    logger.info(f"Variables filled: {placeholders} -> {final_command}")
                else:
                    logger.info("Variable fill cancelled")
                    return

            QGuiApplication.clipboard().setText(final_command)
            cmd_obj["usage_count"] = cmd_obj.get("usage_count",0) + 1
            cmd_obj["last_used"] = time.time()
            self.save_data()

            self.status_label.setText(f"Copied [{category}]: {final_command[:70]}...")
            logger.info(f"Copied to clipboard: {final_command}")
            QTimer.singleShot(3000, lambda: self.status_label.setText("Ready"))
            self.display_commands()
        except Exception as e:
            logger.exception(f"copy_command failed: {e}")
            QMessageBox.warning(self, "Copy Failed", str(e))

    def run_command(self, category, idx):
        try:
            if category not in self.data:
                return
            cmd_obj = self.data[category][idx]
            command = cmd_obj.get("command","")
            logger.info(f"Run requested: [{category}] {cmd_obj.get('name')} -> {command}")

            placeholders = extract_placeholders(command)
            if placeholders:
                dlg = VariableFillDialog(command, self)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    command = dlg.get_final()
                else:
                    logger.info("Run cancelled at variable fill")
                    return

            if QMessageBox.question(self, "Run Command?", f"Run this?\n\n[{category}] {cmd_obj.get('name')}\n\n{command}\n\nIt will run in a system terminal. Continue?",
                                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
                logger.info("Run cancelled by user confirmation")
                return
            
            logger.warning(f"Executing command: {command}")
            system = platform.system()
            if system == "Windows":
                subprocess.Popen(f'start cmd /k "{command}"', shell=True)
            elif system == "Darwin":
                subprocess.Popen(["open", "-a", "Terminal", f"{command}"])
            else:
                term_found = False
                for term in ["gnome-terminal", "x-terminal-emulator", "konsole", "xfce4-terminal", "xterm"]:
                    try:
                        if term in ["gnome-terminal", "xfce4-terminal"]:
                            subprocess.Popen([term, "--", "bash", "-c", f"{command}; exec bash"])
                        elif term == "konsole":
                            subprocess.Popen([term, "-e", f"bash -c '{command}; exec bash'"])
                        else:
                            subprocess.Popen([term, "-e", f"bash -c '{command}; read -p \"Press enter...\"'"])
                        term_found = True
                        logger.info(f"Launched terminal {term} for command")
                        break
                    except FileNotFoundError:
                        continue
                if not term_found:
                    result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=15)
                    QMessageBox.information(self, "Command Output", f"STDOUT:\n{result.stdout}\n\nSTDERR:\n{result.stderr}\n\nCode: {result.returncode}")
                    logger.info(f"Command output: stdout={result.stdout[:500]} stderr={result.stderr[:500]} code={result.returncode}")

            self.status_label.setText(f"Running: {command[:60]}")
        except Exception as e:
            logger.exception(f"run_command failed: {e}")
            QMessageBox.warning(self, "Run Failed", str(e))

    def add_command(self):
        try:
            if not self.current_category and self.search_scope_combo.currentText() != "All Categories":
                QMessageBox.warning(self, "Error", "Select a category first!")
                return
            
            target_cat = self.current_category
            if self.search_scope_combo.currentText() == "All Categories":
                # Ask which category to add to when in All mode
                cats = list(self.data.keys())
                cat, ok = QInputDialog.getItem(self, "Choose Category", "Add to which category?", cats, editable=False)
                if not ok or not cat:
                    return
                target_cat = cat

            dlg = CommandEditDialog(self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                data = dlg.get_data()
                if not data["name"] or not data["command"]:
                    QMessageBox.warning(self, "Error", "Name and Command are required!")
                    return
                new_entry = {
                    "name": data["name"],
                    "command": data["command"],
                    "description": data["description"],
                    "tags": data["tags"],
                    "favorite": data["favorite"],
                    "usage_count": 0,
                    "last_used": 0,
                    "created": time.time()
                }
                self.data[target_cat].append(new_entry)
                self.save_data()
                self.current_category = target_cat
                # reselect category in list
                for i in range(self.category_list.count()):
                    it = self.category_list.item(i)
                    if it.data(Qt.ItemDataRole.UserRole) == target_cat:
                        self.category_list.setCurrentItem(it)
                        break
                self.display_commands()
                self.status_label.setText(f"Added [{target_cat}]: {data['name']}")
                logger.info(f"Command added to {target_cat}: {data['name']} -> {data['command']}")
        except Exception as e:
            logger.exception(f"add_command failed: {e}")

    def edit_command(self, category, idx):
        try:
            if category not in self.data:
                return
            existing = self.data[category][idx]
            logger.info(f"Editing command: [{category}] {existing.get('name')}")
            dlg = CommandEditDialog(self, existing=existing)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                data = dlg.get_data()
                if not data["name"] or not data["command"]:
                    QMessageBox.warning(self, "Error", "Name and Command are required!")
                    return
                existing.update({
                    "name": data["name"],
                    "command": data["command"],
                    "description": data["description"],
                    "tags": data["tags"],
                    "favorite": data["favorite"],
                })
                self.save_data()
                self.display_commands()
                logger.info(f"Command edited: [{category}] {data['name']}")
        except Exception as e:
            logger.exception(f"edit_command failed: {e}")

    def duplicate_command(self, category, idx):
        try:
            if category not in self.data:
                return
            orig = self.data[category][idx]
            copy = dict(orig)
            copy["name"] = orig["name"] + " (copy)"
            copy["usage_count"] = 0
            copy["created"] = time.time()
            copy["last_used"] = 0
            self.data[category].append(copy)
            self.save_data()
            self.display_commands()
            logger.info(f"Command duplicated: [{category}] {orig['name']} -> {copy['name']}")
        except Exception as e:
            logger.exception(f"duplicate_command failed: {e}")

    def delete_command(self, category, idx):
        try:
            if category not in self.data:
                return
            cmd = self.data[category][idx]
            if QMessageBox.question(self, "Delete?", f"Delete [{category}] '{cmd.get('name')}'?") == QMessageBox.StandardButton.Yes:
                del self.data[category][idx]
                self.save_data()
                self.display_commands()
                logger.info(f"Command deleted: [{category}] {cmd.get('name')}")
        except Exception as e:
            logger.exception(f"delete_command failed: {e}")

    def toggle_favorite(self, category, idx):
        try:
            if category not in self.data:
                return
            self.data[category][idx]["favorite"] = not self.data[category][idx].get("favorite", False)
            state = self.data[category][idx]["favorite"]
            self.save_data()
            self.refresh_category_list()
            self.display_commands()
            logger.info(f"Favorite toggled: [{category}] idx {idx} -> {state}")
        except Exception as e:
            logger.exception(f"toggle_favorite failed: {e}")

    def import_data(self):
        try:
            text, ok = QInputDialog.getText(self, "Import", "Enter path to commands.json to merge:")
            if not ok or not text:
                return
            path = text.strip()
            logger.info(f"Import requested from: {path}")
            if not os.path.exists(path):
                QMessageBox.warning(self, "Error", "File not found!")
                logger.warning(f"Import failed - file not found: {path}")
                return
            with open(path, "r", encoding="utf-8") as f:
                imported = json.load(f)
            count = 0
            for cat, cmds in imported.items():
                if cat not in self.data:
                    self.data[cat] = []
                for c in cmds:
                    self.data[cat].append(c)
                    count += 1
            self.save_data()
            self.load_data()
            QMessageBox.information(self, "Imported", f"Imported {count} commands!")
            logger.info(f"Import successful: {count} commands from {path}")
        except Exception as e:
            logger.exception(f"Import failed: {e}")
            QMessageBox.warning(self, "Import Failed", str(e))

    def export_markdown(self):
        try:
            scope_all = self.search_scope_combo.currentText() == "All Categories"
            if not scope_all and not self.current_category:
                QMessageBox.warning(self, "Export", "Select a category or switch to All Categories")
                return
            
            export_all = scope_all
            if not scope_all:
                if QMessageBox.question(self, "Export", "Export ALL categories? No = only current category") == QMessageBox.StandardButton.Yes:
                    export_all = True

            out_path = f"cheatsheet_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
            with open(out_path, "w", encoding="utf-8") as out:
                out.write(f"# Command Hub Cheat Sheet\nGenerated: {datetime.now()}\n\n")
                cats = self.data.keys() if export_all else [self.current_category]
                for cat in cats:
                    out.write(f"## {cat} ({len(self.data[cat])} commands)\n\n")
                    out.write("| Name | Command | Description | Tags | Fav |\n")
                    out.write("|------|---------|-------------|------|-----|\n")
                    for cmd in self.data[cat]:
                        name = cmd.get("name","").replace("|","/")
                        command = f"`{cmd.get('command','').replace('`','')}`"
                        desc = cmd.get("description","").replace("|","/").replace("\n"," ")
                        tags = ", ".join(cmd.get("tags",[]))
                        fav = "★" if cmd.get("favorite") else ""
                        out.write(f"| {name} | {command} | {desc} | {tags} | {fav} |\n")
                    out.write("\n")
            QMessageBox.information(self, "Exported", f"Exported to {out_path}")
            self.status_label.setText(f"Exported: {out_path}")
            logger.info(f"Exported markdown to {out_path}, all={export_all}")
        except Exception as e:
            logger.exception(f"Export failed: {e}")
            QMessageBox.warning(self, "Export Failed", str(e))


# ---------------- STYLE - FIXED DOUBLE BORDER ----------------
def apply_style(app):
    app.setStyleSheet("""
    QWidget {
        background-color: #0b0f14;
        color: #e6edf3;
        font-family: 'Segoe UI', Consolas, monospace;
        font-size: 13px;
    }
    QWidget#scrollContent {
        background-color: transparent;
    }
    /* FIXED: single border for category list */
    QListWidget#categoryList {
        border: 1px solid #1e2736;
        background-color: #0e121a;
        padding: 4px;
        border-radius: 8px;
        outline: 0px; /* removes dotted focus rectangle = fixes double box */
    }
    QListWidget#categoryList::item {
        padding: 10px 12px;
        margin: 3px 0px;
        border-radius: 6px;
        border: 1px solid transparent; /* transparent by default = only 1 border when selected */
        color: #8b949e;
        outline: 0px;
    }
    QListWidget#categoryList::item:hover {
        background-color: #151c28;
        color: #e6edf3;
        border: 1px solid #1e2736;
    }
    QListWidget#categoryList::item:selected {
        background-color: #1f2a3a;
        border: 1px solid #00ffff; /* ONLY ONE BOX NOW */
        color: #00ffff;
        font-weight: bold;
    }
    QListWidget#categoryList::item:selected:hover {
        background-color: #203050;
        border: 1px solid #00ffff;
    }
    QListWidget#categoryList::item:focus {
        outline: 0px;
        border: 1px solid transparent;
    }
    QListWidget#categoryList::item:selected:focus {
        outline: 0px;
        border: 1px solid #00ffff; /* still only one */
    }
    QListWidget#categoryList:focus {
        outline: 0px;
    }

    QFrame#commandCard {
        background-color: #0e121a;
        border: 1px solid #1e2736;
        border-radius: 10px;
    }
    QFrame#commandCard:hover {
        border: 1px solid #2a3a52;
        background-color: #111825;
    }
    QLabel#cardTitle {
        color: #e6edf3;
        font-size: 13px;
        font-weight: bold;
        background: transparent;
    }
    QLabel#categoryHeader {
        background-color: #151c28;
        color: #58a6ff;
        padding: 8px 12px;
        border-radius: 6px;
        font-weight: bold;
        font-size: 12px;
        border: 1px solid #1e3a5f;
        margin-top: 10px;
    }
    QLabel#catBadge {
        background-color: #1a2332;
        color: #58a6ff;
        border: 1px solid #1f3a5f;
        border-radius: 8px;
        padding: 2px 8px;
        font-size: 10px;
        font-weight: bold;
    }
    QLabel#commandText {
        color: #00ffff;
        font-size: 12px;
        font-family: Consolas, 'Courier New';
        background: #080a0f;
        padding: 8px;
        border-radius: 6px;
        border: 1px solid #1e2736;
    }
    QLabel#descLabel {
        color: #8b949e;
        font-size: 11px;
        background: transparent;
    }
    QLabel#usageLabel {
        color: #484f58;
        font-size: 10px;
        background: transparent;
    }
    QLabel#tagChip {
        background: #1a2332;
        color: #58a6ff;
        border: 1px solid #1f3a5f;
        border-radius: 10px;
        padding: 2px 8px;
        font-size: 10px;
    }
    QLabel#varHint {
        color: #ffaa00;
        font-size: 10px;
        background: #1a1600;
        border: 1px solid #3d2e00;
        padding: 4px 8px;
        border-radius: 4px;
    }
    QLabel#hintLabel {
        color: #6e7681;
        font-size: 10px;
        background: transparent;
    }
    QPushButton {
        background-color: #151c28;
        border: 1px solid #21262d;
        padding: 6px 12px;
        border-radius: 6px;
        color: #c9d1d9;
    }
    QPushButton:hover {
        background-color: #1f2a3a;
        border: 1px solid #30363d;
        color: white;
    }
    QPushButton#primaryButton {
        background-color: #1f6feb;
        border: 1px solid #1f6feb;
        color: white;
        font-weight: bold;
        padding: 10px;
    }
    QPushButton#primaryButton:hover {
        background-color: #388bfd;
    }
    QPushButton#copyButton {
        background-color: #0e1a2a;
        border: 1px solid #00ffff;
        color: #00ffff;
        font-weight: bold;
    }
    QPushButton#copyButton:hover {
        background-color: #00ffff;
        color: black;
    }
    QPushButton#runButton {
        background-color: #1a2a1a;
        border: 1px solid #2ea043;
        color: #3fb950;
    }
    QPushButton#runButton:hover {
        background-color: #2ea043;
        color: white;
    }
    QPushButton#deleteButton {
        border: 1px solid #3a1a1a;
        color: #f85149;
    }
    QPushButton#deleteButton:hover {
        background-color: #f85149;
        color: white;
    }
    QPushButton#favButton {
        background-color: #2a2200;
        border: 1px solid #ffaa00;
        color: #ffaa00;
        font-size: 14px;
        padding: 2px;
    }
    QPushButton#favButtonOff {
        background-color: #151c28;
        border: 1px solid #21262d;
        color: #484f58;
        font-size: 14px;
        padding: 2px;
    }
    QLineEdit, QTextEdit {
        background-color: #0e121a;
        border: 1px solid #21262d;
        padding: 8px 10px;
        border-radius: 8px;
        font-size: 13px;
        color: #e6edf3;
    }
    QLineEdit:focus, QTextEdit:focus {
        border: 1px solid #1f6feb;
    }
    QComboBox {
        background-color: #0e121a;
        border: 1px solid #21262d;
        padding: 6px 10px;
        border-radius: 6px;
    }
    QComboBox:hover {
        border: 1px solid #30363d;
    }
    QComboBox::drop-down {
        border: none;
    }
    QCheckBox {
        background: transparent;
        spacing: 8px;
    }
    QScrollArea#commandScroll {
        border: 1px solid #1e2736;
        border-radius: 8px;
        background-color: #080a0f;
    }
    QScrollBar:vertical {
        border: none;
        background: #080a0f;
        width: 10px;
        margin: 2px;
        border-radius: 5px;
    }
    QScrollBar::handle:vertical {
        background: #1e2a3e;
        min-height: 30px;
        border-radius: 5px;
        border: 1px solid #2a3a52;
    }
    QScrollBar::handle:vertical:hover {
        background: #00ffff;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        border: none;
        background: none;
        height: 0px;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: none;
    }
    QLabel {
        background: transparent;
    }
    QLabel#countLabel {
        color: #00ffff;
        font-size: 11px;
    }
    QLabel#statusLabel {
        color: #8b949e;
        font-size: 11px;
    }
    QSplitter::handle {
        background: #21262d;
    }
    QSplitter::handle:hover {
        background: #00ffff;
    }
    """)


if __name__ == "__main__":
    try:
        app = QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(False)
        apply_style(app)
        window = CommandHub()
        window.show()
        logger.info("Entering main event loop")
        sys.exit(app.exec())
    except Exception as e:
        logger.critical(f"Fatal error: {e}", exc_info=True)
        raise
