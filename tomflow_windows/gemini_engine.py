from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
import re
import threading
import time
from dataclasses import dataclass
from typing import Literal

import httpx
from google import genai
from google.genai import types

from config_store import ApiProfile, DEPRECATED_MODELS, TomFlowConfig


PER_PROFILE_TIMEOUT_S = 14.0


# Ranked active models for official Google Gemini SDK
PREFERRED_GEMINI_MODELS = [
    (
        "gemini-4-hydrogen",
        "Fastest Gemini 4 Flash model — top accuracy for Bangla, Banglish punctuation, and English translation.",
    ),
    (
        "gemini-3.8-flash",
        "Active Gemini 3.8 Flash model — fast multimodal audio recognition and clean Bangla formatting.",
    ),
    (
        "gemini-3.5-flash-lite",
        "Lightweight Gemini 3.5 Flash Lite — lowest token cost and rapid dictation response.",
    ),
    (
        "gemini-3.1-flash-lite",
        "Compact Flash Lite model — low latency and economical token usage.",
    ),
    (
        "gemini-3.5-transcribe",
        "Dedicated speech-to-text transcription model for high-clarity Bangla audio.",
    ),
    (
        "gemini-4-argon",
        "Balanced Gemini 4 model for nuanced Bangla phrasing and technical terminology.",
    ),
    (
        "gemini-4-neon",
        "High-reasoning Gemini 4 Pro model (requires paid billing tier).",
    ),
]

# Ranked audio-capable patterns for Custom OpenAI-compatible gateways (OpenRouter, NewAPI/Newmesh, Groq, etc.)
CUSTOM_MODEL_PRIORITY = [
    ("whisper-large-v3-turbo", "Ultra-fast Whisper Turbo speech-to-text (~0.4s latency)."),
    ("whisper-large-v3", "High-accuracy multilingual Whisper Large v3 speech model."),
    ("gemini-3.5-flash-lite", "Fast, low-cost Flash Lite audio + Bangla/English model."),
    ("gemini-3.1-flash-lite", "Lightweight Flash Lite audio + Bangla/English model."),
    ("gemini-4-hydrogen", "Gemini 4 Flash multimodal audio + Bangla/Banglish model."),
    ("gemini-3.8-flash", "Gemini 3.8 Flash multimodal audio model."),
    ("gemini-3.5-transcribe", "Dedicated Gemini speech transcription model."),
    ("gemini-2.5-flash-lite", "Fast Flash Lite audio model on third-party gateway."),
    ("gemini-2.5-flash", "Flash multimodal audio model on third-party gateway."),
    ("gemini-2.0-flash", "Flash audio model on third-party gateway."),
    ("gpt-4o-transcribe", "OpenAI GPT-4o speech transcription model."),
    ("gpt-4o-mini-transcribe", "Fast GPT-4o Mini speech transcription model."),
    ("gpt-4o-audio-preview", "GPT-4o audio-capable multimodal chat model."),
    ("whisper-1", "Standard Whisper speech-to-text model."),
]


@dataclass
class ModelCheckResult:
    ok: bool
    resolved_model: str
    available_models: list[str]
    reason: str
    error: str = ""


# Persistent keep-alive client caches to remove TLS handshake latency across dictations
_CLIENT_LOCK = threading.Lock()
_GEMINI_CLIENTS: dict[str, genai.Client] = {}
_HTTPX_CLIENTS: dict[str, httpx.Client] = {}
_CALL_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="tomflow_api")


def _get_gemini_client(api_key: str) -> genai.Client:
    with _CLIENT_LOCK:
        client = _GEMINI_CLIENTS.get(api_key)
        if client is None:
            try:
                client = genai.Client(
                    api_key=api_key,
                    http_options=types.HttpOptions(timeout=int(PER_PROFILE_TIMEOUT_S * 1000)),
                )
            except Exception:
                client = genai.Client(api_key=api_key)
            _GEMINI_CLIENTS[api_key] = client
        return client


def _get_httpx_client(base_key: str) -> httpx.Client:
    with _CLIENT_LOCK:
        client = _HTTPX_CLIENTS.get(base_key)
        if client is None or client.is_closed:
            client = httpx.Client(
                timeout=httpx.Timeout(12.0, connect=4.5, read=12.0, write=8.0),
                limits=httpx.Limits(max_keepalive_connections=6, max_connections=12),
            )
            _HTTPX_CLIENTS[base_key] = client
        return client


