from __future__ import annotations

import sys
import threading
import time
from typing import Callable, Literal

import pyperclip
from pynput import keyboard


MODIFIER_ORDER = ("ctrl", "alt", "shift", "win")


def normalize_key_name(key: keyboard.Key | keyboard.KeyCode | None) -> str | None:
    if key is None:
        return None
    if isinstance(key, keyboard.Key):
        mapping = {
            keyboard.Key.ctrl: "ctrl",
            keyboard.Key.ctrl_l: "ctrl",
            keyboard.Key.ctrl_r: "ctrl",
            keyboard.Key.alt: "alt",
            keyboard.Key.alt_l: "alt",
            keyboard.Key.alt_r: "alt",
            keyboard.Key.alt_gr: "alt",
            keyboard.Key.shift: "shift",
            keyboard.Key.shift_l: "shift",
            keyboard.Key.shift_r: "shift",
            keyboard.Key.cmd: "win",
            keyboard.Key.cmd_l: "win",
            keyboard.Key.cmd_r: "win",
            keyboard.Key.space: "space",
            keyboard.Key.esc: "esc",
            keyboard.Key.enter: "enter",
            keyboard.Key.tab: "tab",
            keyboard.Key.backspace: "backspace",
            keyboard.Key.caps_lock: "capslock",
        }
        if key in mapping:
            return mapping[key]
        name = getattr(key, "name", None)
        if name:
            return name.lower()
        return None

    # KeyCode: inspect Windows Virtual-Key code first so Ctrl+Space / Ctrl+Key works reliably
    vk = getattr(key, "vk", None)
    if vk is not None:
        if vk in (16, 160, 161):
            return "shift"
        if vk in (17, 162, 163):
            return "ctrl"
        if vk in (18, 164, 165):
            return "alt"
        if vk in (91, 92):
            return "win"
        if vk == 32:
            return "space"
        if vk == 27:
            return "esc"
        if 65 <= vk <= 90:
            return chr(vk).lower()
        if 48 <= vk <= 57:
            return chr(vk)
        if 112 <= vk <= 123:
            return f"f{vk - 111}"

    ch = getattr(key, "char", None)
    if ch:
        if ch == " ":
            return "space"
        if ch.isprintable():
            return ch.lower()
    return None


def parse_combo(combo_str: str) -> frozenset[str]:
    parts = [p.strip().lower() for p in combo_str.split("+") if p.strip()]
    return frozenset(parts)


def format_combo(keys: set[str] | frozenset[str]) -> str:
    mods = [m for m in MODIFIER_ORDER if m in keys]
    others = sorted(k for k in keys if k not in MODIFIER_ORDER)
    return "+".join(mods + others)


def paste_text_at_cursor(text: str, restore_clipboard: bool = True) -> None:
    """Safely paste Bangla/English Unicode text at active Windows cursor."""
    if not text:
        return

    previous_clip: str | None = None
    if restore_clipboard:
        try:
            previous_clip = pyperclip.paste()
        except Exception:
            previous_clip = None

    pyperclip.copy(text)
    controller = keyboard.Controller()

    # Ensure held hotkey modifiers (e.g. Alt/Shift) do not corrupt Ctrl+V
    for k in (keyboard.Key.alt, keyboard.Key.alt_l, keyboard.Key.alt_r, keyboard.Key.shift, keyboard.Key.shift_l, keyboard.Key.shift_r):
        try:
            controller.release(k)
        except Exception:
            pass

    time.sleep(0.035)
    with controller.pressed(keyboard.Key.ctrl):
        controller.press("v")
        controller.release("v")

    if restore_clipboard and previous_clip is not None:
        def _restore() -> None:
            time.sleep(0.32)
            try:
                pyperclip.copy(previous_clip)
            except Exception:
                pass

        threading.Thread(target=_restore, daemon=True).start()


