from __future__ import annotations

import copy
import sys
import threading
import time
from typing import Literal

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from audio_engine import (
    AudioRecorder,
    SAMPLE_RATE,
    encode_pcm_to_mp3,
    encode_pcm_to_wav,
    list_input_devices,
    play_soft_cue,
)
from config_store import ApiProfile, TomFlowConfig, load_config, save_config, set_windows_autostart
from gemini_engine import scan_profile_models, transcribe_audio_bytes, warm_up_active_clients
from hotkey_engine import HotkeyEngine, paste_text_at_cursor
from hud_widget import FloatingWaveHUD, HUD_STYLES
from main_window import TomFlowMainWindow
from make_icon import render_tomflow_pixmap


INSTANCE_KEY = "TomFlowSingleInstanceSocket"


class AppBridge(QObject):
    hotkey_start = Signal(str)
    hotkey_stop = Signal()
    hotkey_cancel = Signal()
    hotkey_captured = Signal(str, str)
    audio_level = Signal(float)
    transcription_done = Signal(int, str, bool, str, int)  # (seq, text, used_fallback, provider_name, latency_ms)
    transcription_empty = Signal(int)
    transcription_error = Signal(int, str)
    profile_scanned = Signal(object, bool, str, list, str, str)
    test_done = Signal(str)