def normalize_custom_base_url(raw_url: str) -> str:
    url = raw_url.strip().rstrip("/")
    for suffix in ("/chat/completions", "/audio/transcriptions", "/models"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def _is_usable_gemini_sdk_model(model_name: str, actions: list[str] | None) -> bool:
    low = model_name.lower()
    if "gemini" not in low:
        return False
    if low.startswith(("gemini-1.", "gemini-2.0", "gemini-pro")):
        return False
    blocked = (
        "embedding",
        "imagen",
        "veo",
        "lyria",
        "tts",
        "image",
        "aqa",
        "bisect",
        "live",
        "native-audio",
        "robotics",
        "computer-use",
        "deep-research",
        "decision",
        "genie",
    )
    if any(b in low for b in blocked):
        return False
    if actions is not None and len(actions) > 0 and "generateContent" not in actions:
        return False
    return True


def _probe_gemini_model(client: genai.Client, model_id: str) -> tuple[bool, str]:
    try:
        resp = client.models.generate_content(
            model=model_id,
            contents="Reply OK.",
            config=types.GenerateContentConfig(max_output_tokens=4),
        )
        _ = resp.text
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _scan_official_gemini(api_key: str) -> ModelCheckResult:
    try:
        client = _get_gemini_client(api_key)
        discovered: list[str] = []
        for m in client.models.list():
            raw_name = getattr(m, "name", "") or ""
            short_name = raw_name.replace("models/", "").strip()
            actions = getattr(m, "supported_actions", None)
            if actions is None:
                actions = getattr(m, "supported_generation_methods", None)
            if short_name and _is_usable_gemini_sdk_model(short_name, actions):
                if short_name not in discovered:
                    discovered.append(short_name)

        if not discovered:
            return ModelCheckResult(
                ok=False,
                resolved_model="gemini-4-hydrogen",
                available_models=[],
                reason="",
                error="No active generateContent Gemini models were returned for this API key.",
            )

        ordered: list[tuple[str, str]] = []
        seen = set()
        for candidate, why in PREFERRED_GEMINI_MODELS:
            if candidate in discovered:
                ordered.append((candidate, why))
                seen.add(candidate)

        for m in discovered:
            if m not in seen and any(tag in m.lower() for tag in ("flash", "hydrogen", "transcribe")):
                ordered.append((m, "Active low-latency Gemini model verified on your API key."))
                seen.add(m)

        for m in discovered:
            if m not in seen:
                ordered.append((m, "Active Gemini model verified on your API key."))
                seen.add(m)

        resolved = ""
        reason = ""
        last_err = ""
        for candidate, why in ordered[:6]:
            ok, err = _probe_gemini_model(client, candidate)
            if ok:
                resolved = candidate
                reason = f"Verified active ({candidate}): {why}"
                break
            last_err = err

        if not resolved:
            if "API_KEY_INVALID" in last_err or "400" in last_err or "403" in last_err:
                return ModelCheckResult(
                    ok=False,
                    resolved_model="gemini-4-hydrogen",
                    available_models=[m for m, _ in ordered[:20]],
                    reason="",
                    error="API key could not invoke available models (check key permissions or quota).",
                )
            resolved = ordered[0][0]
            reason = f"Selected {resolved} from live model list."

        return ModelCheckResult(
            ok=True,
            resolved_model=resolved,
            available_models=[m for m, _ in ordered[:20]],
            reason=reason,
        )
    except Exception as exc:
        msg = str(exc)
        if "API_KEY_INVALID" in msg or "400" in msg or "403" in msg or "PERMISSION_DENIED" in msg:
            friendly = "Invalid or unauthorized Gemini API key. Check your key in Google AI Studio."
        else:
            friendly = f"Could not verify API key: {msg}"
        return ModelCheckResult(
            ok=False,
            resolved_model="gemini-4-hydrogen",
            available_models=[],
            reason="",
            error=friendly,
        )


def _rank_custom_models(raw_items: list[dict]) -> list[tuple[str, str]]:
    """Rank models returned from /v1/models by audio/Bangla capability and low latency."""
    audio_capable: list[tuple[str, str]] = []
    general_other: list[str] = []
    seen = set()

    explicit_audio_ids = set()
    all_ids: list[str] = []
    for item in raw_items:
        mid = str(item.get("id", "")).strip()
        if not mid or mid in seen:
            continue
        seen.add(mid)
        low = mid.lower()
        if any(bad in low for bad in ("embed", "dall-e", "imagen", "veo", "tts", "moderation", "rerank", "flux", "sdxl")):
            continue
        all_ids.append(mid)

        arch = item.get("architecture")
        if isinstance(arch, dict):
            inputs = arch.get("input_modalities") or []
            if isinstance(inputs, list) and "audio" in [str(x).lower() for x in inputs]:
                explicit_audio_ids.add(mid)

    matched_ids = set()
    for pattern, why in CUSTOM_MODEL_PRIORITY:
        for mid in all_ids:
            if mid in matched_ids:
                continue
            if pattern in mid.lower():
                audio_capable.append((mid, why))
                matched_ids.add(mid)

    for mid in all_ids:
        if mid in matched_ids:
            continue
        low = mid.lower()
        if mid in explicit_audio_ids or any(k in low for k in ("gemini", "whisper", "transcribe", "audio", "flash")):
            audio_capable.append((mid, "Audio-compatible model found on your custom API endpoint."))
            matched_ids.add(mid)
        else:
            general_other.append(mid)

    for mid in general_other:
        audio_capable.append((mid, "Listed on your custom API endpoint (click to use if audio-enabled)."))

    return audio_capable


def _scan_custom_openai(base_url: str, api_key: str) -> ModelCheckResult:
    norm_url = normalize_custom_base_url(base_url)
    if not norm_url:
        return ModelCheckResult(
            ok=False,
            resolved_model="",
            available_models=[],
            reason="",
            error="Please enter your Custom API Endpoint URL (e.g. https://openrouter.ai/api/v1).",
        )

    client = _get_httpx_client(norm_url)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }

    try:
        resp = client.get(f"{norm_url}/models", headers=headers)
        if resp.status_code in (401, 403):
            return ModelCheckResult(
                ok=False,
                resolved_model="",
                available_models=[],
                reason="",
                error=f"Authentication failed (HTTP {resp.status_code}). Verify your Secret Key.",
            )
        if resp.status_code >= 400:
            return ModelCheckResult(
                ok=False,
                resolved_model="",
                available_models=[],
                reason="",
                error=f"Endpoint returned HTTP {resp.status_code} at {norm_url}/models.",
            )

        payload = resp.json()
        raw_items = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(raw_items, list):
            raw_items = payload if isinstance(payload, list) else []

        ranked = _rank_custom_models(raw_items)
        if not ranked:
            return ModelCheckResult(
                ok=False,
                resolved_model="",
                available_models=[],
                reason="",
                error="Connected to endpoint, but no usable models were returned. You can enter a model ID manually.",
            )

        best_id, best_why = ranked[0]
        return ModelCheckResult(
            ok=True,
            resolved_model=best_id,
            available_models=[m for m, _ in ranked[:60]],
            reason=f"Recommended ({best_id}): {best_why}",
        )
    except httpx.RequestError as exc:
        return ModelCheckResult(
            ok=False,
            resolved_model="",
            available_models=[],
            reason="",
            error=f"Connection error to {norm_url}: {exc}",
        )
    except Exception as exc:
        return ModelCheckResult(
            ok=False,
            resolved_model="",
            available_models=[],
            reason="",
            error=f"Could not parse models response: {exc}",
        )


