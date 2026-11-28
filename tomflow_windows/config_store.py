from __future__ import annotations

import base64
import ctypes
import ctypes.wintypes
import json
import os
import sys
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


APP_NAME = "TomFlow"
DEPRECATED_MODELS = {
    "gemini-1.5-flash",
    "gemini-1.5-pro",
    "gemini-pro",
    "gemini-2.0-flash",
    "gemini-2.0-pro",
    "gemini-2.0-flash-thinking",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-2.5-pro",
}
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"


def get_config_dir() -> Path:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
    else:
        base = Path.home() / ".config"
    cfg_dir = base / APP_NAME
    cfg_dir.mkdir(parents=True, exist_ok=True)
    return cfg_dir


def get_config_path() -> Path:
    return get_config_dir() / "config.json"


# --- Windows DPAPI Encryption Helpers ---
class _DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def dpapi_encrypt(plaintext: str) -> str:
    if not plaintext:
        return ""
    if sys.platform != "win32":
        return "plain:" + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")

    try:
        raw = plaintext.encode("utf-8")
        in_blob = _DATA_BLOB(len(raw), ctypes.create_string_buffer(raw, len(raw)))
        out_blob = _DATA_BLOB()
        crypt32 = ctypes.windll.crypt32
        kernel32 = ctypes.windll.kernel32

        if crypt32.CryptProtectData(
            ctypes.byref(in_blob),
            "TomFlowKey",
            None,
            None,
            None,
            0x01,  # CRYPTPROTECT_UI_FORBIDDEN
            ctypes.byref(out_blob),
        ):
            try:
                encrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
            finally:
                kernel32.LocalFree(out_blob.pbData)
    except Exception:
        pass
    return "plain:" + base64.b64encode(plaintext.encode("utf-8")).decode("ascii")


def dpapi_decrypt(stored: str) -> str:
    if not stored:
        return ""
    if stored.startswith("plain:"):
        try:
            return base64.b64decode(stored[6:]).decode("utf-8")
        except Exception:
            return ""
    if stored.startswith("dpapi:"):
        if sys.platform != "win32":
            return ""
        try:
            raw = base64.b64decode(stored[6:])
            in_blob = _DATA_BLOB(len(raw), ctypes.create_string_buffer(raw, len(raw)))
            out_blob = _DATA_BLOB()
            crypt32 = ctypes.windll.crypt32
            kernel32 = ctypes.windll.kernel32
            if crypt32.CryptUnprotectData(
                ctypes.byref(in_blob),
                None,
                None,
                None,
                None,
                0x01,
                ctypes.byref(out_blob),
            ):
                try:
                    decrypted = ctypes.string_at(out_blob.pbData, out_blob.cbData)
                    return decrypted.decode("utf-8")
                finally:
                    kernel32.LocalFree(out_blob.pbData)
        except Exception:
            return ""
    return stored


def detect_windows_dark_mode() -> bool:
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return value == 0
    except Exception:
        return True


def set_windows_autostart(enabled: bool) -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        run_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        if getattr(sys, "frozen", False):
            launch_cmd = f'"{sys.executable}" --minimized'
        else:
            main_script = str(Path(__file__).resolve().parent / "main.py")
            python_exe = sys.executable.replace("python.exe", "pythonw.exe")
            if not Path(python_exe).exists():
                python_exe = sys.executable
            launch_cmd = f'"{python_exe}" "{main_script}" --minimized'

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, run_key_path, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, launch_cmd)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False


@dataclass
class ApiProfile:
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = "Google Gemini"
    provider_type: str = "gemini"  # "gemini" | "custom_openai"
    base_url: str = ""
    audio_protocol: str = "auto"  # "auto" | "chat_input_audio" | "whisper_multipart"
    encrypted_api_key: str = ""
    selected_model: str = "auto"
    resolved_model: str = DEFAULT_GEMINI_MODEL
    model_reason: str = (
        f"Recommended default ({DEFAULT_GEMINI_MODEL}): click Save & Scan Models to verify live models."
    )
    available_models: list[str] = field(
        default_factory=lambda: [
            "gemini-4-hydrogen",
            "gemini-3.8-flash",
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.5-transcribe",
        ]
    )

    @property
    def api_key(self) -> str:
        return dpapi_decrypt(self.encrypted_api_key)

    @api_key.setter
    def api_key(self, raw_key: str) -> None:
        self.encrypted_api_key = dpapi_encrypt(raw_key.strip())

    def active_model(self) -> str:
        if self.selected_model and self.selected_model != "auto":
            return self.selected_model
        return self.resolved_model or DEFAULT_GEMINI_MODEL


