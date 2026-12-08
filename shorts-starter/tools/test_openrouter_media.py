import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import openrouter_media as media


class OpenRouterMediaTest(unittest.TestCase):
    def test_image_and_speech_payloads(self):
        calls = []
        wav = b"RIFF\x04\x00\x00\x00WAVE"

        def reply(req, timeout):
            self.assertEqual(req.headers["Authorization"], "Bearer mock-token")
            self.assertNotIn("mock-token", req.full_url)
            calls.append((req.full_url, json.loads(req.data)))
            if req.full_url.endswith("/audio/speech"):
                return io.BytesIO(wav)
            return io.BytesIO(b'{"choices":[{"message":{"images":[{"image_url":{"url":"data:image/png;base64,iVBORw0KGgo="}}]}}]}')

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / "still.png"
            audio = root / "take.wav"
            narration = root / "narration.json"
            narration.write_text(json.dumps({
                "model": "gemini-3.1-flash-tts-preview", "voice": "Fenrir", "sentences": ["하나", "둘"],
            }), encoding="utf-8")
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "mock-token"}), patch.object(media, "urlopen", reply):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(media.main(["image", str(image), "지도 배경"]), 0)
                    self.assertEqual(media.main(["speech", str(narration), str(audio)]), 0)
                    self.assertEqual(media.main(["image", str(image), "덮어쓰기 시험"]), 1)
            self.assertEqual(image.read_bytes(), b"\x89PNG\r\n\x1a\n")
            self.assertEqual(audio.read_bytes(), wav)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1]["image_config"]["aspect_ratio"], "9:16")
        self.assertEqual(calls[1][1], {"model": "google/gemini-3.1-flash-tts-preview", "input": "하나\n\n둘",
                                       "voice": "Fenrir", "response_format": "wav"})