def scan_profile_models(profile: ApiProfile, raw_key: str) -> ModelCheckResult:
    clean_key = raw_key.strip()
    if not clean_key:
        return ModelCheckResult(
            ok=False,
            resolved_model=profile.resolved_model,
            available_models=profile.available_models,
            reason="",
            error="Please enter an API / Secret Key first.",
        )

    if profile.provider_type == "custom_openai":
        return _scan_custom_openai(profile.base_url, clean_key)
    return _scan_official_gemini(clean_key)


def _build_prompt(cfg: TomFlowConfig, mode: Literal["dictate", "translate_en"]) -> str:
    dict_words = [w.strip() for w in cfg.custom_dictionary if w.strip()]
    dict_block = (
        "Custom vocabulary: " + ", ".join(dict_words[:25]) + "."
        if dict_words
        else ""
    )

    if mode == "translate_en":
        polish_en = (
            "Remove repetitions, stutters, restarts, and hesitation fillers (um, ah, হুঁ, হ্যাঁ, ও, মানে, তারপরে). "
            if cfg.smart_polish
            else ""
        )
        return (
            "Translate the spoken Bangladeshi Bangla/Banglish audio into clean, natural English. "
            f"{polish_en}"
            f"{dict_block} "
            "Output ONLY the final English text."
        )

    accent_hint = {
        "standard_bd": "Bangladeshi Bangla speaker.",
        "colloquial_dhaka": "Dhaka colloquial Bangla speaker; normalize cleanly.",
        "regional_natural": "Regional Bangladeshi accent; output standard Bengali.",
    }.get(cfg.accent_tuning, "Bangladeshi Bangla speaker.")

    punct_rule = "Add natural Bengali punctuation (।, ,, ?)." if cfg.auto_punctuation else "Minimal punctuation."
    banglish_rule = (
        "Keep naturally spoken English words in English script (Banglish)."
        if cfg.banglish_mode
        else "Write in Bengali Unicode script."
    )
    digit_rule = "Bangla digits (০-৯)." if cfg.number_format == "bn" else "English digits (0-9)."

    if cfg.smart_polish:
        polish_rule = (
            "Remove fillers/stutters (উম, আহ, হুঁ, হ্যাঁ, ও, ইয়ে, মানে, তারপরে তারপরে), "
            "collapse repeated phrases/lines, and keep only the final intended phrasing on self-corrections. "
        )
    else:
        polish_rule = "Transcribe as spoken without rewriting. "

    return (
        f"Transcribe audio quickly. {accent_hint} {punct_rule} {banglish_rule} {digit_rule} {dict_block} "
        f"{polish_rule}"
        "Return empty string if silent. Output ONLY final text."
    )


