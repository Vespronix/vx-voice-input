"""Gemini Live API streaming STT manager with auto-fallback and 10-min reconnect."""
from __future__ import annotations

import base64
import json
import queue
import shutil
import subprocess
import threading
import time
from typing import Any

from . import languages
from .ws_client import SimpleWebSocket, WebSocketClosedError, WebSocketError, WebSocketHandshakeError

LIVE_WS_BASE = (
    "wss://generativelanguage.googleapis.com/ws/"
    "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
)

TRANSCRIBE_FALLBACK_CHAIN = ("gemini-transcribe-live-1", "gemini-3.5-transcribe-live")

SAMPLE_RATE = 16000
CHANNELS = 1
CHUNK_BYTES = 3200  # 100ms of 16kHz 16-bit mono PCM
RECONNECT_AFTER_SECS = 570  # 9m 30s (safely before 10-minute session cap)


class TranscriptAccumulator:
    """Zero-loss accumulator for long multi-sentence voice dictation streams.

    Prevents earlier clauses from being overwritten when Gemini starts a new
    interim utterance after a breath/pause without emitting a prior final event.
    """

    def __init__(self) -> None:
        self.segments: list[str] = []
        self.current_interim: str = ""

    def _append_segment(self, text: str) -> None:
        clean = (text or "").strip()
        if not clean:
            return
        if not self.segments or self.segments[-1] != clean:
            self.segments.append(clean)

    def full_text(self) -> str:
        parts = list(self.segments)
        if self.current_interim.strip():
            if not parts or parts[-1] != self.current_interim.strip():
                parts.append(self.current_interim.strip())
        return " ".join(parts).strip()

    def on_interim(self, text: str) -> str:
        clean = (text or "").strip()
        if not clean:
            return self.full_text()
        prev = self.current_interim.strip()
        if prev:
            prev_words = prev.split()
            new_words = clean.split()
            prefix_match = (
                clean.startswith(prev[: min(len(prev), 12)])
                or prev.startswith(clean[: min(len(clean), 12)])
                or (len(prev_words) >= 2 and len(new_words) >= 2 and prev_words[:2] == new_words[:2])
                or (len(prev_words) == 1 and len(new_words) >= 1 and prev_words[0] == new_words[0])
            )
            if not prefix_match:
                # Gemini began a brand-new clause after a pause — flush previous interim safely.
                self._append_segment(prev)
        self.current_interim = clean
        return self.full_text()

    def on_final(self, text: str) -> str:
        clean = (text or "").strip()
        if clean:
            self._append_segment(clean)
            self.current_interim = ""
        return self.full_text()

    def on_turn_complete(self) -> str:
        if self.current_interim.strip():
            self._append_segment(self.current_interim)
            self.current_interim = ""
        return self.full_text()

    def finalize(self) -> str:
        if self.current_interim.strip():
            self._append_segment(self.current_interim)
            self.current_interim = ""
        return " ".join(self.segments).strip()

    def preedit_window(self, max_chars: int = 220) -> str:
        full = self.full_text()
        if len(full) <= max_chars:
            return full
        return "…" + full[-(max_chars - 1) :]


def build_setup_payload(
    model: str,
    input_language: str = "ur-PK",
    smart_polish: bool = True,
    include_audio_tx: bool = True,
) -> dict[str, Any]:
    """Build Gemini Live BidiGenerateContent setup frame locked to input_language."""
    lang_info = languages.get_language_by_code(input_language)
    lang_code = lang_info.get("code") or input_language
    lang_name = lang_info.get("name") or input_language
    script_rule = languages.get_script_instruction(lang_code)

    setup: dict[str, Any] = {
        "model": f"models/{model}",
        "generationConfig": {
            "responseModalities": ["TEXT"],
        },
        "systemInstruction": {
            "parts": [
                {
                    "text": (
                        f"You are a precise real-time speech transcription engine. "
                        f"Transcribe incoming speech strictly in {lang_name} ({lang_code}). "
                        f"{script_rule} "
                        "Output ONLY the spoken transcript with natural punctuation and no commentary."
                    )
                }
            ]
        },
    }

    if include_audio_tx:
        setup["inputAudioTranscription"] = {
            "languageCodes": [lang_code],
            "mode": "SMART" if smart_polish else "VERBATIM",
        }

    return {"setup": setup}


