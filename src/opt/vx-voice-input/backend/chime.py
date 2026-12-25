"""Cross-platform non-blocking audio chime generator for dictation start/stop cues."""
from __future__ import annotations

import io
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import wave


def _build_chime_wav(frequencies: tuple[float, ...], duration_ms: int = 85, sample_rate: int = 22050) -> bytes:
    frames = int(sample_rate * (duration_ms / 1000.0))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        for freq in frequencies:
            for i in range(frames):
                t = i / sample_rate
                env = min(1.0, i / 120.0) * min(1.0, (frames - i) / 240.0)
                sample = int(9500 * env * math.sin(2.0 * math.pi * freq * t))
                wf.writeframesraw(struct.pack("<h", max(-32768, min(32767, sample))))
    return buf.getvalue()


def play_chime(kind: str = "start") -> None:
    """Play a gentle rising (start) or falling (stop) cue asynchronously across Linux/Windows/macOS."""
    freqs = (587.33, 880.0) if kind == "start" else (783.99, 523.25)

    def _worker() -> None:
        wav_bytes = _build_chime_wav(freqs)
        if sys.platform == "win32":
            try:
                import winsound

                winsound.PlaySound(wav_bytes, winsound.SND_MEMORY)
                return
            except Exception:
                return

        if sys.platform == "darwin":
            afplay = shutil.which("afplay")
            if not afplay:
                return
            tmp_path = ""
            try:
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
                    tf.write(wav_bytes)
                    tmp_path = tf.name
                subprocess.run(
                    [afplay, tmp_path],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2.5,
                    check=False,
                )
            except Exception:
                pass
            finally:
                if tmp_path:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
            return

        for tool, args in (
            ("pw-play", ["-"]),
            ("paplay", ["--raw=no"]),
            ("aplay", ["-q", "-"]),
        ):
            binary = shutil.which(tool)
            if not binary:
                continue
            cmd = [binary] if tool == "paplay" else [binary, *args]
            try:
                subprocess.run(
                    cmd,
                    input=wav_bytes,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=2.5,
                    check=False,
                )
                return
            except Exception:
                continue

    threading.Thread(target=_worker, daemon=True).start()