def _collapse_whisper_repetitions(text: str) -> str:
    """Fallback cleanup for pure Whisper STT endpoints when smart_polish is enabled."""
    cleaned = re.sub(r"(?<!\S)(\S+)(?:\s+\1)+(?!\S)", r"\1", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"(?:^|\s)(?:হুঁ+|উম+|আহ+|ওহ+)(?=\s|$|[।,])", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def _clean_output(raw: str) -> str:
    text = (raw or "").strip()
    if len(text) >= 2 and ((text[0] == '"' and text[-1] == '"') or (text[0] == "'" and text[-1] == "'")):
        text = text[1:-1].strip()
    return text


def _pick_gemini_runtime_model(profile: ApiProfile, mode: Literal["dictate", "translate_en"]) -> str:
    chosen = profile.active_model()
    if not chosen or chosen in DEPRECATED_MODELS:
        chosen = "gemini-4-hydrogen"

    if mode == "translate_en" and "transcribe" in chosen.lower():
        for alt in profile.available_models:
            if "transcribe" not in alt.lower() and alt not in DEPRECATED_MODELS:
                return alt
        return "gemini-4-hydrogen"
    return chosen


@dataclass
class TranscriptionOutcome:
    text: str
    provider_name: str
    used_fallback: bool = False
    fallback_reason: str = ""
    latency_ms: int = 0


def warm_up_active_clients(cfg: TomFlowConfig) -> None:
    """Initialize SDK/HTTP client pools locally in background (zero blocking network probes)."""
    targets = [cfg.get_active_profile(), *cfg.get_fallback_candidates()[:3]]
    for prof in targets:
        if prof is None or not prof.api_key:
            continue
        try:
            if prof.provider_type == "custom_openai":
                norm = normalize_custom_base_url(prof.base_url)
                if norm:
                    _get_httpx_client(norm)
            else:
                _get_gemini_client(prof.api_key)
        except Exception:
            pass


def _transcribe_official_gemini(
    audio_bytes: bytes,
    mime_type: str,
    cfg: TomFlowConfig,
    profile: ApiProfile,
    mode: Literal["dictate", "translate_en"],
) -> str:
    api_key = profile.api_key
    if not api_key:
        raise RuntimeError(f"API key missing for profile '{profile.name}'. Open Settings.")

    model_id = _pick_gemini_runtime_model(profile, mode)
    client = _get_gemini_client(api_key)
    prompt = _build_prompt(cfg, mode)

    cfg_kwargs: dict = {
        "temperature": 0.0,
        "max_output_tokens": 1024,
    }
    low_id = model_id.lower()

    # Minimize thinking overhead so voice dictation returns in sub-second latency
    if any(tag in low_id for tag in ("gemini-4", "gemini-3.")):
        try:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(
                thinking_level=types.ThinkingLevel.MINIMAL
            )
        except Exception:
            pass
    elif "2.5" in low_id:
        try:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        except Exception:
            pass

    try:
        response = client.models.generate_content(
            model=model_id,
            contents=[
                types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                prompt,
            ],
            config=types.GenerateContentConfig(**cfg_kwargs),
        )
    except Exception as exc:
        if "thinking" in str(exc).lower() and "thinking_config" in cfg_kwargs:
            cfg_kwargs.pop("thinking_config", None)
            response = client.models.generate_content(
                model=model_id,
                contents=[
                    types.Part.from_bytes(data=audio_bytes, mime_type=mime_type),
                    prompt,
                ],
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
        else:
            raise

    return _clean_output(response.text or "")


def _should_use_whisper_endpoint(profile: ApiProfile, model_id: str) -> bool:
    if profile.audio_protocol == "whisper_multipart":
        return True
    if profile.audio_protocol == "chat_input_audio":
        return False
    low = model_id.lower()
    return any(tag in low for tag in ("whisper", "scribe", "stt")) or (
        "transcribe" in low and "gemini" not in low and "gpt-4o" not in low
    )


def _transcribe_custom_openai(
    audio_bytes: bytes,
    audio_fmt: str,
    cfg: TomFlowConfig,
    profile: ApiProfile,
    mode: Literal["dictate", "translate_en"],
    wav_fallback_bytes: bytes | None = None,
) -> str:
    api_key = profile.api_key
    if not api_key:
        raise RuntimeError(f"Secret key missing for '{profile.name}'. Open Settings.")

    norm_url = normalize_custom_base_url(profile.base_url)
    if not norm_url:
        raise RuntimeError(f"Endpoint URL missing for '{profile.name}'. Open Settings.")

    model_id = profile.active_model()
    if not model_id:
        raise RuntimeError(f"No model selected for '{profile.name}'. Scan or enter a model in Settings.")

    client = _get_httpx_client(norm_url)
    headers = {"Authorization": f"Bearer {api_key}"}

    if _should_use_whisper_endpoint(profile, model_id):
        endpoint = f"{norm_url}/audio/translations" if mode == "translate_en" else f"{norm_url}/audio/transcriptions"
        data = {"model": model_id}
        if mode == "dictate":
            data["language"] = "bn"
            dict_hint = ", ".join(cfg.custom_dictionary[:15])
            if dict_hint:
                data["prompt"] = f"Bangla and Banglish speech. Key terms: {dict_hint}"

        upload_mime = "audio/mpeg" if audio_fmt == "mp3" else "audio/wav"
        resp = client.post(
            endpoint,
            headers=headers,
            files={"file": (f"tomflow.{audio_fmt}", audio_bytes, upload_mime)},
            data=data,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Custom API HTTP {resp.status_code}: {resp.text[:220]}")
        body = resp.json()
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            raise RuntimeError(str(body["error"].get("message") or body["error"]))
        raw_out = _clean_output(body.get("text", "") if isinstance(body, dict) else str(body))
        return _collapse_whisper_repetitions(raw_out) if cfg.smart_polish else raw_out

    # Chat Completions with input_audio: many proxies (Newmesh/OneAPI) decode WAV much more reliably than MP3
    send_bytes = wav_fallback_bytes if wav_fallback_bytes is not None else audio_bytes
    send_fmt = "wav" if wav_fallback_bytes is not None else audio_fmt
    b64_audio = base64.b64encode(send_bytes).decode("ascii")
    prompt = _build_prompt(cfg, mode)
    payload = {
        "model": model_id,
        "temperature": 0.0,
        "max_tokens": 1024,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": b64_audio,
                            "format": send_fmt,
                        },
                    },
                ],
            }
        ],
    }

    resp = client.post(
        f"{norm_url}/chat/completions",
        headers={**headers, "Content-Type": "application/json"},
        json=payload,
    )
    if resp.status_code >= 400:
        raise RuntimeError(f"Custom API HTTP {resp.status_code}: {resp.text[:220]}")

    data = resp.json()
    if isinstance(data, dict) and data.get("error"):
        err_obj = data["error"]
        msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
        raise RuntimeError(f"Custom API error: {msg}")

    choices = data.get("choices") or []
    if not choices:
        return ""
    msg = choices[0].get("message") or {}
    content = msg.get("content", "")
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return _clean_output(str(content))


