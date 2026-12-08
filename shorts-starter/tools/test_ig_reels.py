import contextlib
import io
import json
import os
import unittest
from urllib.parse import parse_qs
from unittest.mock import patch

import ig_reels


class ReelsTest(unittest.TestCase):
    def invoke(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = ig_reels.main(args)
        return code, output.getvalue()

    def test_create_status_and_publish(self):
        calls = []

        def reply(request, timeout):
            method = request.get_method()
            self.assertEqual(request.headers["Authorization"], "Bearer mock-token")
            self.assertTrue(request.full_url.startswith("https://graph.facebook.com/v22.0/"))
            self.assertNotIn("mock-token", request.full_url)
            calls.append((method, parse_qs((request.data or b"").decode())))
            if method == "GET":
                return io.BytesIO(b'{"status_code":"FINISHED"}')
            return io.BytesIO(b'{"id":"1234"}')

        with patch.dict(os.environ, {"IG_ACCESS_TOKEN": "mock-token", "IG_USER_ID": "42",
                                     "IG_GRAPH_VERSION": "v22.0"}), patch.object(ig_reels, "urlopen", reply):
            self.assertEqual(json.loads(self.invoke("create", "https://example.org/demo.mp4")[1]),
                             {"container_id": "1234"})
            self.assertEqual(json.loads(self.invoke("status", "1234")[1]), {"status_code": "FINISHED"})
            self.assertEqual(json.loads(self.invoke("publish", "1234")[1]), {"media_id": "1234"})
        self.assertEqual(calls, [
            ("POST", {"media_type": ["REELS"], "video_url": ["https://example.org/demo.mp4"]}),
            ("GET", {}),
            ("GET", {}),
            ("POST", {"creation_id": ["1234"]}),
        ])

    def test_unready_container_and_local_url_stop_before_post(self):
        for state in ("IN_PROGRESS", "PUBLISHED"):
            with self.subTest(state=state), patch.object(ig_reels, "graph", return_value={"status_code": state}) as graph:
                self.assertEqual(self.invoke("publish", "1234")[0], 1)
                self.assertEqual(self.invoke("create", "file:///tmp/demo.mp4")[0], 1)
                graph.assert_called_once_with("1234?fields=status_code")


if __name__ == "__main__":
    unittest.main()
