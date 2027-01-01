"""Microphone input device enumeration and RMS level sampling via PipeWire/PulseAudio or PyAudio."""
from __future__ import annotations

import array
import math
import shutil
import subprocess
from typing import Any


def list_input_devices() -> list[dict[str, Any]]:
    """Return available audio capture devices with 'default' always first."""
    devices: list[dict[str, Any]] = [{"id": "default", "name": "System Default Microphone"}]
    seen: set[str] = {"default"}

    pactl = shutil.which("pactl")
    if pactl:
        try:
            proc = subprocess.run(
                [pactl, "list", "short", "sources"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                for line in proc.stdout.splitlines():
                    parts = line.split("\t")
                    if len(parts) < 2:
                        continue
                    source_name = parts[1].strip()
                    if not source_name or source_name.endswith(".monitor") or source_name in seen:
                        continue
                    seen.add(source_name)
                    pretty = source_name.replace("alsa_input.", "").replace("_", " ").replace(".", " ").strip()
                    devices.append({"id": source_name, "name": pretty or source_name})
                return devices
        except Exception:
            pass

    try:
        import pyaudio  # type: ignore

        pa = pyaudio.PyAudio()
        try:
            for idx in range(pa.get_device_count()):
                info = pa.get_device_info_by_index(idx)
                if int(info.get("maxInputChannels", 0)) > 0:
                    name = str(info.get("name") or f"Input Device {idx}").strip()
                    dev_id = f"pyaudio:{idx}"
                    if dev_id not in seen:
                        seen.add(dev_id)
                        devices.append({"id": dev_id, "name": name})
        finally:
            pa.terminate()
    except Exception:
        pass

    return devices


def _pcm16_rms(raw: bytes) -> float:
    if not raw or len(raw) < 2:
        return 0.0
    samples = array.array("h")
    usable = raw[: len(raw) - (len(raw) % 2)]
    samples.frombytes(usable)
    if not samples:
        return 0.0
    sq = sum(float(s) * float(s) for s in samples)
    return math.sqrt(sq / len(samples))


def sample_input_level(device_id: str = "default", duration_ms: int = 120) -> dict[str, Any]:
    """Capture a brief RMS microphone level (0..100) for Settings -> Audio mic testing."""
    secs = max(0.06, min(0.4, duration_ms / 1000.0))
    parec = shutil.which("parec")
    if parec:
        cmd = [parec, "--rate=16000", "--channels=1", "--format=s16le"]
        if device_id and device_id != "default" and not device_id.startswith("pyaudio:"):
            cmd.extend(["--device", device_id])
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                raw = proc.stdout.read(int(16000 * 2 * secs)) if proc.stdout else b""
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=0.5)
                except Exception:
                    proc.kill()
            rms = _pcm16_rms(raw)
            level = int(min(100, max(0, (rms / 6000.0) * 100.0)))
            return {"ok": True, "level": level}
        except Exception:
            pass

    try:
        import pyaudio  # type: ignore

        pa = pyaudio.PyAudio()
        try:
            idx = None
            if device_id and device_id.startswith("pyaudio:"):
                try:
                    idx = int(device_id.split(":", 1)[1])
                except ValueError:
                    idx = None
            stream = pa.open(
                format=pyaudio.paInt16,
                channels=1,
                rate=16000,
                input=True,
                input_device_index=idx,
                frames_per_buffer=1024,
            )
            try:
                frames = int(16000 * secs)
                raw = stream.read(frames, exception_on_overflow=False)
            finally:
                stream.stop_stream()
                stream.close()
            rms = _pcm16_rms(raw)
            level = int(min(100, max(0, (rms / 6000.0) * 100.0)))
            return {"ok": True, "level": level}
        finally:
            pa.terminate()
    except Exception:
        return {"ok": False, "level": 0}