def _default_profiles() -> list[ApiProfile]:
    return [
        ApiProfile(
            id="default-gemini",
            name="Google Gemini",
            provider_type="gemini",
        )
    ]


@dataclass
class TomFlowConfig:
    api_profiles: list[dict[str, Any]] = field(
        default_factory=lambda: [asdict(p) for p in _default_profiles()]
    )
    active_profile_id: str = "default-gemini"
    backup_profile_id: str = ""
    auto_fallback_chain: bool = True

    # Legacy compatibility fields (auto-migrated into api_profiles)
    encrypted_api_key: str = ""
    selected_model: str = "auto"
    resolved_model: str = DEFAULT_GEMINI_MODEL
    model_reason: str = ""
    available_models: list[str] = field(default_factory=list)

    dictate_hotkey: str = "ctrl+space"
    translate_hotkey: str = "ctrl+alt+space"
    activation_mode: str = "hold"  # "hold" | "toggle"

    auto_punctuation: bool = True
    banglish_mode: bool = True
    smart_polish: bool = True
    number_format: str = "bn"  # "bn" (১২৩) | "en" (123)
    accent_tuning: str = "standard_bd"  # "standard_bd" | "colloquial_dhaka" | "regional_natural"
    restore_clipboard: bool = True
    silence_trim: bool = True
    smart_compression: bool = True

    hud_position: str = "bottom_center"  # "bottom_center" | "top_center" | "near_cursor"
    hud_style: str = "capsule_wave"  # "capsule_wave" | "orb_pulse" | "line_spectrum" | "dual_mirror" | "dot_matrix"
    sound_cue: bool = True
    theme: str = "obsidian"  # "obsidian" | "light" | "system"
    start_on_boot: bool = False
    mic_device_name: str = "auto"

    custom_dictionary: list[str] = field(
        default_factory=lambda: ["TomFlow", "Gemini", "WhatsApp", "Messenger"]
    )

    def get_profiles(self) -> list[ApiProfile]:
        result: list[ApiProfile] = []
        valid = set(ApiProfile.__dataclass_fields__.keys())
        for raw in self.api_profiles:
            if isinstance(raw, dict):
                filtered = {k: v for k, v in raw.items() if k in valid}
                result.append(ApiProfile(**filtered))
        if not result:
            result = _default_profiles()
            self.api_profiles = [asdict(p) for p in result]
            self.active_profile_id = result[0].id
        return result

    def set_profiles(self, profiles: list[ApiProfile]) -> None:
        if not profiles:
            profiles = _default_profiles()
        self.api_profiles = [asdict(p) for p in profiles]
        if not any(p.id == self.active_profile_id for p in profiles):
            self.active_profile_id = profiles[0].id

    def get_active_profile(self) -> ApiProfile:
        profiles = self.get_profiles()
        for p in profiles:
            if p.id == self.active_profile_id:
                return p
        self.active_profile_id = profiles[0].id
        return profiles[0]

    def get_backup_profile(self) -> ApiProfile | None:
        if not self.backup_profile_id or self.backup_profile_id == self.active_profile_id:
            return None
        for p in self.get_profiles():
            if p.id == self.backup_profile_id and p.api_key:
                return p
        return None

    def get_fallback_candidates(self) -> list[ApiProfile]:
        """Return ordered fallback profiles with valid keys (explicit backup first, then saved order)."""
        candidates: list[ApiProfile] = []
        seen_ids = {self.active_profile_id}

        explicit_backup = self.get_backup_profile()
        if explicit_backup is not None:
            candidates.append(explicit_backup)
            seen_ids.add(explicit_backup.id)

        if self.auto_fallback_chain:
            for p in self.get_profiles():
                if p.id not in seen_ids and p.api_key:
                    candidates.append(p)
                    seen_ids.add(p.id)
        return candidates

    def move_profile(self, profile_id: str, delta: int) -> bool:
        profiles = self.get_profiles()
        idx = next((i for i, p in enumerate(profiles) if p.id == profile_id), -1)
        if idx < 0:
            return False
        new_idx = idx + delta
        if new_idx < 0 or new_idx >= len(profiles):
            return False
        profiles[idx], profiles[new_idx] = profiles[new_idx], profiles[idx]
        self.set_profiles(profiles)
        return True

    def upsert_profile(self, profile: ApiProfile, make_active: bool = True) -> None:
        profiles = self.get_profiles()
        replaced = False
        for i, existing in enumerate(profiles):
            if existing.id == profile.id:
                profiles[i] = profile
                replaced = True
                break
        if not replaced:
            profiles.append(profile)
        self.api_profiles = [asdict(p) for p in profiles]
        if make_active:
            self.active_profile_id = profile.id

    def delete_profile(self, profile_id: str) -> None:
        if self.backup_profile_id == profile_id:
            self.backup_profile_id = ""
        profiles = [p for p in self.get_profiles() if p.id != profile_id]
        self.set_profiles(profiles)

    def resolved_theme(self) -> str:
        if self.theme == "system":
            return "obsidian" if detect_windows_dark_mode() else "light"
        return self.theme if self.theme in ("obsidian", "light") else "obsidian"

    def to_export_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data.pop("encrypted_api_key", None)
        sanitized_profiles = []
        for p in data.get("api_profiles", []):
            cp = dict(p)
            cp["encrypted_api_key"] = ""
            sanitized_profiles.append(cp)
        data["api_profiles"] = sanitized_profiles
        return data

    def apply_import_dict(self, data: dict[str, Any]) -> None:
        safe_keys = {
            "dictate_hotkey",
            "translate_hotkey",
            "activation_mode",
            "auto_punctuation",
            "banglish_mode",
            "smart_polish",
            "number_format",
            "accent_tuning",
            "restore_clipboard",
            "silence_trim",
            "smart_compression",
            "backup_profile_id",
            "auto_fallback_chain",
            "hud_position",
            "hud_style",
            "sound_cue",
            "theme",
            "start_on_boot",
            "mic_device_name",
            "custom_dictionary",
        }
        for key in safe_keys:
            if key in data:
                setattr(self, key, data[key])