def _invoke_profile(
    audio_bytes: bytes,
    mime_type: str,
    audio_fmt: str,
    cfg: TomFlowConfig,
    profile: ApiProfile,
    mode: Literal["dictate", "translate_en"],
    wav_fallback_bytes: bytes | None = None,
) -> str:
    if profile.provider_type == "custom_openai":
        return _transcribe_custom_openai(
            audio_bytes,
            audio_fmt,
            cfg,
            profile,
            mode,
            wav_fallback_bytes=wav_fallback_bytes,
        )
    return _transcribe_official_gemini(audio_bytes, mime_type, cfg, profile, mode)


def _invoke_with_hard_timeout(
    audio_bytes: bytes,
    mime_type: str,
    audio_fmt: str,
    cfg: TomFlowConfig,
    profile: ApiProfile,
    mode: Literal["dictate", "translate_en"],
    wav_fallback_bytes: bytes | None = None,
) -> str:
    fut = _CALL_EXECUTOR.submit(
        _invoke_profile,
        audio_bytes,
        mime_type,
        audio_fmt,
        cfg,
        profile,
        mode,
        wav_fallback_bytes,
    )
    try:
        return fut.result(timeout=PER_PROFILE_TIMEOUT_S)
    except FuturesTimeoutError as exc:
        raise TimeoutError(
            f"'{profile.name}' timed out after {int(PER_PROFILE_TIMEOUT_S)}s."
        ) from exc


