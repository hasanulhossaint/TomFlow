from __future__ import annotations

import io
import threading
from typing import Callable

import numpy as np
import sounddevice as sd
from scipy.io import wavfile


SAMPLE_RATE = 16000
CHANNELS = 1
MIN_VOICED_SECONDS = 0.28


def list_input_devices() -> list[str]:
    """Return unique input microphone names available on Windows."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass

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
    """Resolve device index, defaulting to OS active mic when set to 'auto'."""
    try:
        sd._terminate()
        sd._initialize()
    except Exception:
        pass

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
    """Play a subtle non-intrusive synthesized chime without disk audio files."""
    if not enabled:
        return

    def _worker() -> None:
        try:
            sr = 24000
            if kind == "start":
                freqs = [(580.0, 0.045), (780.0, 0.055)]
                gain = 0.06
            elif kind == "stop":
                freqs = [(640.0, 0.045), (480.0, 0.055)]
                gain = 0.055
            elif kind == "cancel":
                freqs = [(340.0, 0.07)]
                gain = 0.05
            else:
                freqs = [(260.0, 0.08), (220.0, 0.09)]
                gain = 0.06

            segments: list[np.ndarray] = []
            for hz, dur in freqs:
                t = np.linspace(0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
                env = np.sin(np.pi * np.linspace(0, 1, len(t), dtype=np.float32))
                tone = np.sin(2.0 * np.pi * hz * t) * env * gain
                segments.append(tone)

            audio = np.concatenate(segments)
            sd.play(audio, samplerate=sr, blocking=True)
        except Exception:
            pass

    threading.Thread(target=_worker, daemon=True).start()


def trim_silence_and_gate(samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Trim leading/trailing silence and suppress steady room fan hum in RAM."""
    if samples.size == 0:
        return samples

    frame_len = int(sample_rate * 0.02)  # 20ms frames
    if samples.size < frame_len * 3:
        return samples

    num_frames = samples.size // frame_len
    trimmed = samples[: num_frames * frame_len].reshape(num_frames, frame_len)
    rms_per_frame = np.sqrt(np.mean(trimmed * trimmed, axis=1) + 1e-12)

    # Adaptive noise floor from quietest 20% of frames
    noise_floor = float(np.percentile(rms_per_frame, 20))
    speech_threshold = max(0.008, noise_floor * 2.4)

    voiced_indices = np.where(rms_per_frame >= speech_threshold)[0]
    if voiced_indices.size == 0:
        # Check absolute peak just in case the user spoke very softly
        if float(np.max(np.abs(samples))) < 0.015:
            return np.array([], dtype=np.float32)
        return samples

    pad_frames = 6  # ~120ms natural margin
    start_frame = max(0, int(voiced_indices[0]) - pad_frames)
    end_frame = min(num_frames - 1, int(voiced_indices[-1]) + pad_frames)

    start_sample = start_frame * frame_len
    end_sample = min(samples.size, (end_frame + 1) * frame_len)
    result = samples[start_sample:end_sample].copy()

    # Gentle soft noise gate on quiet segments below noise floor
    if noise_floor > 0.001:
        gate_mask = np.repeat(rms_per_frame[start_frame : end_frame + 1] >= noise_floor * 1.4, frame_len)
        gate_len = min(len(gate_mask), len(result))
        attenuation = np.where(gate_mask[:gate_len], 1.0, 0.25).astype(np.float32)
        result[:gate_len] *= attenuation

    # Compact excessively long mid-speech silent pauses (>500ms -> 200ms) for faster API turnaround
    sub_rms = rms_per_frame[start_frame : end_frame + 1]
    quiet_mask = sub_rms < speech_threshold
    if np.any(quiet_mask) and result.size >= sub_rms.size * frame_len:
        kept_chunks: list[np.ndarray] = []
        silent_run = 0
        max_pause_frames = 10  # 200ms max pause preserved between clauses
        long_pause_trigger = 25  # only compact pauses longer than 500ms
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
                    # Scale speech RMS nicely into 0.0 .. 1.0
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
                    blocksize=int(SAMPLE_RATE * 0.025),  # ~40Hz level updates
                    callback=_callback,
                )
                self._stream.start()
            except Exception as exc:
                self._is_recording = False
                self._stream = None
                raise RuntimeError(f"Microphone unavailable: {exc}") from exc

    def stop_and_encode_audio(
        self,
        silence_trim: bool = True,
        smart_compress: bool = True,
    ) -> tuple[bytes, str, str] | None:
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

        # Normalize softly if very quiet without clipping
        peak = float(np.max(np.abs(audio)))
        if 0.01 < peak < 0.35:
            audio = np.clip(audio * (0.65 / peak), -0.98, 0.98)

        pcm16 = (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16)

        # Compress clips >= 0.8s into compact 40kbps MP3 in RAM (~84% smaller than WAV)
        if smart_compress and audio.size >= int(SAMPLE_RATE * 0.8):
            try:
                import lameenc

                encoder = lameenc.Encoder()
                encoder.set_bit_rate(40)
                encoder.set_in_sample_rate(SAMPLE_RATE)
                encoder.set_channels(1)
                encoder.set_quality(5)
                mp3_bytes = bytes(encoder.encode(pcm16.tobytes()) + encoder.flush())
                if len(mp3_bytes) > 256:
                    return mp3_bytes, "audio/mp3", "mp3"
            except Exception:
                pass

        buf = io.BytesIO()
        wavfile.write(buf, SAMPLE_RATE, pcm16)
        return buf.getvalue(), "audio/wav", "wav"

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
                stream.close()
            except Exception:
                pass