class HotkeyEngine:
    """Global non-blocking dual hotkey engine (Dictate + Translate-to-English + Esc cancel)."""

    def __init__(
        self,
        on_start: Callable[[Literal["dictate", "translate_en"]], None],
        on_stop: Callable[[], None],
        on_cancel: Callable[[], None],
        on_recorded_combo: Callable[[str], None] | None = None,
        is_busy_cb: Callable[[], bool] | None = None,
    ) -> None:
        self._on_start = on_start
        self._on_stop = on_stop
        self._on_cancel = on_cancel
        self._on_recorded_combo = on_recorded_combo
        self._is_busy_cb = is_busy_cb or (lambda: False)

        self._lock = threading.Lock()
        self._pressed: set[str] = set()
        self._dictate_combo = parse_combo("ctrl+space")
        self._translate_combo = parse_combo("ctrl+alt+space")
        self._mode: Literal["hold", "toggle"] = "hold"
        self._paused = False

        self._active_session: Literal["dictate", "translate_en"] | None = None
        self._active_combo: frozenset[str] = frozenset()
        self._toggle_latch = False

        self._capture_mode = False
        self._capture_peak: set[str] = set()
        self._listener: keyboard.Listener | None = None

    def configure(
        self,
        dictate_hotkey: str,
        translate_hotkey: str,
        activation_mode: Literal["hold", "toggle"],
        paused: bool = False,
    ) -> None:
        with self._lock:
            self._dictate_combo = parse_combo(dictate_hotkey)
            self._translate_combo = parse_combo(translate_hotkey)
            self._mode = activation_mode
            self._paused = paused

    def begin_hotkey_capture(self, callback: Callable[[str], None]) -> None:
        with self._lock:
            self._on_recorded_combo = callback
            self._capture_mode = True
            self._capture_peak = set()

    def cancel_hotkey_capture(self) -> None:
        with self._lock:
            self._capture_mode = False
            self._capture_peak = set()

    def reset_session_state(self) -> None:
        with self._lock:
            self._active_session = None
            self._active_combo = frozenset()
            self._toggle_latch = False

    def start(self) -> None:
        if self._listener is not None:
            return
        self._listener = keyboard.Listener(
            on_press=self._handle_press,
            on_release=self._handle_release,
        )
        self._listener.daemon = True
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None

    def _match_combo(self, pressed: set[str]) -> tuple[Literal["dictate", "translate_en"] | None, frozenset[str]]:
        # Check the more specific combo (more keys) first so Ctrl+Alt+Space wins over Ctrl+Space
        candidates: list[tuple[Literal["dictate", "translate_en"], frozenset[str]]] = [
            ("translate_en", self._translate_combo),
            ("dictate", self._dictate_combo),
        ]
        candidates.sort(key=lambda item: len(item[1]), reverse=True)
        for kind, combo in candidates:
            if combo and combo.issubset(pressed):
                return kind, combo
        return None, frozenset()

    def _handle_press(self, key) -> None:
        name = normalize_key_name(key)
        if not name:
            return

        action_to_run: Callable[[], None] | None = None

        with self._lock:
            is_new_press = name not in self._pressed
            self._pressed.add(name)

            if self._capture_mode:
                if name == "esc":
                    self._capture_mode = False
                    self._capture_peak = set()
                    return
                self._capture_peak.add(name)
                # Finalize immediately when at least 1 non-modifier key (or right/standalone key) + optional mods is pressed
                has_non_mod = any(k not in MODIFIER_ORDER for k in self._capture_peak)
                if has_non_mod:
                    combo_str = format_combo(self._capture_peak)
                    self._capture_mode = False
                    self._capture_peak = set()
                    cb = self._on_recorded_combo
                    if cb:
                        action_to_run = lambda c=combo_str, fn=cb: fn(c)
                if action_to_run:
                    threading.Thread(target=action_to_run, daemon=True).start()
                return

            if self._paused:
                return

            # Esc mid-speech or mid-processing cancel
            if name == "esc" and not self._capture_mode:
                if self._active_session is not None or self._is_busy_cb():
                    self._active_session = None
                    self._active_combo = frozenset()
                    self._toggle_latch = False
                    action_to_run = self._on_cancel
                    threading.Thread(target=action_to_run, daemon=True).start()
                    return

            if not is_new_press:
                return

            matched_kind, matched_combo = self._match_combo(self._pressed)
            if matched_kind is None:
                return

            if self._mode == "hold":
                if self._active_session is None:
                    self._active_session = matched_kind
                    self._active_combo = matched_combo
                    action_to_run = lambda k=matched_kind: self._on_start(k)
            else:
                # Toggle mode
                if not self._toggle_latch:
                    self._toggle_latch = True
                    if self._active_session is None:
                        self._active_session = matched_kind
                        self._active_combo = matched_combo
                        action_to_run = lambda k=matched_kind: self._on_start(k)
                    else:
                        self._active_session = None
                        self._active_combo = frozenset()
                        action_to_run = self._on_stop

        if action_to_run:
            threading.Thread(target=action_to_run, daemon=True).start()

    def _handle_release(self, key) -> None:
        name = normalize_key_name(key)
        if not name:
            return

        action_to_run: Callable[[], None] | None = None

        with self._lock:
            self._pressed.discard(name)

            if self._capture_mode and not self._pressed and self._capture_peak:
                combo_str = format_combo(self._capture_peak)
                self._capture_mode = False
                self._capture_peak = set()
                cb = self._on_recorded_combo
                if cb:
                    action_to_run = lambda c=combo_str, fn=cb: fn(c)
                if action_to_run:
                    threading.Thread(target=action_to_run, daemon=True).start()
                return

            if self._mode == "toggle":
                if self._toggle_latch and (not self._active_combo or not self._active_combo.issubset(self._pressed)):
                    self._toggle_latch = False
                return

            # Hold mode: stop as soon as any key in the active combo is released
            if self._active_session is not None and name in self._active_combo:
                self._active_session = None
                self._active_combo = frozenset()
                action_to_run = self._on_stop

        if action_to_run:
            threading.Thread(target=action_to_run, daemon=True).start()
