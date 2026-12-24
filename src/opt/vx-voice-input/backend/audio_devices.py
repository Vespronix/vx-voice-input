"""Microphone input device enumeration via PipeWire/PulseAudio or PyAudio."""
from __future__ import annotations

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
