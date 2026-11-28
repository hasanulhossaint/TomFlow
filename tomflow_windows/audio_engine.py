from __future__ import annotations

import io
import sys
import threading
from typing import Callable

import numpy as np
import sounddevice as sd
from scipy.io import wavfile

if sys.platform == "win32":
    import winsound
else:
    winsound = None


SAMPLE_RATE = 16000
CHANNELS = 1
MIN_VOICED_SECONDS = 0.24

_CUE_WAV_CACHE: dict[str, bytes] = {}


def _build_cue_wav(kind: str) -> bytes:
    cached = _CUE_WAV_CACHE.get(kind)
    if cached is not None:
        return cached

    sr = 24000
    if kind == "start":
        freqs = [(580.0, 0.042), (780.0, 0.05)]
        gain = 0.06
    elif kind == "stop":
        freqs = [(640.0, 0.042), (480.0, 0.05)]
        gain = 0.055
    elif kind == "cancel":
        freqs = [(340.0, 0.065)]
        gain = 0.05
    else:
        freqs = [(260.0, 0.075), (220.0, 0.08)]
        gain = 0.06

    segments: list[np.ndarray] = []
    for hz, dur in freqs:
        t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
        env = np.sin(np.pi * np.linspace(0, 1, len(t), dtype=np.float32))
        tone = np.sin(2.0 * np.pi * hz * t) * env * gain
        segments.append(tone)

    pcm16 = (np.clip(np.concatenate(segments), -1.0, 1.0) * 32767.0).astype(np.int16)
    buf = io.BytesIO()
    wavfile.write(buf, sr, pcm16)
    data = buf.getvalue()
    _CUE_WAV_CACHE[kind] = data
    return data


def list_input_devices() -> list[str]:
    """Return unique input microphone names available on Windows."""
    names: list[str] = []
    try:
        devices = sd.query_devices()
        seen = set()
        for dev in devices:
            if dev.get("max_input_channels", 0) > 0:
                name = str(dev.get("name", "")).strip()
                if name and name not in seen:
                    seen.add(name)
                    names.append(name)
    except Exception:
        pass
    return names


def resolve_device_index(preferred_name: str) -> int | None:
    """Resolve device index quickly without re-initializing PortAudio."""
    if not preferred_name or preferred_name == "auto":
        return None
    try:
        for idx, dev in enumerate(sd.query_devices()):
            if dev.get("max_input_channels", 0) > 0 and dev.get("name") == preferred_name:
                return idx
    except Exception:
        pass
    return None