def resolve_transcribe_models(model_pref: str | None) -> list[str]:
    pref = (model_pref or "auto").strip()
    if pref == "gemini-transcribe-live-1":
        return ["gemini-transcribe-live-1"]
    if pref == "gemini-3.5-transcribe-live":
        return ["gemini-3.5-transcribe-live"]
    return list(TRANSCRIBE_FALLBACK_CHAIN)


def parse_server_content(message: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize Gemini Live BidiGenerateContent JSON into UI transcription events."""
    events: list[dict[str, Any]] = []
    server_content = message.get("serverContent")
    if not isinstance(server_content, dict):
        return events

    interim = server_content.get("interimInputTranscription")
    if isinstance(interim, dict):
        text = interim.get("text")
        if isinstance(text, str) and text:
            events.append({"type": "interim", "text": text})

    seen_finals: set[str] = set()
    final_tx = server_content.get("inputTranscription")
    if isinstance(final_tx, dict):
        text = final_tx.get("text")
        if isinstance(text, str) and text.strip():
            clean = text.strip()
            seen_finals.add(clean)
            events.append({"type": "final", "text": clean})

    model_turn = server_content.get("modelTurn")
    if isinstance(model_turn, dict):
        parts = model_turn.get("parts") or []
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                clean = part["text"].strip()
                if clean and clean not in seen_finals:
                    seen_finals.add(clean)
                    events.append({"type": "final", "text": clean})

    if server_content.get("turnComplete") is True:
        events.append({"type": "turn_complete"})

    return events


class AudioCapture:
    """Cross-backend 16kHz 16-bit mono PCM microphone capture."""

    def __init__(self, device: str = "default") -> None:
        self._proc: subprocess.Popen[bytes] | None = None
        self._pa = None
        self._stream = None
        self.device = (device or "default").strip() or "default"
        self.backend_name = ""

    def start(self) -> None:
        pw_record = shutil.which("pw-record")
        if pw_record and not self.device.startswith("pyaudio:"):
            try:
                cmd = [
                    pw_record,
                    "--format=s16",
                    f"--rate={SAMPLE_RATE}",
                    f"--channels={CHANNELS}",
                ]
                if self.device != "default":
                    cmd.append(f"--target={self.device}")
                cmd.extend(["--raw", "-"])
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
                self.backend_name = "pw-record"
                return
            except OSError:
                self._proc = None

        parec = shutil.which("parec")
        if parec and not self.device.startswith("pyaudio:"):
            try:
                cmd = [
                    parec,
                    "--format=s16le",
                    f"--rate={SAMPLE_RATE}",
                    f"--channels={CHANNELS}",
                ]
                if self.device != "default":
                    cmd.append(f"--device={self.device}")
                self._proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                )
                self.backend_name = "parec"
                return
            except OSError:
                self._proc = None

        try:
            import pyaudio  # type: ignore

            pa = pyaudio.PyAudio()
            kwargs: dict[str, Any] = {
                "format": pyaudio.paInt16,
                "channels": CHANNELS,
                "rate": SAMPLE_RATE,
                "input": True,
                "frames_per_buffer": CHUNK_BYTES // 2,
            }
            if self.device.startswith("pyaudio:"):
                try:
                    kwargs["input_device_index"] = int(self.device.split(":", 1)[1])
                except ValueError:
                    pass
            stream = pa.open(**kwargs)
            self._pa = pa
            self._stream = stream
            self.backend_name = "pyaudio"
            return
        except Exception as exc:
            raise RuntimeError(
                f"No working microphone capture backend found (pw-record/parec/pyaudio): {exc}"
            ) from exc

    def read_chunk(self) -> bytes:
        if self._proc and self._proc.stdout:
            data = self._proc.stdout.read(CHUNK_BYTES)
            return data or b""
        if self._stream:
            try:
                return self._stream.read(CHUNK_BYTES // 2, exception_on_overflow=False)
            except Exception:
                return b""
        return b""

    def stop(self) -> None:
        if self._proc:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=1.5)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None
        if self._stream:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        if self._pa:
            try:
                self._pa.terminate()
            except Exception:
                pass
            self._pa = None


class LiveTranscribeManager:
    """Manages one active Gemini Live STT session and broadcasts SSE events."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue[dict[str, Any]]] = []
        self._stop_event = threading.Event()
        self._worker: threading.Thread | None = None
        self.running = False
        self.active_model = ""

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        q: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def _emit(self, event: dict[str, Any]) -> None:
        with self._lock:
            subs = list(self._subscribers)
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except queue.Empty:
                    pass

    def start(
        self,
        api_key: str,
        model_pref: str = "auto",
        input_language: str = "ur-PK",
        smart_polish: bool = True,
        audio_device: str = "default",
        silence_timeout_sec: int = 60,
    ) -> None:
        clean_key = (api_key or "").strip()
        if not clean_key:
            raise ValueError("Gemini API key is required for API Mode dictation.")

        self.stop()
        self._stop_event = threading.Event()
        self.running = True
        try:
            timeout_s = max(0, int(silence_timeout_sec))
        except (TypeError, ValueError):
            timeout_s = 60
        self._worker = threading.Thread(
            target=self._run_session,
            args=(clean_key, model_pref, input_language, bool(smart_polish), audio_device or "default", timeout_s),
            daemon=True,
        )
        self._worker.start()

    def stop(self) -> None:
        self._stop_event.set()
        worker = self._worker
        if worker and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.5)
        self._worker = None
        self.running = False
        self.active_model = ""

    def _should_fallback(self, exc: Exception) -> bool:
        if isinstance(exc, WebSocketHandshakeError):
            return exc.status_code in (429, 500, 503, 504)
        if isinstance(exc, WebSocketClosedError):
            msg = (exc.reason or "").lower()
            return (
                exc.code in (1008, 1011, 1013)
                or "quota" in msg
                or "resource_exhausted" in msg
                or "429" in msg
                or "overload" in msg
            )
        return False

    def _connect_and_setup(
        self,
        api_key: str,
        model: str,
        input_language: str,
        smart_polish: bool = True,
    ) -> SimpleWebSocket:
        ws_url = f"{LIVE_WS_BASE}?key={api_key}"
        for include_audio_tx in (True, False):
            ws = SimpleWebSocket.connect(ws_url, timeout=15.0)
            setup_msg = build_setup_payload(
                model=model,
                input_language=input_language,
                smart_polish=smart_polish,
                include_audio_tx=include_audio_tx,
            )
            ws.send_text(json.dumps(setup_msg))

            try:
                deadline = time.time() + 10.0
                while time.time() < deadline:
                    raw = ws.recv(timeout=1.0)
                    if raw is None:
                        continue
                    try:
                        data = json.loads(raw)
                    except json.JSONDecodeError:
                        continue
                    if "setupComplete" in data:
                        return ws
                ws.close()
                raise WebSocketError("Timed out waiting for setupComplete from Gemini Live API.")
            except WebSocketClosedError as exc:
                ws.close()
                # If a model revision rejects inputAudioTranscription (1007), retry with systemInstruction only.
                if include_audio_tx and exc.code == 1007:
                    continue
                raise
        raise WebSocketError("Failed to initialize Gemini Live API session.")

    def _run_session(
        self,
        api_key: str,
        model_pref: str,
        input_language: str,
        smart_polish: bool = True,
        audio_device: str = "default",
        silence_timeout_sec: int = 60,
    ) -> None:
        import array
        import math

        from . import logger

        capture = AudioCapture(device=audio_device)
        models = resolve_transcribe_models(model_pref)
        model_idx = 0
        last_activity_ts = time.time()

        def _chunk_has_voice(pcm: bytes) -> bool:
            if not pcm or len(pcm) < 2:
                return False
            arr = array.array("h")
            arr.frombytes(pcm[: len(pcm) - (len(pcm) % 2)])
            if not arr:
                return False
            rms = math.sqrt(sum(float(s) * float(s) for s in arr) / len(arr))
            return rms >= 180.0

        try:
            capture.start()
        except Exception as exc:
            self._emit({"type": "error", "message": str(exc)})
            self.running = False
            self._emit({"type": "stopped"})
            return

        self._emit({"type": "status", "message": f"Connecting ({models[model_idx]})..."})

        try:
            while not self._stop_event.is_set() and model_idx < len(models):
                model = models[model_idx]
                self.active_model = model
                ws: SimpleWebSocket | None = None
                session_reconnect = threading.Event()

                try:
                    ws = self._connect_and_setup(api_key, model, input_language, smart_polish)
                    self._emit({"type": "status", "message": f"Listening ({model})..."})
                    session_started = time.time()

                    def _sender(sock_ref: SimpleWebSocket) -> None:
                        nonlocal last_activity_ts
                        while not self._stop_event.is_set() and not session_reconnect.is_set():
                            if silence_timeout_sec > 0 and (time.time() - last_activity_ts) >= silence_timeout_sec:
                                logger.log_event("live_stt", f"auto_stop_silence secs={silence_timeout_sec}")
                                self._emit({
                                    "type": "status",
                                    "message": f"Auto-stopped after {silence_timeout_sec}s of silence.",
                                })
                                self._stop_event.set()
                                break
                            if (time.time() - session_started) >= RECONNECT_AFTER_SECS:
                                session_reconnect.set()
                                break
                            chunk = capture.read_chunk()
                            if not chunk:
                                time.sleep(0.02)
                                continue
                            if _chunk_has_voice(chunk):
                                last_activity_ts = time.time()
                            payload = {
                                "realtimeInput": {
                                    "audio": {
                                        "mimeType": f"audio/pcm;rate={SAMPLE_RATE}",
                                        "data": base64.b64encode(chunk).decode("ascii"),
                                    }
                                }
                            }
                            try:
                                sock_ref.send_text(json.dumps(payload))
                            except Exception as send_exc:
                                logger.log_event("live_stt", f"ws_send_error {send_exc}", level="WARN")
                                session_reconnect.set()
                                break

                    sender_thread = threading.Thread(target=_sender, args=(ws,), daemon=True)
                    sender_thread.start()

                    while not self._stop_event.is_set() and not session_reconnect.is_set():
                        raw = ws.recv(timeout=0.35)
                        if raw is None:
                            continue
                        try:
                            data = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        for evt in parse_server_content(data):
                            if evt.get("type") in ("interim", "final"):
                                last_activity_ts = time.time()
                            self._emit(evt)

                    if self._stop_event.is_set():
                        try:
                            ws.send_text(json.dumps({"realtimeInput": {"audioStreamEnd": True}}))
                        except Exception:
                            pass
                        drain_until = time.time() + 1.8
                        while time.time() < drain_until:
                            raw = ws.recv(timeout=0.15)
                            if raw is None:
                                continue
                            try:
                                data = json.loads(raw)
                            except json.JSONDecodeError:
                                continue
                            evts = parse_server_content(data)
                            saw_done = False
                            for evt in evts:
                                self._emit(evt)
                                if evt.get("type") == "turn_complete":
                                    saw_done = True
                            if saw_done:
                                break
                        break

                    if session_reconnect.is_set() and not self._stop_event.is_set():
                        self._emit({"type": "status", "message": f"Reconnecting ({model})..."})
                        continue

                except (WebSocketHandshakeError, WebSocketClosedError, WebSocketError) as exc:
                    if self._stop_event.is_set():
                        break
                    if model_idx + 1 < len(models) and self._should_fallback(exc):
                        next_model = models[model_idx + 1]
                        self._emit(
                            {
                                "type": "status",
                                "message": f"Switching to backup model ({next_model})...",
                            }
                        )
                        model_idx += 1
                        continue
                    safe_msg = str(exc).replace(api_key, "[REDACTED]")
                    self._emit({"type": "error", "message": safe_msg})
                    break
                except Exception as exc:
                    if not self._stop_event.is_set():
                        safe_msg = str(exc).replace(api_key, "[REDACTED]")
                        self._emit({"type": "error", "message": f"Live transcription error: {safe_msg}"})
                    break
                finally:
                    if ws is not None:
                        ws.close()
        finally:
            capture.stop()
            self.running = False
            self.active_model = ""
            self._emit({"type": "stopped"})