class TomFlowController:
    def __init__(self, app: QApplication, start_minimized: bool = False) -> None:
        self.app = app
        self.app.setQuitOnLastWindowClosed(False)

        self.cfg: TomFlowConfig = load_config()
        self.recorder = AudioRecorder()
        self.hud = FloatingWaveHUD()
        self.bridge = AppBridge()
        self.active_mode: Literal["dictate", "translate_en"] = "dictate"
        self.paused = False
        self._is_processing = False
        self._session_seq = 0

        mic_names = list_input_devices()
        self.window = TomFlowMainWindow(self.cfg, mic_names)
        self.window.set_minimize_notice_callback(self._notify_minimized_to_tray)

        self.hotkeys = HotkeyEngine(
            on_start=lambda mode: self.bridge.hotkey_start.emit(mode),
            on_stop=lambda: self.bridge.hotkey_stop.emit(),
            on_cancel=lambda: self.bridge.hotkey_cancel.emit(),
            is_busy_cb=lambda: self.recorder.is_recording or self._is_processing,
        )
        self._apply_hotkey_config()
        self.hotkeys.start()

        self._setup_tray()
        self._apply_tray_menu_theme(self.cfg.resolved_theme())
        self._connect_signals()
        self.hud.configure_visuals(self.cfg.resolved_theme(), self.cfg.hud_position, self.cfg.hud_style)
        threading.Thread(target=warm_up_active_clients, args=(self.cfg,), daemon=True).start()

        if not start_minimized:
            self.window.show()

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(render_tomflow_pixmap(64)), self.app)
        self.tray.setToolTip("TomFlow — Bangla Voice Dictation")

        self.tray_menu = QMenu()
        open_act = QAction("Open TomFlow", self.tray_menu)
        open_act.triggered.connect(self.show_window)
        self.tray_menu.addAction(open_act)
        self.tray_menu.addSeparator()

        mode_group = QActionGroup(self.tray_menu)
        self.tray_hold_act = QAction("Hold to Talk", self.tray_menu, checkable=True)
        self.tray_toggle_act = QAction("Press to Toggle", self.tray_menu, checkable=True)
        mode_group.addAction(self.tray_hold_act)
        mode_group.addAction(self.tray_toggle_act)
        self.tray_hold_act.setChecked(self.cfg.activation_mode == "hold")
        self.tray_toggle_act.setChecked(self.cfg.activation_mode == "toggle")
        self.tray_hold_act.triggered.connect(lambda: self._tray_set_mode("hold"))
        self.tray_toggle_act.triggered.connect(lambda: self._tray_set_mode("toggle"))
        self.tray_menu.addAction(self.tray_hold_act)
        self.tray_menu.addAction(self.tray_toggle_act)

        self.tray_menu.addSeparator()
        self.tray_api_menu = QMenu("Switch API Provider", self.tray_menu)
        self.tray_menu.addMenu(self.tray_api_menu)
        self._rebuild_tray_api_menu()

        self.tray_hud_menu = QMenu("Floating HUD Style", self.tray_menu)
        self.tray_menu.addMenu(self.tray_hud_menu)
        self._rebuild_tray_hud_menu()

        self.tray_menu.addSeparator()
        self.tray_pause_act = QAction("Pause Listening", self.tray_menu, checkable=True)
        self.tray_pause_act.triggered.connect(self._tray_toggle_pause)
        self.tray_menu.addAction(self.tray_pause_act)

        self.tray_menu.addSeparator()
        quit_act = QAction("Quit TomFlow", self.tray_menu)
        quit_act.triggered.connect(self._quit)
        self.tray_menu.addAction(quit_act)

        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _rebuild_tray_api_menu(self) -> None:
        self.tray_api_menu.clear()
        group = QActionGroup(self.tray_api_menu)
        active = self.cfg.get_active_profile()
        for prof in self.cfg.get_profiles():
            act = QAction(f"{prof.name} ({prof.active_model()})", self.tray_api_menu, checkable=True)
            act.setChecked(prof.id == active.id)
            act.triggered.connect(lambda _, pid=prof.id: self._tray_switch_profile(pid))
            group.addAction(act)
            self.tray_api_menu.addAction(act)

    def _rebuild_tray_hud_menu(self) -> None:
        self.tray_hud_menu.clear()
        group = QActionGroup(self.tray_hud_menu)
        for sid, (sname, _, _) in HUD_STYLES.items():
            act = QAction(sname, self.tray_hud_menu, checkable=True)
            act.setChecked(self.cfg.hud_style == sid)
            act.triggered.connect(lambda _, style_id=sid: self._tray_switch_hud_style(style_id))
            group.addAction(act)
            self.tray_hud_menu.addAction(act)

    def _tray_switch_hud_style(self, style_id: str) -> None:
        self.cfg.hud_style = style_id
        save_config(self.cfg)
        self.window.sync_from_config(self.cfg, list_input_devices())
        self._rebuild_tray_hud_menu()
        self.hud.preview_style(self.cfg.resolved_theme(), self.cfg.hud_position, self.cfg.hud_style)

    def _tray_switch_profile(self, profile_id: str) -> None:
        self.cfg.active_profile_id = profile_id
        save_config(self.cfg)
        self.window.sync_from_config(self.cfg, list_input_devices())
        self._rebuild_tray_api_menu()

    def _apply_tray_menu_theme(self, theme: str) -> None:
        if theme == "obsidian":
            qss = """
                QMenu {
                    background-color: #181B21;
                    color: #E6E8EC;
                    border: 1px solid #272B35;
                    padding: 4px;
                }
                QMenu::item {
                    padding: 6px 20px;
                    border-radius: 5px;
                }
                QMenu::item:selected {
                    background-color: #222630;
                }
                QMenu::separator {
                    height: 1px;
                    background: #272B35;
                    margin: 4px 8px;
                }
            """
        else:
            qss = """
                QMenu {
                    background-color: #FFFFFF;
                    color: #1E293B;
                    border: 1px solid #E2E8F0;
                    padding: 4px;
                }
                QMenu::item {
                    padding: 6px 20px;
                    border-radius: 5px;
                }
                QMenu::item:selected {
                    background-color: #F1F5F9;
                }
                QMenu::separator {
                    height: 1px;
                    background: #E2E8F0;
                    margin: 4px 8px;
                }
            """
        self.tray_menu.setStyleSheet(qss)
        self.tray_api_menu.setStyleSheet(qss)
        self.tray_hud_menu.setStyleSheet(qss)

    def _connect_signals(self) -> None:
        self.bridge.hotkey_start.connect(self._on_start_dictation)
        self.bridge.hotkey_stop.connect(self._on_stop_dictation)
        self.bridge.hotkey_cancel.connect(self._on_cancel_dictation)
        self.bridge.hotkey_captured.connect(self.window.finish_hotkey_capture)
        self.bridge.audio_level.connect(self._on_audio_level)
        self.bridge.transcription_done.connect(self._on_transcription_done)
        self.bridge.transcription_empty.connect(self._on_transcription_empty)
        self.bridge.transcription_error.connect(self._on_transcription_error)
        self.bridge.profile_scanned.connect(self.window.on_profile_scanned)
        self.bridge.test_done.connect(self.window.set_test_result)

        self.window.config_changed.connect(self._on_config_changed)
        self.window.scan_profile_requested.connect(self._on_scan_profile)
        self.window.record_hotkey_requested.connect(self._on_record_hotkey)
        self.window.run_mic_test_requested.connect(self._on_run_mic_test)
        self.window.refresh_mics_requested.connect(self._on_refresh_mics)
        self.window.preview_hud_requested.connect(self._on_preview_hud)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            self.show_window()

    def show_window(self) -> None:
        self.window.showNormal()
        self.window.raise_()
        self.window.activateWindow()

    def _notify_minimized_to_tray(self) -> None:
        self.tray.showMessage(
            "TomFlow is running in background",
            f"Hold {self.cfg.dictate_hotkey.upper()} to dictate Bangla anywhere.",
            QSystemTrayIcon.MessageIcon.Information,
            2500,
        )

    def _tray_set_mode(self, mode: Literal["hold", "toggle"]) -> None:
        self.cfg.activation_mode = mode
        save_config(self.cfg)
        self.window.sync_from_config(self.cfg, list_input_devices())
        self._apply_hotkey_config()

    def _tray_toggle_pause(self, paused: bool) -> None:
        self.paused = paused
        self._apply_hotkey_config()

    def _apply_hotkey_config(self) -> None:
        mode = "toggle" if self.cfg.activation_mode == "toggle" else "hold"
        self.hotkeys.configure(
            self.cfg.dictate_hotkey,
            self.cfg.translate_hotkey,
            mode,
            paused=self.paused,
        )

    def _on_config_changed(self, updated_cfg: TomFlowConfig) -> None:
        self.cfg = updated_cfg
        save_config(self.cfg)
        set_windows_autostart(self.cfg.start_on_boot)
        self.tray_hold_act.setChecked(self.cfg.activation_mode == "hold")
        self.tray_toggle_act.setChecked(self.cfg.activation_mode == "toggle")
        self._rebuild_tray_api_menu()
        self._rebuild_tray_hud_menu()
        self._apply_hotkey_config()
        resolved = self.cfg.resolved_theme()
        self._apply_tray_menu_theme(resolved)
        self.hud.configure_visuals(resolved, self.cfg.hud_position, self.cfg.hud_style)
        threading.Thread(target=warm_up_active_clients, args=(self.cfg,), daemon=True).start()

    def _on_preview_hud(self) -> None:
        self.hud.preview_style(self.cfg.resolved_theme(), self.cfg.hud_position, self.cfg.hud_style)

    def _on_record_hotkey(self, target: str) -> None:
        self.hotkeys.begin_hotkey_capture(lambda combo: self.bridge.hotkey_captured.emit(target, combo))

    def _on_refresh_mics(self) -> None:
        self.window.sync_from_config(self.cfg, list_input_devices())

    def _on_scan_profile(self, profile: ApiProfile, raw_key: str) -> None:
        def _worker() -> None:
            res = scan_profile_models(profile, raw_key)
            self.bridge.profile_scanned.emit(
                profile,
                res.ok,
                res.resolved_model,
                res.available_models,
                res.reason,
                res.error,
            )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_audio_level(self, level: float) -> None:
        self.hud.set_audio_level(level)
        if self.window.isVisible():
            self.window.set_mic_level(level)

    def _on_start_dictation(self, mode: str) -> None:
        if self.recorder.is_recording:
            return
        self.active_mode = "translate_en" if mode == "translate_en" else "dictate"
        active_prof = self.cfg.get_active_profile()
        if not active_prof.api_key:
            self.hotkeys.reset_session_state()
            self.hud.show_error_pulse()
            play_soft_cue("error", self.cfg.sound_cue)
            self.tray.showMessage(
                f"TomFlow — Key Needed ({active_prof.name})",
                "Open TomFlow Settings and add your API / Secret key first.",
                QSystemTrayIcon.MessageIcon.Warning,
                3200,
            )
            return

        # Invalidate any earlier stuck transcription before starting fresh
        self._session_seq += 1
        self._is_processing = False
        try:
            self.recorder.start(
                device_name=self.cfg.mic_device_name,
                on_level=lambda lv: self.bridge.audio_level.emit(lv),
            )
            play_soft_cue("start", self.cfg.sound_cue)
            self.hud.configure_visuals(
                self.cfg.resolved_theme(), self.cfg.hud_position, self.cfg.hud_style
            )
            self.hud.start_listening(self.active_mode)
        except Exception as exc:
            self.hotkeys.reset_session_state()
            self.hud.show_error_pulse()
            play_soft_cue("error", self.cfg.sound_cue)
            self.tray.showMessage("TomFlow Microphone Error", str(exc), QSystemTrayIcon.MessageIcon.Critical, 3500)

    def _on_stop_dictation(self) -> None:
        if not self.recorder.is_recording:
            return

        play_soft_cue("stop", self.cfg.sound_cue)
        self._session_seq += 1
        seq = self._session_seq
        self._is_processing = True
        self.hud.show_processing()
        if self.window.isVisible():
            self.window.set_mic_level(0.0)

        mode = self.active_mode
        cfg_snapshot = copy.deepcopy(self.cfg)

        def _worker() -> None:
            try:
                pcm16 = self.recorder.stop_and_capture_pcm(silence_trim=cfg_snapshot.silence_trim)
                if pcm16 is None:
                    self.bridge.transcription_empty.emit(seq)
                    return

                wav_bytes = encode_pcm_to_wav(pcm16)
                audio_bytes = wav_bytes
                mime_type = "audio/wav"
                audio_fmt = "wav"

                # Compress long clips (>=4s) to MP3 for fast Gemini/Whisper upload, keeping WAV fallback for chat proxies
                if cfg_snapshot.smart_compression and pcm16.size >= int(SAMPLE_RATE * 4.0):
                    mp3_bytes = encode_pcm_to_mp3(pcm16)
                    if mp3_bytes is not None:
                        audio_bytes = mp3_bytes
                        mime_type = "audio/mpeg"
                        audio_fmt = "mp3"

                outcome = transcribe_audio_bytes(
                    audio_bytes,
                    mime_type,
                    audio_fmt,
                    cfg_snapshot,
                    mode=mode,
                    wav_fallback_bytes=wav_bytes,
                )
                self.bridge.transcription_done.emit(
                    seq, outcome.text, outcome.used_fallback, outcome.provider_name, outcome.latency_ms
                )
            except Exception as exc:
                self.bridge.transcription_error.emit(seq, str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_cancel_dictation(self) -> None:
        self._session_seq += 1
        self._is_processing = False
        if self.recorder.is_recording:
            self.recorder.cancel()
        play_soft_cue("cancel", self.cfg.sound_cue)
        self.hud.hide_hud()
        if self.window.isVisible():
            self.window.set_mic_level(0.0)

    def _on_transcription_empty(self, seq: int) -> None:
        if seq != self._session_seq:
            return
        self._is_processing = False
        self.hud.hide_hud()

    def _on_transcription_done(
        self, seq: int, text: str, used_fallback: bool, provider_name: str, latency_ms: int
    ) -> None:
        if seq != self._session_seq:
            return
        self._is_processing = False
        self.hud.hide_hud()
        if text:
            paste_text_at_cursor(text, restore_clipboard=self.cfg.restore_clipboard)
            self.tray.setToolTip(f"TomFlow — Ready ({latency_ms / 1000:.1f}s via {provider_name})")
        if used_fallback:
            self.tray.showMessage(
                "TomFlow Backup API Used",
                f"Primary API failed — completed via {provider_name} ({latency_ms / 1000:.1f}s).",
                QSystemTrayIcon.MessageIcon.Information,
                2600,
            )

    def _on_transcription_error(self, seq: int, err: str) -> None:
        if seq != self._session_seq:
            return
        self._is_processing = False
        self.hud.show_error_pulse()
        play_soft_cue("error", self.cfg.sound_cue)
        self.tray.showMessage(
            "TomFlow Transcription Error",
            err[:200],
            QSystemTrayIcon.MessageIcon.Critical,
            3800,
        )

    def _on_run_mic_test(self) -> None:
        if self.recorder.is_recording:
            return
        active_prof = self.cfg.get_active_profile()
        if not active_prof.api_key:
            self.window.set_test_result(f"Add and save your key for '{active_prof.name}' in Settings first.")
            return

        self.window.set_test_running()
        try:
            self.recorder.start(
                device_name=self.cfg.mic_device_name,
                on_level=lambda lv: self.bridge.audio_level.emit(lv),
            )
        except Exception as exc:
            self.window.set_test_result(f"Microphone error: {exc}")
            return

        cfg_snapshot = copy.deepcopy(self.cfg)

        def _worker() -> None:
            time.sleep(3.0)
            pcm16 = self.recorder.stop_and_capture_pcm(silence_trim=cfg_snapshot.silence_trim)
            self.bridge.audio_level.emit(0.0)
            if pcm16 is None:
                self.bridge.test_done.emit("No clear speech detected during the 3-second test.")
                return
            wav_bytes = encode_pcm_to_wav(pcm16)
            try:
                outcome = transcribe_audio_bytes(
                    wav_bytes,
                    "audio/wav",
                    "wav",
                    cfg_snapshot,
                    mode="dictate",
                    wav_fallback_bytes=wav_bytes,
                )
                fb_note = f" [via backup: {outcome.provider_name}]" if outcome.used_fallback else ""
                sec = f" ({outcome.latency_ms / 1000:.1f}s)"
                self.bridge.test_done.emit(
                    f"Test output{fb_note}{sec} (not saved): {outcome.text or '(empty)'}"
                )
            except Exception as exc:
                self.bridge.test_done.emit(f"API error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    def _quit(self) -> None:
        self.hotkeys.stop()
        self.recorder.cancel()
        self.tray.hide()
        self.app.quit()


def main() -> None:
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName("TomFlow")

    probe = QLocalSocket()
    probe.connectToServer(INSTANCE_KEY)
    if probe.waitForConnected(250):
        probe.write(b"SHOW")
        probe.flush()
        probe.waitForBytesWritten(200)
        probe.disconnectFromServer()
        sys.exit(0)

    QLocalServer.removeServer(INSTANCE_KEY)
    server = QLocalServer()
    server.listen(INSTANCE_KEY)

    start_minimized = "--minimized" in sys.argv
    controller = TomFlowController(app, start_minimized=start_minimized)

    def _handle_wake() -> None:
        conn = server.nextPendingConnection()
        if conn:
            conn.close()
        controller.show_window()

    server.newConnection.connect(_handle_wake)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
