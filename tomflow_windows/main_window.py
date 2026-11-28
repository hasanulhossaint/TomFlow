from __future__ import annotations

import ctypes
import json
import sys
import uuid
from pathlib import Path
from typing import Callable

from PySide6.QtCore import Property, QEasingCurve, QPropertyAnimation, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (
    QApplication,
    QBoxLayout,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from config_store import ApiProfile, TomFlowConfig
from hud_widget import HUD_STYLES
from make_icon import render_tomflow_pixmap


class ToggleSwitch(QWidget):
    """Crisp animated toggle switch matching TomFlow's tactile UI."""

    toggled = Signal(bool)

    def __init__(self, checked: bool = False, accent: str = "#E5484D", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(42, 24)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._checked = checked
        self._accent = accent
        self._dark_mode = True
        self._offset = 1.0 if checked else 0.0
        self._anim = QPropertyAnimation(self, b"thumb_offset", self)
        self._anim.setDuration(140)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def get_thumb_offset(self) -> float:
        return self._offset

    def set_thumb_offset(self, val: float) -> None:
        self._offset = val
        self.update()

    thumb_offset = Property(float, get_thumb_offset, set_thumb_offset)

    def set_dark_mode(self, is_dark: bool) -> None:
        self._dark_mode = is_dark
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, emit_signal: bool = False) -> None:
        if self._checked == checked:
            return
        self._checked = checked
        self._anim.stop()
        self._anim.setStartValue(self._offset)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()
        if emit_signal:
            self.toggled.emit(self._checked)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setChecked(not self._checked, emit_signal=True)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(1, 1, self.width() - 2, self.height() - 2)
        if self._checked:
            track_color = QColor(self._accent)
            border_color = QColor(self._accent)
        else:
            track_color = QColor("#252932") if self._dark_mode else QColor("#CBD5E1")
            border_color = QColor("#363B47") if self._dark_mode else QColor("#94A3B8")

        path = QPainterPath()
        path.addRoundedRect(rect, rect.height() / 2.0, rect.height() / 2.0)
        p.fillPath(path, track_color)
        p.setPen(QPen(border_color, 1.0))
        p.drawPath(path)

        knob_d = 18.0
        travel = self.width() - knob_d - 6.0
        kx = 3.0 + self._offset * travel
        ky = (self.height() - knob_d) / 2.0
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(kx, ky, knob_d, knob_d))


