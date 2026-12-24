"""Tests for RFC 6455 WebSocket frames, ur-PK setup lock, Smart Polish & HTTP 429 fallback."""
from __future__ import annotations

import socket
import struct
import sys
import unittest
import urllib.error
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent / "src" / "opt" / "vx-voice-input"
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

from backend import gemini_api, gemini_live, ws_client  # noqa: E402


class TestGeminiAndWs(unittest.TestCase):
    def test_ws_frame_roundtrip_and_close(self) -> None:
        payload = b"vx-voice-input-frame-" * 8
        frame = ws_client.encode_client_frame(payload, opcode=0x1, mask_key=b"\x01\x02\x03\x04")
        a, b = socket.socketpair()
        try:
            a.sendall(frame)
            fin, opcode, decoded = ws_client.read_frame(b)
            self.assertTrue(fin)
            self.assertEqual(opcode, 0x1)
            self.assertEqual(decoded, payload)
        finally:
            a.close()
            b.close()

        code, reason = ws_client.parse_close_payload(struct.pack("!H", 1008) + b"quota")
        self.assertEqual(code, 1008)
        self.assertEqual(reason, "quota")

    def test_ur_pk_setup_locks_script(self) -> None:
        msg = gemini_live.build_setup_payload("gemini-transcribe-live-1", "ur-PK", smart_polish=True)
        setup = msg["setup"]
        self.assertEqual(setup["inputAudioTranscription"]["languageCodes"], ["ur-PK"])
        self.assertEqual(setup["inputAudioTranscription"]["mode"], "SMART")
        self.assertIn("NEVER use Devanagari", setup["systemInstruction"]["parts"][0]["text"])

    def test_smart_polish_http_429_fallback(self) -> None:
        seen = []

        def mock_post(url, body, headers, timeout):
            seen.append(url)
            if "gemini-3.5-flash-lite" in url:
                raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
            return 200, {"candidates": [{"content": {"parts": [{"text": "میرے لیے ایک ٹیبلٹ لے کے آؤ۔"}]}}]}

        res = gemini_api.polish_and_translate(
            "میرے لیے ایک لیپ ٹاپ سوری ٹیبلٹ لے کے آؤ",
            "ur-PK",
            "none",
            "DUMMY_KEY",
            "auto",
            smart_polish=True,
            _requester=mock_post,
        )
        self.assertEqual(res["model"], "gemini-3.1-flash-lite")
        self.assertTrue(res["fallback_used"])
        self.assertEqual(len(seen), 2)

    def test_custom_dictionary_injected(self) -> None:
        inst = gemini_api.build_polish_instruction(
            "ur-PK",
            "none",
            smart_polish=True,
            custom_dictionary=["Vespronix", "Antigravity"],
        )
        self.assertIn("Vespronix, Antigravity", inst)


if __name__ == "__main__":
    unittest.main()