def play_soft_cue(kind: str, enabled: bool = True) -> None:
    """Play a subtle non-intrusive chime using WinMM (never contends with PortAudio)."""
    if not enabled:
        return

    wav_data = _build_cue_wav(kind)
    if winsound is not None:
        try:
            winsound.PlaySound(wav_data, winsound.SND_MEMORY | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            return
        except Exception:
            pass


def trim_silence_and_gate(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Trim leading/trailing silence and compact excessively long mid-speech pauses in RAM."""
    if samples.size == 0:
        return samples

    frame_len = int(sample_rate * 0.02)  # 20ms frames
    if samples.size < frame_len * 3:
        return samples

    num_frames = samples.size // frame_len
    trimmed = samples[: num_frames * frame_len].reshape(num_frames, frame_len)
    rms_per_frame = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-12)

    noise_floor = float(np.percentile(rms_per_frame, 20))
    speech_threshold = max(0.005, noise_floor * 2.1)

    voiced_indices = np.where(rms_per_frame >= speech_threshold)[0]
    if voiced_indices.size == 0:
        if float(np.max(np.abs(samples))) < 0.012:
            return np.array([], dtype=np.float32)
        return samples

    pad_frames = 9  # ~180ms margin so opening/closing syllables stay intact
    start_frame = max(0, int(voiced_indices[0]) - pad_frames)
    end_frame = min(num_frames - 1, int(voiced_indices[-1]) + pad_frames)

    start_sample = start_frame * frame_len
    end_sample = min(samples.size, (end_frame + 1) * frame_len)
    result = samples[start_sample:end_sample].copy()

    # Compact excessively long silent pauses (>650ms -> 220ms)
    sub_rms = rms_per_frame[start_frame : end_frame + 1]
    quiet_mask = sub_rms < speech_threshold
    if np.any(quiet_mask) and result.size >= sub_rms.size * frame_len:
        kept_chunks: list[np.ndarray] = []
        silent_run = 0
        max_pause_frames = 11  # 220ms max pause preserved
        long_pause_trigger = 32  # 640ms trigger
        idx = 0
        n_sub = len(sub_rms)
        while idx < n_sub:
            if not quiet_mask[idx]:
                if silent_run > 0:
                    keep = min(silent_run, max_pause_frames) if silent_run >= long_pause_trigger else silent_run
                    s0 = (idx - silent_run) * frame_len
                    kept_chunks.append(result[s0 : s0 + keep * frame_len])
                    silent_run = 0
                s0 = idx * frame_len
                kept_chunks.append(result[s0 : s0 + frame_len])
            else:
                silent_run += 1
            idx += 1
        if silent_run > 0:
            keep = min(silent_run, max_pause_frames) if silent_run >= long_pause_trigger else silent_run
            s0 = (n_sub - silent_run) * frame_len
            kept_chunks.append(result[s0 : s0 + keep * frame_len])
        if kept_chunks:
            tail_start = n_sub * frame_len
            if tail_start < result.size:
                kept_chunks.append(result[tail_start:])
            result = np.concatenate(kept_chunks)

    return result


def encode_pcm_to_wav(pcm16: np.ndarray) -> bytes:
    buf = io.BytesIO()
    wavfile.write(buf, SAMPLE_RATE, pcm16)
    return buf.getvalue()


def encode_pcm_to_mp3(pcm16: np.ndarray) -> bytes | None:
    try:
        import lameenc

        encoder = lameenc.Encoder()
        encoder.set_bit_rate(40)
        encoder.set_in_sample_rate(SAMPLE_RATE)
        encoder.set_channels(1)
        encoder.set_quality(7)  # Fastest encode preset
        mp3_bytes = bytes(encoder.encode(pcm16.tobytes()) + encoder.flush())
        if len(mp3_bytes) > 256:
            return mp3_bytes
    except Exception:
        pass
    return None


class AudioRecorder:
    """In-memory 16kHz mono audio capture with live RMS metering."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frames: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._is_recording = False
        self._level_cb: Callable[[float], None] | None = None

    @property
    def is_recording(self) -> bool:
        return self._is_recording

    def start(
        self,
        device_name: str = "auto",
        on_level: Callable[[float], None] | None = None,
    ) -> None:
        with self._lock:
            if self._is_recording:
                return
            self._frames = []
            self._level_cb = on_level
            device_idx = resolve_device_index(device_name)

            def _callback(indata: np.ndarray, frames: int, time_info, status) -> None:
                if not self._is_recording:
                    return
                mono = indata[:, 0].copy()
                self._frames.append(mono)
                if self._level_cb is not None:
                    rms = float(np.sqrt(np.mean(mono * mono) + 1e-12))
                    normalized = min(1.0, max(0.0, (rms - 0.004) / 0.14))
                    try:
                        self._level_cb(normalized)
                    except Exception:
                        pass

            self._is_recording = True
            try:
                self._stream = sd.InputStream(
                    samplerate=SAMPLE_RATE,
                    channels=CHANNELS,
                    dtype="float32",
                    device=device_idx,
                    blocksize=int(SAMPLE_RATE * 0.025),
                    callback=_callback,
                )
                self._stream.start()
            except Exception as exc:
                self._is_recording = False
                self._stream = None
                raise RuntimeError(f"Microphone unavailable: {exc}") from exc

    def stop_and_capture_pcm(self, silence_trim: bool = True) -> np.ndarray | None:
        """Stop stream and return processed int16 PCM samples in RAM."""
        with self._lock:
            self._is_recording = False
            stream = self._stream
            self._stream = None
            frames = list(self._frames)
            self._frames = []
            self._level_cb = None

        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass

        if not frames:
            return None

        audio = np.concatenate(frames).astype(np.float32)
        if silence_trim:
            audio = trim_silence_and_gate(audio, SAMPLE_RATE)

        if audio.size < int(SAMPLE_RATE * MIN_VOICED_SECONDS):
            return None

        peak = float(np.max(np.abs(audio)))
        if 0.01 < peak < 0.35:
            audio = np.clip(audio * (0.65 / peak), -0.98, 0.98)

        return (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)

    def stop_and_encode_audio(
        self,
        silence_trim: bool = True,
        smart_compress: bool = True,
    ) -> tuple[bytes, str, str] | None:
        pcm16 = self.stop_and_capture_pcm(silence_trim=silence_trim)
        if pcm16 is None:
            return None

        # Short clips (<4s) are <128KB as raw 16kHz WAV — skip MP3 encode/decode overhead for maximum speed
        if smart_compress and pcm16.size >= int(SAMPLE_RATE * 4.0):
            mp3_bytes = encode_pcm_to_mp3(pcm16)
            if mp3_bytes is not None:
                return mp3_bytes, "audio/mpeg", "mp3"

        return encode_pcm_to_wav(pcm16), "audio/wav", "wav"

    def stop_and_encode_wav(self, silence_trim: bool = True) -> bytes | None:
        encoded = self.stop_and_encode_audio(silence_trim=silence_trim, smart_compress=False)
        return encoded[0] if encoded else None

    def cancel(self) -> None:
        with self._lock:
            self._is_recording = False
            stream = self._stream
            self._stream = None
            self._frames = []
            self._level_cb = None

        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