class KeycapBar(QWidget):
    """Displays tactile physical keycaps like [Ctrl] + [Space]."""

    def __init__(self, combo_str: str = "ctrl+space", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        self.set_combo(combo_str)

    def set_combo(self, combo_str: str) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        parts = [p.strip().capitalize() for p in combo_str.split("+") if p.strip()]
        if not parts:
            parts = ["Ctrl", "Space"]

        for idx, part in enumerate(parts):
            if idx > 0:
                plus = QLabel("+")
                plus.setObjectName("KeyPlus")
                self._layout.addWidget(plus)
            cap = QLabel(part)
            cap.setObjectName("Keycap")
            cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._layout.addWidget(cap)


class TomFlowMainWindow(QMainWindow):
    config_changed = Signal(object)
    scan_profile_requested = Signal(object, str)  # (ApiProfile, raw_key)
    record_hotkey_requested = Signal(str)  # "dictate" | "translate_en"
    run_mic_test_requested = Signal()
    refresh_mics_requested = Signal()
    preview_hud_requested = Signal()

    def __init__(self, cfg: TomFlowConfig, mic_names: list[str]) -> None:
        super().__init__()
        self.cfg = cfg
        self._mic_names = mic_names
        self._nav_buttons: list[QPushButton] = []
        self._top_nav_buttons: list[QPushButton] = []
        self._toggles: list[ToggleSwitch] = []
        self._responsive_rows: list[QBoxLayout] = []
        self._editing_profile_id: str = cfg.get_active_profile().id
        self._on_minimize_notice: Callable[[], None] | None = None
        self._noticed_tray = False
        self._is_compact_mode = False

        self.setWindowTitle("TomFlow")
        self.setWindowIcon(QIcon(render_tomflow_pixmap(128)))
        self.setMinimumSize(540, 420)
        self._build_ui()

        screen = QGuiApplication.primaryScreen()
        if screen is not None:
            avail = screen.availableGeometry()
            w = min(900, max(580, avail.width() - 60))
            h = min(640, max(460, avail.height() - 60))
            self.resize(w, h)
        else:
            self.resize(860, 600)

        self.sync_from_config(cfg, mic_names)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._apply_win32_titlebar_theme(self.cfg.resolved_theme() == "obsidian")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not hasattr(self, "sidebar"):
            return
        w = event.size().width()
        compact = w < 700
        if compact != self._is_compact_mode:
            self._is_compact_mode = compact
            self.sidebar.setVisible(not compact)
            self.top_nav_bar.setVisible(compact)
            for row_layout in self._responsive_rows:
                row_layout.setDirection(
                    QBoxLayout.Direction.TopToBottom if compact else QBoxLayout.Direction.LeftToRight
                )

    def _apply_win32_titlebar_theme(self, is_dark: bool) -> None:
        if sys.platform != "win32":
            return
        try:
            hwnd = int(self.winId())
            val = ctypes.c_int(1 if is_dark else 0)
            dwmapi = ctypes.windll.dwmapi
            res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
            if res != 0:
                dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("RootCanvas")
        self.setCentralWidget(root)

        shell_v = QVBoxLayout(root)
        shell_v.setContentsMargins(0, 0, 0, 0)
        shell_v.setSpacing(0)

        # --- Compact Top Navigation Bar (shown automatically when window < 700px wide) ---
        self.top_nav_bar = QFrame()
        self.top_nav_bar.setObjectName("TopNavBar")
        self.top_nav_bar.setVisible(False)
        tn_layout = QHBoxLayout(self.top_nav_bar)
        tn_layout.setContentsMargins(14, 10, 14, 10)
        tn_layout.setSpacing(6)

        mini_logo = QLabel()
        mini_logo.setPixmap(
            render_tomflow_pixmap(22).scaled(
                22, 22, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        tn_layout.addWidget(mini_logo)
        tn_layout.addSpacing(4)

        nav_items = [
            ("Dictation", 0),
            ("Hotkeys", 1),
            ("Dictionary", 2),
            ("Settings", 3),
        ]
        for label, idx in nav_items:
            tbtn = QPushButton(label)
            tbtn.setObjectName("TopNavButton")
            tbtn.setCheckable(True)
            tbtn.setCursor(Qt.CursorShape.PointingHandCursor)
            tbtn.clicked.connect(lambda _, i=idx: self._switch_page(i))
            tn_layout.addWidget(tbtn)
            self._top_nav_buttons.append(tbtn)
        tn_layout.addStretch()
        shell_v.addWidget(self.top_nav_bar)

        outer = QHBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        shell_v.addLayout(outer, 1)

        # --- Left Sidebar ---
        self.sidebar = QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setFixedWidth(196)
        sb_layout = QVBoxLayout(self.sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 14)
        sb_layout.setSpacing(5)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(9)
        logo_lbl = QLabel()
        logo_lbl.setPixmap(
            render_tomflow_pixmap(26).scaled(
                26, 26, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        title_lbl = QLabel("TomFlow")
        title_lbl.setObjectName("BrandTitle")
        brand_row.addWidget(logo_lbl)
        brand_row.addWidget(title_lbl)
        brand_row.addStretch()
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(16)

        for label, idx in nav_items:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setFixedHeight(36)
            btn.clicked.connect(lambda _, i=idx: self._switch_page(i))
            sb_layout.addWidget(btn)
            self._nav_buttons.append(btn)

        sb_layout.addStretch()

        self.sidebar_active_lbl = QLabel("")
        self.sidebar_active_lbl.setObjectName("SidebarActive")
        self.sidebar_active_lbl.setWordWrap(True)
        sb_layout.addWidget(self.sidebar_active_lbl)
        sb_layout.addSpacing(6)

        self.tray_hint_lbl = QLabel("Runs in Windows Tray\nZero voice history saved")
        self.tray_hint_lbl.setObjectName("SidebarFooter")
        sb_layout.addWidget(self.tray_hint_lbl)

        outer.addWidget(self.sidebar)

        # --- Main Viewport ---
        self.stack = QStackedWidget()
        self.stack.setObjectName("MainViewport")
        outer.addWidget(self.stack, 1)

        self.stack.addWidget(self._build_dictation_page())
        self.stack.addWidget(self._build_hotkeys_page())
        self.stack.addWidget(self._build_dictionary_page())
        self.stack.addWidget(self._build_settings_page())

        self._switch_page(0)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        inner.setObjectName("ScrollPage")
        inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setObjectName("PageScroll")
        area.viewport().setObjectName("ScrollViewport")
        area.setWidget(inner)
        return area

    def _make_panel(self) -> tuple[QFrame, QVBoxLayout]:
        frame = QFrame()
        frame.setObjectName("Panel")
        frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(0)
        return frame, layout

    def _make_divider(self) -> QFrame:
        line = QFrame()
        line.setObjectName("Hairline")
        line.setFixedHeight(1)
        return line

    def _make_combo(self) -> QComboBox:
        combo = QComboBox()
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(14)
        combo.setMaximumWidth(280)
        combo.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        return combo

    def _make_toggle_row(self, title: str, subtitle: str, accent: str = "#E5484D") -> tuple[QWidget, ToggleSwitch]:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 9, 0, 9)
        layout.setSpacing(12)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        t_lbl = QLabel(title)
        t_lbl.setObjectName("RowTitle")
        t_lbl.setWordWrap(True)
        s_lbl = QLabel(subtitle)
        s_lbl.setObjectName("RowSub")
        s_lbl.setWordWrap(True)
        text_col.addWidget(t_lbl)
        text_col.addWidget(s_lbl)

        toggle = ToggleSwitch(accent=accent)
        self._toggles.append(toggle)

        layout.addLayout(text_col, 1)
        layout.addWidget(toggle, 0, Qt.AlignmentFlag.AlignVCenter)
        return row, toggle

    # --- Page 0: Dictation ---
    def _build_dictation_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(14)

        header_panel, hp_layout = self._make_panel()
        top_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        top_row.setSpacing(10)
        self._responsive_rows.append(top_row)

        self.dictate_keycaps = KeycapBar(self.cfg.dictate_hotkey)
        top_row.addWidget(self.dictate_keycaps)
        top_row.addStretch(1)

        seg_box = QFrame()
        seg_box.setObjectName("SegmentedBox")
        seg_box.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        seg_layout = QHBoxLayout(seg_box)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(2)

        self.hold_btn = QPushButton("Hold to Talk")
        self.hold_btn.setObjectName("SegButton")
        self.hold_btn.setCheckable(True)
        self.hold_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hold_btn.clicked.connect(lambda: self._set_activation_mode("hold"))

        self.toggle_btn = QPushButton("Press to Toggle")
        self.toggle_btn.setObjectName("SegButton")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(lambda: self._set_activation_mode("toggle"))

        seg_layout.addWidget(self.hold_btn)
        seg_layout.addWidget(self.toggle_btn)
        top_row.addWidget(seg_box)
        hp_layout.addLayout(top_row)

        sub_hint = QLabel("Hold Ctrl+Space for Bangla/Banglish, or Ctrl+Alt+Space for polished English translation. Esc cancels.")
        sub_hint.setObjectName("RowSub")
        sub_hint.setWordWrap(True)
        sub_hint.setContentsMargins(0, 8, 0, 0)
        hp_layout.addWidget(sub_hint)
        v.addWidget(header_panel)

        # Core Dictation Toggles
        opts_panel, op_layout = self._make_panel()

        r1, self.sw_punct = self._make_toggle_row(
            "Auto Punctuation (দাঁড়ি-কমা)",
            "Automatically adds Bengali দাঁড়ি (।), comma, and question marks.",
        )
        self.sw_punct.toggled.connect(self._emit_config)
        op_layout.addWidget(r1)
        op_layout.addWidget(self._make_divider())

        r2, self.sw_banglish = self._make_toggle_row(
            "Banglish Mixed Mode",
            "Keeps naturally spoken English words (software, API, meeting) in English script.",
            accent="#30A46C",
        )
        self.sw_banglish.toggled.connect(self._emit_config)
        op_layout.addWidget(r2)
        op_layout.addWidget(self._make_divider())

        r_polish, self.sw_polish = self._make_toggle_row(
            "Smart Auto-Polish & Stutter Cleanup (কথা গোছানো ও রিপিট রিমুভ)",
            "Removes repeated words/lines, fillers (হুঁ, হ্যাঁ, ও, তারপরে), and stutters—then polishes cleanly via API.",
            accent="#30A46C",
        )
        self.sw_polish.toggled.connect(self._emit_config)
        op_layout.addWidget(r_polish)
        op_layout.addWidget(self._make_divider())

        accent_row = QWidget()
        ar_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        ar_layout.setContentsMargins(0, 9, 0, 9)
        ar_layout.setSpacing(10)
        accent_row.setLayout(ar_layout)
        self._responsive_rows.append(ar_layout)

        ac_text = QVBoxLayout()
        ac_text.setSpacing(2)
        ac_title = QLabel("Bangladeshi Accent Tuning")
        ac_title.setObjectName("RowTitle")
        ac_title.setWordWrap(True)
        ac_sub = QLabel("Adapts recognition to your natural spoken Bangladeshi cadence.")
        ac_sub.setObjectName("RowSub")
        ac_sub.setWordWrap(True)
        ac_text.addWidget(ac_title)
        ac_text.addWidget(ac_sub)
        self.accent_combo = self._make_combo()
        self.accent_combo.addItem("Standard Bangladeshi", "standard_bd")
        self.accent_combo.addItem("Colloquial Dhaka", "colloquial_dhaka")
        self.accent_combo.addItem("Natural Regional", "regional_natural")
        self.accent_combo.currentIndexChanged.connect(self._emit_config)
        ar_layout.addLayout(ac_text, 1)
        ar_layout.addWidget(self.accent_combo)
        op_layout.addWidget(accent_row)
        op_layout.addWidget(self._make_divider())

        num_row = QWidget()
        nr_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        nr_layout.setContentsMargins(0, 9, 0, 9)
        nr_layout.setSpacing(10)
        num_row.setLayout(nr_layout)
        self._responsive_rows.append(nr_layout)

        num_text = QVBoxLayout()
        num_text.setSpacing(2)
        num_title = QLabel("Number Formatting (সংখ্যা)")
        num_title.setObjectName("RowTitle")
        num_title.setWordWrap(True)
        num_sub = QLabel("Choose Bengali digits (৫০০) or English digits (500) in Bangla mode.")
        num_sub.setObjectName("RowSub")
        num_sub.setWordWrap(True)
        num_text.addWidget(num_title)
        num_text.addWidget(num_sub)
        self.number_combo = self._make_combo()
        self.number_combo.addItem("Bengali (১২৩)", "bn")
        self.number_combo.addItem("English (123)", "en")
        self.number_combo.currentIndexChanged.connect(self._emit_config)
        nr_layout.addLayout(num_text, 1)
        nr_layout.addWidget(self.number_combo)
        op_layout.addWidget(num_row)
        op_layout.addWidget(self._make_divider())

        r3, self.sw_restore = self._make_toggle_row(
            "Restore Clipboard",
            "Restores whatever you had copied before dictation right after pasting.",
            accent="#30A46C",
        )
        self.sw_restore.toggled.connect(self._emit_config)
        op_layout.addWidget(r3)
        v.addWidget(opts_panel)

        # Live Microphone Level & 3s Tester
        mic_panel, mp_layout = self._make_panel()
        mic_top = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        mic_top.setSpacing(8)
        self._responsive_rows.append(mic_top)
        mic_lbl = QLabel("Microphone Input Level & Quick Test")
        mic_lbl.setObjectName("RowTitle")
        mic_lbl.setWordWrap(True)
        self.test_btn = QPushButton("3s Quick Voice Test")
        self.test_btn.setObjectName("SecondaryButton")
        self.test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(self.run_mic_test_requested.emit)
        mic_top.addWidget(mic_lbl, 1)
        mic_top.addWidget(self.test_btn)
        mp_layout.addLayout(mic_top)
        mp_layout.addSpacing(8)

        self.mic_meter = QProgressBar()
        self.mic_meter.setRange(0, 100)
        self.mic_meter.setValue(0)
        self.mic_meter.setTextVisible(False)
        self.mic_meter.setFixedHeight(6)
        self.mic_meter.setObjectName("MicMeter")
        mp_layout.addWidget(self.mic_meter)

        self.test_output_lbl = QLabel("Nothing is logged to disk. Use Quick Test anytime to preview Bangla output.")
        self.test_output_lbl.setObjectName("RowSub")
        self.test_output_lbl.setWordWrap(True)
        self.test_output_lbl.setContentsMargins(0, 8, 0, 0)
        mp_layout.addWidget(self.test_output_lbl)

        v.addWidget(mic_panel)
        v.addStretch()
        return self._wrap_scroll(page)

    # --- Page 1: Hotkeys ---
    def _build_hotkeys_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(14)

        title = QLabel("Universal Windows Hotkeys")
        title.setObjectName("PageHeading")
        title.setWordWrap(True)
        desc = QLabel("Click Change and press any key combination (e.g. Ctrl+Space, Right Alt, or Ctrl+Shift+Space).")
        desc.setObjectName("RowSub")
        desc.setWordWrap(True)
        v.addWidget(title)
        v.addWidget(desc)

        panel, layout = self._make_panel()

        d_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        d_row.setContentsMargins(0, 8, 0, 12)
        d_row.setSpacing(10)
        self._responsive_rows.append(d_row)
        d_text = QVBoxLayout()
        d_t = QLabel("Bangla & Banglish Dictation")
        d_t.setObjectName("RowTitle")
        d_t.setWordWrap(True)
        d_s = QLabel("Speaks Bangla/Banglish and pastes Bengali Unicode directly at your cursor.")
        d_s.setObjectName("RowSub")
        d_s.setWordWrap(True)
        d_text.addWidget(d_t)
        d_text.addWidget(d_s)

        d_actions = QHBoxLayout()
        d_actions.setSpacing(8)
        self.hk_dictate_caps = KeycapBar(self.cfg.dictate_hotkey)
        self.hk_dictate_btn = QPushButton("Change")
        self.hk_dictate_btn.setObjectName("SecondaryButton")
        self.hk_dictate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hk_dictate_btn.clicked.connect(lambda: self._start_capture("dictate"))
        d_actions.addWidget(self.hk_dictate_caps)
        d_actions.addWidget(self.hk_dictate_btn)

        d_row.addLayout(d_text, 1)
        d_row.addLayout(d_actions)
        layout.addLayout(d_row)
        layout.addWidget(self._make_divider())

        t_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        t_row.setContentsMargins(0, 12, 0, 12)
        t_row.setSpacing(10)
        self._responsive_rows.append(t_row)
        t_text = QVBoxLayout()
        t_t = QLabel("Bangla → Polished English Translate")
        t_t.setObjectName("RowTitle")
        t_t.setWordWrap(True)
        t_s = QLabel("Speak natural Bangla; TomFlow translates and pastes fluent, polished English.")
        t_s.setObjectName("RowSub")
        t_s.setWordWrap(True)
        t_text.addWidget(t_t)
        t_text.addWidget(t_s)

        t_actions = QHBoxLayout()
        t_actions.setSpacing(8)
        self.hk_translate_caps = KeycapBar(self.cfg.translate_hotkey)
        self.hk_translate_btn = QPushButton("Change")
        self.hk_translate_btn.setObjectName("SecondaryButton")
        self.hk_translate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hk_translate_btn.clicked.connect(lambda: self._start_capture("translate_en"))
        t_actions.addWidget(self.hk_translate_caps)
        t_actions.addWidget(self.hk_translate_btn)

        t_row.addLayout(t_text, 1)
        t_row.addLayout(t_actions)
        layout.addLayout(t_row)
        layout.addWidget(self._make_divider())

        c_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        c_row.setContentsMargins(0, 12, 0, 8)
        c_row.setSpacing(10)
        self._responsive_rows.append(c_row)
        c_text = QVBoxLayout()
        c_t = QLabel("Mid-Speech Cancel")
        c_t.setObjectName("RowTitle")
        c_t.setWordWrap(True)
        c_s = QLabel("Press Esc anytime while recording to abort immediately without calling API or pasting.")
        c_s.setObjectName("RowSub")
        c_s.setWordWrap(True)
        c_text.addWidget(c_t)
        c_text.addWidget(c_s)
        esc_caps = KeycapBar("esc")
        c_row.addLayout(c_text, 1)
        c_row.addWidget(esc_caps)
        layout.addLayout(c_row)

        v.addWidget(panel)

        reset_row = QHBoxLayout()
        reset_btn = QPushButton("Reset Hotkeys to Defaults")
        reset_btn.setObjectName("SecondaryButton")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self._reset_hotkeys)
        reset_row.addWidget(reset_btn)
        reset_row.addStretch()
        v.addLayout(reset_row)
        v.addStretch()
        return self._wrap_scroll(page)

    # --- Page 2: Dictionary ---
    def _build_dictionary_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(14)

        title = QLabel("Custom Accent & Banglish Dictionary")
        title.setObjectName("PageHeading")
        title.setWordWrap(True)
        desc = QLabel("Add personal names, brands, or regional words so TomFlow always spells them accurately.")
        desc.setObjectName("RowSub")
        desc.setWordWrap(True)
        v.addWidget(title)
        v.addWidget(desc)

        panel, layout = self._make_panel()
        add_row = QHBoxLayout()
        add_row.setSpacing(8)
        self.dict_input = QLineEdit()
        self.dict_input.setPlaceholderText("Add word or phrase (e.g. TomFlow, বিকাশ, Chittagong, API)...")
        self.dict_input.returnPressed.connect(self._add_dict_word)
        add_btn = QPushButton("Add Word")
        add_btn.setObjectName("PrimaryButton")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self._add_dict_word)
        add_row.addWidget(self.dict_input, 1)
        add_row.addWidget(add_btn)
        layout.addLayout(add_row)
        layout.addSpacing(12)

        self.dict_list = QListWidget()
        self.dict_list.setObjectName("DictList")
        self.dict_list.setMinimumHeight(190)
        layout.addWidget(self.dict_list)
        layout.addSpacing(10)

        bottom_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        bottom_row.setSpacing(8)
        self._responsive_rows.append(bottom_row)
        remove_btn = QPushButton("Remove Selected")
        remove_btn.setObjectName("SecondaryButton")
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.clicked.connect(self._remove_dict_word)

        export_btn = QPushButton("Export Config JSON")
        export_btn.setObjectName("SecondaryButton")
        export_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        export_btn.clicked.connect(self._export_config_json)

        import_btn = QPushButton("Import Config JSON")
        import_btn.setObjectName("SecondaryButton")
        import_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        import_btn.clicked.connect(self._import_config_json)

        bottom_row.addWidget(remove_btn)
        bottom_row.addStretch(1)
        bottom_row.addWidget(export_btn)
        bottom_row.addWidget(import_btn)
        layout.addLayout(bottom_row)

        v.addWidget(panel)
        v.addStretch()
        return self._wrap_scroll(page)

    # --- Page 3: Settings (Multi-API Switcher + Custom API + Auto Model Scanner) ---
    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(22, 20, 22, 20)
        v.setSpacing(14)

        title = QLabel("API Providers, Model Scanner & System Settings")
        title.setObjectName("PageHeading")
        title.setWordWrap(True)
        v.addWidget(title)

        # 1. Saved API Profiles List (Switch Anytime)
        prof_panel, pf_layout = self._make_panel()
        pf_head = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        pf_head.setSpacing(8)
        self._responsive_rows.append(pf_head)
        pf_title_col = QVBoxLayout()
        pf_title_col.addWidget(self._label("Saved API Providers (Switch Anytime)", "RowTitle"))
        self.active_banner_lbl = self._label("", "ModelReason")
        pf_title_col.addWidget(self.active_banner_lbl)

        new_custom_btn = QPushButton("+ Add Custom API")
        new_custom_btn.setObjectName("SecondaryButton")
        new_custom_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        new_custom_btn.clicked.connect(self._start_new_custom_profile)
        pf_head.addLayout(pf_title_col, 1)
        pf_head.addWidget(new_custom_btn)
        pf_layout.addLayout(pf_head)
        pf_layout.addSpacing(10)

        self.profiles_list = QListWidget()
        self.profiles_list.setObjectName("DictList")
        self.profiles_list.setMinimumHeight(112)
        self.profiles_list.setMaximumHeight(156)
        self.profiles_list.itemClicked.connect(self._on_profile_item_clicked)
        self.profiles_list.itemDoubleClicked.connect(self._use_selected_profile)
        pf_layout.addWidget(self.profiles_list)
        pf_layout.addSpacing(8)

        pf_actions = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        pf_actions.setSpacing(8)
        self._responsive_rows.append(pf_actions)
        use_prof_btn = QPushButton("Switch to Selected API")
        use_prof_btn.setObjectName("PrimaryButton")
        use_prof_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        use_prof_btn.clicked.connect(self._use_selected_profile)

        up_btn = QPushButton("Move Up")
        up_btn.setObjectName("SecondaryButton")
        up_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        up_btn.clicked.connect(lambda: self._move_selected_profile(-1))

        down_btn = QPushButton("Move Down")
        down_btn.setObjectName("SecondaryButton")
        down_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        down_btn.clicked.connect(lambda: self._move_selected_profile(1))

        del_prof_btn = QPushButton("Delete")
        del_prof_btn.setObjectName("SecondaryButton")
        del_prof_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        del_prof_btn.clicked.connect(self._delete_selected_profile)

        pf_actions.addWidget(use_prof_btn)
        pf_actions.addWidget(up_btn)
        pf_actions.addWidget(down_btn)
        pf_actions.addWidget(del_prof_btn)
        pf_actions.addStretch(1)
        pf_layout.addLayout(pf_actions)
        pf_layout.addSpacing(10)
        pf_layout.addWidget(self._make_divider())

        backup_row = QWidget()
        bk_layout = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        bk_layout.setContentsMargins(0, 10, 0, 8)
        bk_layout.setSpacing(10)
        backup_row.setLayout(bk_layout)
        self._responsive_rows.append(bk_layout)

        bk_t = QVBoxLayout()
        bk_t.setSpacing(2)
        bk_t.addWidget(self._label("First Backup Fallback API", "RowTitle"))
        bk_t.addWidget(
            self._label(
                "Tried first if your primary API fails, hits rate limit, or times out.",
                "RowSub",
            )
        )
        self.backup_combo = self._make_combo()
        self.backup_combo.currentIndexChanged.connect(self._emit_config)
        bk_layout.addLayout(bk_t, 1)
        bk_layout.addWidget(self.backup_combo)
        pf_layout.addWidget(backup_row)
        pf_layout.addWidget(self._make_divider())

        r_chain, self.sw_fallback_chain = self._make_toggle_row(
            "Ordered Auto-Fallback Chain (Try All Saved APIs)",
            "If both primary and first backup fail, tries remaining saved APIs one after another.",
            accent="#30A46C",
        )
        self.sw_fallback_chain.toggled.connect(self._emit_config)
        pf_layout.addWidget(r_chain)

        v.addWidget(prof_panel)

        # 2. API Profile Editor & Auto Model Scanner
        api_panel, ap_layout = self._make_panel()
        ap_layout.addWidget(self._label("Configure Selected / New API Provider", "RowTitle"))
        ap_layout.addSpacing(10)

        # Profile Name + Provider Type
        meta_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        meta_row.setSpacing(8)
        self._responsive_rows.append(meta_row)

        self.profile_name_input = QLineEdit()
        self.profile_name_input.setPlaceholderText("Provider Name (e.g. Newmesh, OpenRouter, Gemini)")

        self.provider_type_combo = self._make_combo()
        self.provider_type_combo.addItem("Google Gemini (Official)", "gemini")
        self.provider_type_combo.addItem("Custom API (OpenAI-Compatible)", "custom_openai")
        self.provider_type_combo.currentIndexChanged.connect(self._on_provider_type_changed)

        meta_row.addWidget(self.profile_name_input, 1)
        meta_row.addWidget(self.provider_type_combo)
        ap_layout.addLayout(meta_row)
        ap_layout.addSpacing(8)

        # Custom Endpoint URL & Audio Protocol (shown for custom_openai)
        self.custom_fields_box = QWidget()
        cf_layout = QVBoxLayout(self.custom_fields_box)
        cf_layout.setContentsMargins(0, 0, 0, 8)
        cf_layout.setSpacing(8)

        url_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        url_row.setSpacing(8)
        self._responsive_rows.append(url_row)
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("API Endpoint / Base URL (e.g. https://openrouter.ai/api/v1)")

        self.audio_proto_combo = self._make_combo()
        self.audio_proto_combo.addItem("Audio Mode: Auto-Detect", "auto")
        self.audio_proto_combo.addItem("Chat input_audio (Gemini / GPT-4o)", "chat_input_audio")
        self.audio_proto_combo.addItem("Whisper (/audio/transcriptions)", "whisper_multipart")

        url_row.addWidget(self.base_url_input, 1)
        url_row.addWidget(self.audio_proto_combo)
        cf_layout.addLayout(url_row)
        ap_layout.addWidget(self.custom_fields_box)

        # Secret Key + Show/Hide + Save & Scan
        key_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        key_row.setSpacing(8)
        self._responsive_rows.append(key_row)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("Paste API / Secret Key (encrypted with Windows DPAPI)...")

        self.show_key_btn = QPushButton("Show")
        self.show_key_btn.setObjectName("SecondaryButton")
        self.show_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.show_key_btn.clicked.connect(self._toggle_key_visibility)

        self.verify_btn = QPushButton("Save & Scan Models")
        self.verify_btn.setObjectName("PrimaryButton")
        self.verify_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.verify_btn.clicked.connect(self._trigger_scan_profile)

        key_row.addWidget(self.api_key_input, 1)
        key_row.addWidget(self.show_key_btn)
        key_row.addWidget(self.verify_btn)
        ap_layout.addLayout(key_row)
        ap_layout.addSpacing(10)

        self.model_reason_lbl = QLabel("")
        self.model_reason_lbl.setObjectName("ModelReason")
        self.model_reason_lbl.setWordWrap(True)
        ap_layout.addWidget(self.model_reason_lbl)
        ap_layout.addSpacing(10)
        ap_layout.addWidget(self._make_divider())
        ap_layout.addSpacing(10)

        # Scanned Models Click-to-Select List + Manual Override
        ap_layout.addWidget(self._label("Scanned Models (Click any model below to select it)", "RowTitle"))
        ap_layout.addSpacing(6)

        self.scanned_models_list = QListWidget()
        self.scanned_models_list.setObjectName("DictList")
        self.scanned_models_list.setMinimumHeight(110)
        self.scanned_models_list.setMaximumHeight(160)
        self.scanned_models_list.itemClicked.connect(self._on_scanned_model_clicked)
        ap_layout.addWidget(self.scanned_models_list)
        ap_layout.addSpacing(8)

        manual_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        manual_row.setSpacing(8)
        self._responsive_rows.append(manual_row)
        self.manual_model_input = QLineEdit()
        self.manual_model_input.setPlaceholderText("Or enter custom model ID manually (e.g. google/gemini-3.8-flash)")
        apply_model_btn = QPushButton("Use Model ID")
        apply_model_btn.setObjectName("SecondaryButton")
        apply_model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        apply_model_btn.clicked.connect(self._apply_manual_model)
        manual_row.addWidget(self.manual_model_input, 1)
        manual_row.addWidget(apply_model_btn)
        ap_layout.addLayout(manual_row)

        v.addWidget(api_panel)

        # 3. Audio, HUD & Windows Preferences
        sys_panel, sp_layout = self._make_panel()

        mic_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        mic_row.setContentsMargins(0, 6, 0, 10)
        mic_row.setSpacing(10)
        self._responsive_rows.append(mic_row)
        mic_t = QVBoxLayout()
        mic_t.addWidget(self._label("Microphone Input", "RowTitle"))
        mic_t.addWidget(self._label("Auto follows Windows default & newly connected Bluetooth headsets.", "RowSub"))
        mic_ctrl = QHBoxLayout()
        mic_ctrl.setSpacing(6)
        self.mic_combo = self._make_combo()
        self.mic_combo.currentIndexChanged.connect(self._emit_config)
        refresh_mic_btn = QPushButton("Refresh")
        refresh_mic_btn.setObjectName("SecondaryButton")
        refresh_mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh_mic_btn.clicked.connect(self.refresh_mics_requested.emit)
        mic_ctrl.addWidget(self.mic_combo, 1)
        mic_ctrl.addWidget(refresh_mic_btn)
        mic_row.addLayout(mic_t, 1)
        mic_row.addLayout(mic_ctrl)
        sp_layout.addLayout(mic_row)
        sp_layout.addWidget(self._make_divider())

        hud_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        hud_row.setContentsMargins(0, 10, 0, 10)
        hud_row.setSpacing(10)
        self._responsive_rows.append(hud_row)
        hud_t = QVBoxLayout()
        hud_t.addWidget(self._label("Floating Wave HUD Position", "RowTitle"))
        hud_t.addWidget(self._label("Choose where the compact text-free HUD appears.", "RowSub"))
        self.hud_pos_combo = self._make_combo()
        self.hud_pos_combo.addItem("Bottom-Center (Above Taskbar)", "bottom_center")
        self.hud_pos_combo.addItem("Top-Center", "top_center")
        self.hud_pos_combo.addItem("Near Mouse Cursor", "near_cursor")
        self.hud_pos_combo.currentIndexChanged.connect(self._emit_config)
        hud_row.addLayout(hud_t, 1)
        hud_row.addWidget(self.hud_pos_combo)
        sp_layout.addLayout(hud_row)
        sp_layout.addWidget(self._make_divider())

        style_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        style_row.setContentsMargins(0, 10, 0, 10)
        style_row.setSpacing(10)
        self._responsive_rows.append(style_row)
        st_t = QVBoxLayout()
        st_t.addWidget(self._label("Floating Voice-Reactive HUD Style", "RowTitle"))
        st_t.addWidget(self._label("Pick your favorite text-free visual wave design and preview live.", "RowSub"))
        st_ctrl = QHBoxLayout()
        st_ctrl.setSpacing(6)
        self.hud_style_combo = self._make_combo()
        for sid, (sname, _, _) in HUD_STYLES.items():
            self.hud_style_combo.addItem(sname, sid)
        self.hud_style_combo.currentIndexChanged.connect(self._emit_config)
        preview_hud_btn = QPushButton("Preview")
        preview_hud_btn.setObjectName("SecondaryButton")
        preview_hud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        preview_hud_btn.clicked.connect(self.preview_hud_requested.emit)
        st_ctrl.addWidget(self.hud_style_combo, 1)
        st_ctrl.addWidget(preview_hud_btn)
        style_row.addLayout(st_t, 1)
        style_row.addLayout(st_ctrl)
        sp_layout.addLayout(style_row)
        sp_layout.addWidget(self._make_divider())

        th_row = QBoxLayout(QBoxLayout.Direction.LeftToRight)
        th_row.setContentsMargins(0, 10, 0, 10)
        th_row.setSpacing(10)
        self._responsive_rows.append(th_row)
        th_t = QVBoxLayout()
        th_t.addWidget(self._label("Appearance Theme", "RowTitle"))
        th_t.addWidget(self._label("Obsidian Dark, Crisp Light, or Match Windows System Theme.", "RowSub"))
        self.theme_combo = self._make_combo()
        self.theme_combo.addItem("Obsidian Dark", "obsidian")
        self.theme_combo.addItem("Crisp Light", "light")
        self.theme_combo.addItem("Match Windows System", "system")
        self.theme_combo.currentIndexChanged.connect(self._emit_config)
        th_row.addLayout(th_t, 1)
        th_row.addWidget(self.theme_combo)
        sp_layout.addLayout(th_row)
        sp_layout.addWidget(self._make_divider())

        r_trim, self.sw_trim = self._make_toggle_row(
            "Smart Noise Gate & Silence Trimming",
            "Trims quiet edges & long pauses before sending to API for faster replies.",
            accent="#30A46C",
        )
        self.sw_trim.toggled.connect(self._emit_config)
        sp_layout.addWidget(r_trim)
        sp_layout.addWidget(self._make_divider())

        r_comp, self.sw_compress = self._make_toggle_row(
            "Smart Audio Compression (Fast Pipeline)",
            "Compresses audio in RAM (~84% smaller MP3) for much faster uploads on longer speech.",
            accent="#30A46C",
        )
        self.sw_compress.toggled.connect(self._emit_config)
        sp_layout.addWidget(r_comp)
        sp_layout.addWidget(self._make_divider())

        r_cue, self.sw_cue = self._make_toggle_row(
            "Soft Start / Stop Sound Cue",
            "Subtle low-volume chime when dictation starts and stops.",
        )
        self.sw_cue.toggled.connect(self._emit_config)
        sp_layout.addWidget(r_cue)
        sp_layout.addWidget(self._make_divider())

        r_boot, self.sw_boot = self._make_toggle_row(
            "Start with Windows",
            "Launch TomFlow quietly in the System Tray on Windows startup.",
            accent="#30A46C",
        )
        self.sw_boot.toggled.connect(self._emit_config)
        sp_layout.addWidget(r_boot)

        v.addWidget(sys_panel)
        v.addStretch()
        return self._wrap_scroll(page)

    def _label(self, text: str, obj_name: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName(obj_name)
        lbl.setWordWrap(True)
        return lbl

    def _switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, btn in enumerate(self._nav_buttons):
            btn.setChecked(i == index)
        for i, tbtn in enumerate(self._top_nav_buttons):
            tbtn.setChecked(i == index)

    def _set_activation_mode(self, mode: str) -> None:
        self.cfg.activation_mode = mode
        self.hold_btn.setChecked(mode == "hold")
        self.toggle_btn.setChecked(mode == "toggle")
        self.config_changed.emit(self.cfg)

    def _start_capture(self, target: str) -> None:
        if target == "dictate":
            self.hk_dictate_btn.setText("Press Keys...")
        else:
            self.hk_translate_btn.setText("Press Keys...")
        self.record_hotkey_requested.emit(target)

    def finish_hotkey_capture(self, target: str, combo_str: str) -> None:
        if target == "dictate":
            self.cfg.dictate_hotkey = combo_str
            self.hk_dictate_btn.setText("Change")
        else:
            self.cfg.translate_hotkey = combo_str
            self.hk_translate_btn.setText("Change")
        self.dictate_keycaps.set_combo(self.cfg.dictate_hotkey)
        self.hk_dictate_caps.set_combo(self.cfg.dictate_hotkey)
        self.hk_translate_caps.set_combo(self.cfg.translate_hotkey)
        self.config_changed.emit(self.cfg)

    def _reset_hotkeys(self) -> None:
        self.cfg.dictate_hotkey = "ctrl+space"
        self.cfg.translate_hotkey = "ctrl+alt+space"
        self.dictate_keycaps.set_combo(self.cfg.dictate_hotkey)
        self.hk_dictate_caps.set_combo(self.cfg.dictate_hotkey)
        self.hk_translate_caps.set_combo(self.cfg.translate_hotkey)
        self.config_changed.emit(self.cfg)

    def _add_dict_word(self) -> None:
        word = self.dict_input.text().strip()
        if not word:
            return
        if word not in self.cfg.custom_dictionary:
            self.cfg.custom_dictionary.append(word)
            self._populate_dict_list()
            self.config_changed.emit(self.cfg)
        self.dict_input.clear()

    def _remove_dict_word(self) -> None:
        row = self.dict_list.currentRow()
        if 0 <= row < len(self.cfg.custom_dictionary):
            self.cfg.custom_dictionary.pop(row)
            self._populate_dict_list()
            self.config_changed.emit(self.cfg)

    def _populate_dict_list(self) -> None:
        self.dict_list.clear()
        for word in self.cfg.custom_dictionary:
            self.dict_list.addItem(QListWidgetItem(word))

    def _export_config_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Export TomFlow Config", "tomflow_config.json", "JSON (*.json)")
        if path:
            Path(path).write_text(json.dumps(self.cfg.to_export_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    def _import_config_json(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Import TomFlow Config", "", "JSON (*.json)")
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.cfg.apply_import_dict(data)
            self.sync_from_config(self.cfg, self._mic_names)
            self.config_changed.emit(self.cfg)
        except Exception as exc:
            QMessageBox.warning(self, "Import Failed", f"Could not import config file: {exc}")

    # --- Profile Management & Scanner Handlers ---
    def _refresh_profiles_ui(self) -> None:
        profiles = self.cfg.get_profiles()
        active_prof = self.cfg.get_active_profile()
        fallbacks = self.cfg.get_fallback_candidates()
        fb_rank = {p.id: idx + 2 for idx, p in enumerate(fallbacks)}

        self.profiles_list.clear()
        selected_row = 0
        for idx, p in enumerate(profiles):
            is_active = p.id == active_prof.id
            if is_active:
                tag = "#1 Active"
            elif p.id in fb_rank:
                tag = f"#{fb_rank[p.id]} Fallback"
            else:
                tag = "Saved"
            kind = "Custom API" if p.provider_type == "custom_openai" else "Google Gemini"
            key_state = "Key set" if p.api_key else "No key"
            label = f"[{tag}]  {p.name}  ·  {kind}  ·  Model: {p.active_model()}  ({key_state})"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, p.id)
            self.profiles_list.addItem(item)
            if p.id == self._editing_profile_id:
                selected_row = idx

        if self.profiles_list.count() > 0:
            self.profiles_list.setCurrentRow(selected_row)

        kind_lbl = active_prof.base_url or "Official Gemini"
        chain_count = len(fallbacks)
        chain_txt = f" · {chain_count} Fallback Ready" if chain_count > 0 else ""
        self.active_banner_lbl.setText(
            f"Active: {active_prof.name} ({kind_lbl}) · Model: {active_prof.active_model()}{chain_txt}"
        )
        sb_backup = f"\nFallbacks: {chain_count} ready" if chain_count > 0 else ""
        self.sidebar_active_lbl.setText(
            f"API: {active_prof.name}\nModel: {active_prof.active_model()}{sb_backup}"
        )

        self.backup_combo.blockSignals(True)
        self.backup_combo.clear()
        self.backup_combo.addItem("Auto Order (Next Saved API)", "")
        for p in profiles:
            if p.id == active_prof.id:
                continue
            key_hint = "" if p.api_key else " (No key)"
            self.backup_combo.addItem(f"{p.name} · {p.active_model()}{key_hint}", p.id)
        bk_idx = self.backup_combo.findData(self.cfg.backup_profile_id)
        self.backup_combo.setCurrentIndex(max(0, bk_idx))
        self.backup_combo.blockSignals(False)

    def _load_profile_into_editor(self, profile: ApiProfile) -> None:
        self._editing_profile_id = profile.id
        self.profile_name_input.setText(profile.name)
        self.provider_type_combo.blockSignals(True)
        self.provider_type_combo.setCurrentIndex(
            max(0, self.provider_type_combo.findData(profile.provider_type))
        )
        self.provider_type_combo.blockSignals(False)

        self.base_url_input.setText(profile.base_url)
        self.audio_proto_combo.setCurrentIndex(
            max(0, self.audio_proto_combo.findData(profile.audio_protocol))
        )
        self.api_key_input.setText(profile.api_key)
        self.custom_fields_box.setVisible(profile.provider_type == "custom_openai")

        self.model_reason_lbl.setStyleSheet("color: #30A46C;")
        self.model_reason_lbl.setText(profile.model_reason)
        self._populate_scanned_models(profile)

    def _populate_scanned_models(self, profile: ApiProfile) -> None:
        self.scanned_models_list.clear()
        active_m = profile.active_model()

        auto_item = QListWidgetItem(f"Auto (Recommended: {profile.resolved_model})")
        auto_item.setData(Qt.ItemDataRole.UserRole, "auto")
        self.scanned_models_list.addItem(auto_item)

        sel_row = 0 if profile.selected_model == "auto" else -1
        for m in profile.available_models:
            suffix = "  [Recommended]" if m == profile.resolved_model else ""
            item = QListWidgetItem(f"{m}{suffix}")
            item.setData(Qt.ItemDataRole.UserRole, m)
            self.scanned_models_list.addItem(item)
            if profile.selected_model == m:
                sel_row = self.scanned_models_list.count() - 1

        if sel_row >= 0:
            self.scanned_models_list.setCurrentRow(sel_row)
        self.manual_model_input.setText("" if profile.selected_model == "auto" else active_m)

    def _on_profile_item_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.ItemDataRole.UserRole)
        for p in self.cfg.get_profiles():
            if p.id == pid:
                self._load_profile_into_editor(p)
                break

    def _use_selected_profile(self, _item: QListWidgetItem | None = None) -> None:
        item = self.profiles_list.currentItem()
        if item is None:
            return
        pid = item.data(Qt.ItemDataRole.UserRole)
        self.cfg.active_profile_id = pid
        prof = self.cfg.get_active_profile()
        self._load_profile_into_editor(prof)
        self._refresh_profiles_ui()
        self.config_changed.emit(self.cfg)

    def _start_new_custom_profile(self) -> None:
        new_id = f"custom-{str(uuid.uuid4())[:6]}"
        fresh = ApiProfile(
            id=new_id,
            name="Custom API",
            provider_type="custom_openai",
            base_url="",
            audio_protocol="auto",
            selected_model="auto",
            resolved_model="",
            model_reason="Enter Endpoint URL + Secret Key, then click Save & Scan Models.",
            available_models=[],
        )
        self._load_profile_into_editor(fresh)
        self.profile_name_input.setFocus()
        self.profile_name_input.selectAll()

    def _move_selected_profile(self, delta: int) -> None:
        item = self.profiles_list.currentItem()
        if item is None:
            return
        pid = item.data(Qt.ItemDataRole.UserRole)
        if self.cfg.move_profile(pid, delta):
            self._editing_profile_id = pid
            self._refresh_profiles_ui()
            self.config_changed.emit(self.cfg)

    def _delete_selected_profile(self) -> None:
        item = self.profiles_list.currentItem()
        if item is None:
            return
        if len(self.cfg.get_profiles()) <= 1:
            QMessageBox.information(self, "TomFlow", "At least one API provider profile must remain.")
            return
        pid = item.data(Qt.ItemDataRole.UserRole)
        self.cfg.delete_profile(pid)
        active = self.cfg.get_active_profile()
        self._load_profile_into_editor(active)
        self._refresh_profiles_ui()
        self.config_changed.emit(self.cfg)

    def _on_provider_type_changed(self) -> None:
        ptype = self.provider_type_combo.currentData() or "gemini"
        self.custom_fields_box.setVisible(ptype == "custom_openai")

    def _toggle_key_visibility(self) -> None:
        if self.api_key_input.echoMode() == QLineEdit.EchoMode.Password:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.show_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.show_key_btn.setText("Show")

    def _trigger_scan_profile(self) -> None:
        ptype = self.provider_type_combo.currentData() or "gemini"
        name = self.profile_name_input.text().strip() or ("Custom API" if ptype == "custom_openai" else "Google Gemini")
        raw_key = self.api_key_input.text().strip()
        base_url = self.base_url_input.text().strip() if ptype == "custom_openai" else ""
        audio_proto = self.audio_proto_combo.currentData() or "auto"

        # Reuse existing profile metadata if updating an existing ID
        existing = next((p for p in self.cfg.get_profiles() if p.id == self._editing_profile_id), None)
        draft = ApiProfile(
            id=self._editing_profile_id,
            name=name,
            provider_type=ptype,
            base_url=base_url,
            audio_protocol=audio_proto,
            selected_model=existing.selected_model if existing else "auto",
            resolved_model=existing.resolved_model if existing else "",
            model_reason=existing.model_reason if existing else "",
            available_models=list(existing.available_models) if existing else [],
        )
        draft.api_key = raw_key

        self.verify_btn.setEnabled(False)
        self.verify_btn.setText("Scanning...")
        self.model_reason_lbl.setStyleSheet("")
        self.model_reason_lbl.setText("Scanning endpoint models and verifying best match...")
        self.scan_profile_requested.emit(draft, raw_key)

    def on_profile_scanned(
        self,
        profile: ApiProfile,
        ok: bool,
        resolved_model: str,
        models: list[str],
        reason: str,
        error: str,
    ) -> None:
        self.verify_btn.setEnabled(True)
        self.verify_btn.setText("Save & Scan Models")

        if ok:
            profile.available_models = models
            profile.resolved_model = resolved_model
            profile.selected_model = "auto"
            profile.model_reason = reason
            self.cfg.upsert_profile(profile, make_active=True)
            self._load_profile_into_editor(profile)
            self._refresh_profiles_ui()
            self.model_reason_lbl.setStyleSheet("color: #30A46C;")
            self.model_reason_lbl.setText(reason)
            self.config_changed.emit(self.cfg)
        else:
            # Still save draft if user typed a valid manual model or wants to keep URL
            self.model_reason_lbl.setStyleSheet("color: #E5484D;")
            self.model_reason_lbl.setText(f"Scan failed: {error}")

    def _on_scanned_model_clicked(self, item: QListWidgetItem) -> None:
        model_val = item.data(Qt.ItemDataRole.UserRole)
        prof = next((p for p in self.cfg.get_profiles() if p.id == self._editing_profile_id), None)
        if prof is None:
            return
        prof.selected_model = model_val
        self.cfg.upsert_profile(prof, make_active=True)
        self.manual_model_input.setText("" if model_val == "auto" else str(model_val))
        if model_val == "auto":
            self.model_reason_lbl.setStyleSheet("color: #30A46C;")
            self.model_reason_lbl.setText(prof.model_reason)
        else:
            self.model_reason_lbl.setStyleSheet("color: #30A46C;")
            self.model_reason_lbl.setText(f"Selected model: {model_val}")
        self._refresh_profiles_ui()
        self.config_changed.emit(self.cfg)

    def _apply_manual_model(self) -> None:
        model_id = self.manual_model_input.text().strip()
        if not model_id:
            return
        ptype = self.provider_type_combo.currentData() or "gemini"
        name = self.profile_name_input.text().strip() or ("Custom API" if ptype == "custom_openai" else "Google Gemini")
        raw_key = self.api_key_input.text().strip()
        base_url = self.base_url_input.text().strip() if ptype == "custom_openai" else ""
        audio_proto = self.audio_proto_combo.currentData() or "auto"

        existing = next((p for p in self.cfg.get_profiles() if p.id == self._editing_profile_id), None)
        avail = list(existing.available_models) if existing else []
        if model_id not in avail:
            avail.insert(0, model_id)

        prof = ApiProfile(
            id=self._editing_profile_id,
            name=name,
            provider_type=ptype,
            base_url=base_url,
            audio_protocol=audio_proto,
            selected_model=model_id,
            resolved_model=model_id,
            model_reason=f"Manual model active: {model_id}",
            available_models=avail,
        )
        if raw_key:
            prof.api_key = raw_key
        elif existing:
            prof.encrypted_api_key = existing.encrypted_api_key

        self.cfg.upsert_profile(prof, make_active=True)
        self._load_profile_into_editor(prof)
        self._refresh_profiles_ui()
        self.config_changed.emit(self.cfg)

    def _populate_mics_combo(self, mic_names: list[str]) -> None:
        self._mic_names = mic_names
        self.mic_combo.blockSignals(True)
        self.mic_combo.clear()
        self.mic_combo.addItem("Auto (Follow Windows / Bluetooth Default)", "auto")
        for name in mic_names:
            self.mic_combo.addItem(name, name)
        idx = self.mic_combo.findData(self.cfg.mic_device_name)
        self.mic_combo.setCurrentIndex(max(0, idx))
        self.mic_combo.blockSignals(False)

    def sync_from_config(self, cfg: TomFlowConfig, mic_names: list[str]) -> None:
        self.cfg = cfg
        widgets = [
            self.accent_combo,
            self.number_combo,
            self.hud_pos_combo,
            self.hud_style_combo,
            self.theme_combo,
            self.mic_combo,
        ]
        for w in widgets:
            w.blockSignals(True)

        self.hold_btn.setChecked(cfg.activation_mode == "hold")
        self.toggle_btn.setChecked(cfg.activation_mode == "toggle")
        self.dictate_keycaps.set_combo(cfg.dictate_hotkey)
        self.hk_dictate_caps.set_combo(cfg.dictate_hotkey)
        self.hk_translate_caps.set_combo(cfg.translate_hotkey)

        self.sw_punct.setChecked(cfg.auto_punctuation)
        self.sw_banglish.setChecked(cfg.banglish_mode)
        self.sw_polish.setChecked(cfg.smart_polish)
        self.sw_restore.setChecked(cfg.restore_clipboard)
        self.sw_trim.setChecked(cfg.silence_trim)
        self.sw_compress.setChecked(cfg.smart_compression)
        self.sw_cue.setChecked(cfg.sound_cue)
        self.sw_boot.setChecked(cfg.start_on_boot)
        self.sw_fallback_chain.setChecked(cfg.auto_fallback_chain)

        self.accent_combo.setCurrentIndex(max(0, self.accent_combo.findData(cfg.accent_tuning)))
        self.number_combo.setCurrentIndex(max(0, self.number_combo.findData(cfg.number_format)))
        self.hud_pos_combo.setCurrentIndex(max(0, self.hud_pos_combo.findData(cfg.hud_position)))
        self.hud_style_combo.setCurrentIndex(max(0, self.hud_style_combo.findData(cfg.hud_style)))
        self.theme_combo.setCurrentIndex(max(0, self.theme_combo.findData(cfg.theme)))

        self._populate_dict_list()
        self._populate_mics_combo(mic_names)

        active_prof = cfg.get_active_profile()
        self._load_profile_into_editor(active_prof)
        self._refresh_profiles_ui()

        for w in widgets:
            w.blockSignals(False)

        self.apply_theme(cfg.resolved_theme())

    def _emit_config(self) -> None:
        self.cfg.auto_punctuation = self.sw_punct.isChecked()
        self.cfg.banglish_mode = self.sw_banglish.isChecked()
        self.cfg.smart_polish = self.sw_polish.isChecked()
        self.cfg.restore_clipboard = self.sw_restore.isChecked()
        self.cfg.silence_trim = self.sw_trim.isChecked()
        self.cfg.smart_compression = self.sw_compress.isChecked()
        self.cfg.sound_cue = self.sw_cue.isChecked()
        self.cfg.start_on_boot = self.sw_boot.isChecked()
        self.cfg.auto_fallback_chain = self.sw_fallback_chain.isChecked()

        self.cfg.accent_tuning = self.accent_combo.currentData() or "standard_bd"
        self.cfg.number_format = self.number_combo.currentData() or "bn"
        self.cfg.hud_position = self.hud_pos_combo.currentData() or "bottom_center"
        self.cfg.hud_style = self.hud_style_combo.currentData() or "capsule_wave"
        self.cfg.theme = self.theme_combo.currentData() or "obsidian"
        self.cfg.mic_device_name = self.mic_combo.currentData() or "auto"
        self.cfg.backup_profile_id = self.backup_combo.currentData() or ""

        self._refresh_profiles_ui()
        self.apply_theme(self.cfg.resolved_theme())
        self.config_changed.emit(self.cfg)

    def set_mic_level(self, level: float) -> None:
        self.mic_meter.setValue(int(max(0.0, min(1.0, level)) * 100))

    def set_test_result(self, text: str) -> None:
        self.test_btn.setEnabled(True)
        self.test_btn.setText("3s Quick Voice Test")
        self.test_output_lbl.setText(text)

    def set_test_running(self) -> None:
        self.test_btn.setEnabled(False)
        self.test_btn.setText("Listening (3s)...")
        self.test_output_lbl.setText("Speak Bangla or Banglish now...")

    def set_minimize_notice_callback(self, cb: Callable[[], None]) -> None:
        self._on_minimize_notice = cb

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
        if not self._noticed_tray and self._on_minimize_notice:
            self._noticed_tray = True
            self._on_minimize_notice()

    def _apply_app_palette(self, is_dark: bool) -> None:
        app = QApplication.instance()
        if app is None:
            return
        pal = QPalette()
        if is_dark:
            pal.setColor(QPalette.ColorRole.Window, QColor("#111317"))
            pal.setColor(QPalette.ColorRole.WindowText, QColor("#E6E8EC"))
            pal.setColor(QPalette.ColorRole.Base, QColor("#14171D"))
            pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#181B21"))
            pal.setColor(QPalette.ColorRole.Text, QColor("#E6E8EC"))
            pal.setColor(QPalette.ColorRole.Button, QColor("#181B21"))
            pal.setColor(QPalette.ColorRole.ButtonText, QColor("#E6E8EC"))
            pal.setColor(QPalette.ColorRole.Highlight, QColor("#E5484D"))
            pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#181B21"))
            pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#E6E8EC"))
        else:
            pal.setColor(QPalette.ColorRole.Window, QColor("#F8FAFC"))
            pal.setColor(QPalette.ColorRole.WindowText, QColor("#1E293B"))
            pal.setColor(QPalette.ColorRole.Base, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.AlternateBase, QColor("#F1F5F9"))
            pal.setColor(QPalette.ColorRole.Text, QColor("#1E293B"))
            pal.setColor(QPalette.ColorRole.Button, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.ButtonText, QColor("#1E293B"))
            pal.setColor(QPalette.ColorRole.Highlight, QColor("#E5484D"))
            pal.setColor(QPalette.ColorRole.HighlightedText, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.ToolTipBase, QColor("#FFFFFF"))
            pal.setColor(QPalette.ColorRole.ToolTipText, QColor("#1E293B"))
        app.setPalette(pal)

    def apply_theme(self, theme: str) -> None:
        is_dark = theme == "obsidian"
        for t in self._toggles:
            t.set_dark_mode(is_dark)

        self._apply_app_palette(is_dark)
        self._apply_win32_titlebar_theme(is_dark)

        if is_dark:
            bg = "#111317"
            sidebar_bg = "#14171D"
            panel_bg = "#181B21"
            border = "#272B35"
            ink = "#E6E8EC"
            heading_ink = "#F4F4F6"
            muted = "#949BA4"
            input_bg = "#111317"
            nav_hover = "#1F232B"
            nav_active = "#222630"
            keycap_bg = "#20242C"
            scroll_thumb = "#2E3340"
        else:
            bg = "#F8FAFC"
            sidebar_bg = "#F1F5F9"
            panel_bg = "#FFFFFF"
            border = "#E2E8F0"
            ink = "#1E293B"
            heading_ink = "#0F172A"
            muted = "#64748B"
            input_bg = "#F8FAFC"
            nav_hover = "#E2E8F0"
            nav_active = "#FFFFFF"
            keycap_bg = "#F1F5F9"
            scroll_thumb = "#CBD5E1"

        font_stack = '"Segoe UI", "Nirmala UI", "Noto Sans Bengali", "Kalpurush", sans-serif'

        self.setStyleSheet(
            f"""
            QMainWindow,
            QWidget#RootCanvas,
            QWidget#MainViewport,
            QStackedWidget#MainViewport,
            QScrollArea#PageScroll,
            QWidget#ScrollViewport,
            QWidget#ScrollPage {{
                background-color: {bg};
                color: {ink};
                font-family: {font_stack};
                font-size: 13px;
                font-weight: 400;
            }}
            QFrame#Sidebar {{
                background-color: {sidebar_bg};
                border-right: 1px solid {border};
            }}
            QFrame#TopNavBar {{
                background-color: {sidebar_bg};
                border-bottom: 1px solid {border};
            }}
            QLabel#BrandTitle {{
                font-size: 16px;
                font-weight: 600;
                color: {heading_ink};
            }}
            QLabel#SidebarActive {{
                font-size: 11px;
                font-weight: 500;
                color: #30A46C;
            }}
            QLabel#SidebarFooter {{
                font-size: 11px;
                font-weight: 400;
                color: {muted};
                line-height: 1.4;
            }}
            QPushButton#NavButton {{
                text-align: left;
                padding: 8px 12px;
                border-radius: 8px;
                border: 1px solid transparent;
                color: {muted};
                font-weight: 500;
                background-color: transparent;
            }}
            QPushButton#NavButton:hover {{
                background-color: {nav_hover};
                color: {ink};
            }}
            QPushButton#NavButton:checked {{
                background-color: {nav_active};
                border: 1px solid {border};
                color: {heading_ink};
                font-weight: 600;
            }}
            QPushButton#TopNavButton {{
                padding: 6px 10px;
                border-radius: 6px;
                border: 1px solid transparent;
                color: {muted};
                font-size: 12px;
                font-weight: 500;
                background-color: transparent;
            }}
            QPushButton#TopNavButton:checked {{
                background-color: {nav_active};
                border: 1px solid {border};
                color: {heading_ink};
            }}
            QFrame#Panel {{
                background-color: {panel_bg};
                border: 1px solid {border};
                border-radius: 10px;
            }}
            QFrame#Hairline {{
                background-color: {border};
                border: none;
            }}
            QLabel#PageHeading {{
                font-size: 17px;
                font-weight: 600;
                color: {heading_ink};
            }}
            QLabel#RowTitle {{
                font-size: 13px;
                font-weight: 500;
                color: {ink};
            }}
            QLabel#RowSub {{
                font-size: 12px;
                font-weight: 400;
                color: {muted};
            }}
            QLabel#ModelReason {{
                font-size: 12px;
                font-weight: 400;
                color: #30A46C;
            }}
            QLabel#Keycap {{
                background-color: {keycap_bg};
                border: 1px solid {border};
                border-bottom: 2px solid {border};
                border-radius: 6px;
                padding: 5px 11px;
                font-family: "Consolas", "JetBrains Mono", monospace;
                font-size: 12px;
                font-weight: 600;
                color: {heading_ink};
            }}
            QLabel#KeyPlus {{
                color: {muted};
                font-weight: 500;
            }}
            QFrame#SegmentedBox {{
                background-color: {input_bg};
                border: 1px solid {border};
                border-radius: 8px;
            }}
            QPushButton#SegButton {{
                padding: 6px 11px;
                border-radius: 6px;
                border: none;
                background-color: transparent;
                color: {muted};
                font-size: 12px;
                font-weight: 500;
            }}
            QPushButton#SegButton:checked {{
                background-color: {panel_bg};
                border: 1px solid {border};
                color: {heading_ink};
            }}
            QPushButton#PrimaryButton {{
                background-color: #E5484D;
                color: #FFFFFF;
                border: none;
                border-radius: 7px;
                padding: 8px 14px;
                font-weight: 600;
            }}
            QPushButton#PrimaryButton:hover {{
                background-color: #DC3E42;
            }}
            QPushButton#PrimaryButton:pressed {{
                background-color: #C73236;
            }}
            QPushButton#PrimaryButton:disabled {{
                background-color: {border};
                color: {muted};
            }}
            QPushButton#SecondaryButton {{
                background-color: {input_bg};
                color: {ink};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 7px 12px;
                font-weight: 500;
            }}
            QPushButton#SecondaryButton:hover {{
                background-color: {nav_hover};
            }}
            QPushButton#SecondaryButton:pressed {{
                background-color: {border};
            }}
            QLineEdit, QComboBox, QListWidget#DictList {{
                background-color: {input_bg};
                color: {ink};
                border: 1px solid {border};
                border-radius: 7px;
                padding: 7px 10px;
                font-weight: 400;
            }}
            QLineEdit:focus, QComboBox:focus {{
                border: 1px solid #E5484D;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 22px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {panel_bg};
                color: {ink};
                border: 1px solid {border};
                selection-background-color: {nav_hover};
                selection-color: {heading_ink};
                outline: 0;
            }}
            QListWidget#DictList::item {{
                padding: 5px 8px;
                border-radius: 5px;
            }}
            QListWidget#DictList::item:selected {{
                background-color: {nav_hover};
                color: {heading_ink};
            }}
            QProgressBar#MicMeter {{
                background-color: {input_bg};
                border: 1px solid {border};
                border-radius: 3px;
            }}
            QProgressBar#MicMeter::chunk {{
                background-color: #30A46C;
                border-radius: 3px;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 4px 2px 4px 0;
            }}
            QScrollBar::handle:vertical {{
                background: {scroll_thumb};
                border-radius: 4px;
                min-height: 24px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
                background: none;
            }}
            """
        )

        self.style().unpolish(self)
        self.style().polish(self)
        self.update()