def load_config() -> TomFlowConfig:
    path = get_config_path()
    if not path.exists():
        cfg = TomFlowConfig()
        save_config(cfg)
        return cfg
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        valid_fields = {f for f in TomFlowConfig.__dataclass_fields__}
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        cfg = TomFlowConfig(**filtered)

        migrated = False
        # Migrate legacy single-key config into default-gemini profile if present
        profiles = cfg.get_profiles()
        if cfg.encrypted_api_key and not profiles[0].encrypted_api_key:
            profiles[0].encrypted_api_key = cfg.encrypted_api_key
            if cfg.resolved_model and cfg.resolved_model not in DEPRECATED_MODELS:
                profiles[0].resolved_model = cfg.resolved_model
            cfg.encrypted_api_key = ""
            migrated = True

        # Clean any deprecated model names from gemini profiles
        for p in profiles:
            if p.provider_type == "gemini":
                if p.resolved_model in DEPRECATED_MODELS or not p.resolved_model:
                    p.resolved_model = DEFAULT_GEMINI_MODEL
                    p.model_reason = (
                        f"Updated to {DEFAULT_GEMINI_MODEL}. Click Save & Scan Models to verify active models."
                    )
                    migrated = True
                if p.selected_model in DEPRECATED_MODELS:
                    p.selected_model = "auto"
                    migrated = True
                cleaned = [m for m in p.available_models if m not in DEPRECATED_MODELS]
                if len(cleaned) != len(p.available_models):
                    p.available_models = cleaned or [
                        "gemini-4-hydrogen",
                        "gemini-3.8-flash",
                        "gemini-3.5-flash-lite",
                        "gemini-3.1-flash-lite",
                        "gemini-3.5-transcribe",
                    ]
                    migrated = True

        cfg.set_profiles(profiles)
        if migrated:
            save_config(cfg)
        return cfg
    except Exception:
        return TomFlowConfig()


def save_config(cfg: TomFlowConfig) -> None:
    path = get_config_path()
    path.write_text(
        json.dumps(asdict(cfg), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