def transcribe_audio_bytes(
    audio_bytes: bytes,
    mime_type: str,
    audio_fmt: str,
    cfg: TomFlowConfig,
    mode: Literal["dictate", "translate_en"] = "dictate",
    wav_fallback_bytes: bytes | None = None,
) -> TranscriptionOutcome:
    t0 = time.perf_counter()
    primary = cfg.get_active_profile()
    try:
        text = _invoke_with_hard_timeout(
            audio_bytes,
            mime_type,
            audio_fmt,
            cfg,
            primary,
            mode,
            wav_fallback_bytes=wav_fallback_bytes,
        )
        ms = int((time.perf_counter() - t0) * 1000)
        return TranscriptionOutcome(text=text, provider_name=primary.name, used_fallback=False, latency_ms=ms)
    except Exception as primary_exc:
        fallbacks = cfg.get_fallback_candidates()
        if not fallbacks:
            raise primary_exc

        errors = [f"{primary.name}: {primary_exc}"]
        for fb in fallbacks:
            try:
                text = _invoke_with_hard_timeout(
                    audio_bytes,
                    mime_type,
                    audio_fmt,
                    cfg,
                    fb,
                    mode,
                    wav_fallback_bytes=wav_fallback_bytes,
                )
                ms = int((time.perf_counter() - t0) * 1000)
                return TranscriptionOutcome(
                    text=text,
                    provider_name=fb.name,
                    used_fallback=True,
                    fallback_reason=str(primary_exc),
                    latency_ms=ms,
                )
            except Exception as fb_exc:
                errors.append(f"{fb.name}: {fb_exc}")

        raise RuntimeError(" | ".join(errors)) from primary_exc


def transcribe_wav_bytes(
    wav_bytes: bytes,
    cfg: TomFlowConfig,
    mode: Literal["dictate", "translate_en"] = "dictate",
) -> str:
    return transcribe_audio_bytes(wav_bytes, "audio/wav", "wav", cfg, mode=mode).text
