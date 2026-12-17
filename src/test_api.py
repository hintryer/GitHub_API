import tempfile
import unittest
from pathlib import Path

import API


class TestAPI(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "releases.json"
            data = [{"tag_name": "v1.0", "body": "中文"}]

            saved = API.save_json(data, path)

            self.assertEqual(saved, path.resolve())
            self.assertEqual(API.load_json(path), data)

    def test_load_accepts_object(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            API.save_json({"tag_name": "v1.0"}, path)
            self.assertEqual(API.load_json(path), {"tag_name": "v1.0"})

    def test_save_failure_is_wrapped(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            with self.assertRaises(API.ReleaseError):
                API.save_json({"value": object()}, path)

    def test_invalid_top_level_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("123", encoding="utf-8")
            with self.assertRaises(API.ReleaseError):
                API.load_json(path)


if __name__ == "__main__":
    unittest.main()
