import unittest
from unittest.mock import patch, mock_open, MagicMock
from pathlib import Path
import json
import re
import sys
sys.path.insert(0, str(Path(__file__).parent))
import scoop as scoop
import GitHubAPI as GitHubAPI

class TestScoop(unittest.TestCase):
    def test_load_and_save_manifest(self):
        manifest = {"name": "demo"}
        m = mock_open(read_data=json.dumps(manifest))
        with patch.object(Path, "open", m):
            result = scoop.load_manifest(Path("fake.json"))
            self.assertEqual(result, manifest)
        # save_manifest should write and replace
        with patch.object(Path, "write_text") as wt, patch.object(Path, "replace") as rp:
            scoop.save_manifest(Path("fake.json"), manifest)
            wt.assert_called()
            rp.assert_called()

    def test_github_repository(self):
        m = {"checkver": {"github": "owner/repo"}}
        self.assertEqual(scoop.github_repository(m), "owner/repo")
        m = {"homepage": "https://github.com/a/b"}
        self.assertEqual(scoop.github_repository(m), "a/b")
        m = {"url": "https://github.com/x/y/releases"}
        self.assertEqual(scoop.github_repository(m), "x/y")
        self.assertIsNone(scoop.github_repository({}))

    def test_asset_regex(self):
        m = {"checkver": {"regex": r"foo\\.zip"}}
        pat = scoop.asset_regex(m)
        self.assertIsInstance(pat, re.Pattern)
        self.assertTrue(pat.search("foo.zip"))
        self.assertIsNone(scoop.asset_regex({}))
        m = {"checkver": {"regex": "["}}  # invalid
        with self.assertRaises(ValueError):
            scoop.asset_regex(m)

    def test_name_matches_asset(self):
        pat = re.compile(r"foo")
        asset = {"name": "foo.zip", "url": "http://x/y/foo.zip"}
        self.assertTrue(scoop.name_matches_asset(asset, pat))
        self.assertTrue(scoop.name_matches_asset({"name": "bar", "url": "http://x/y/foo.zip"}, pat))
        self.assertFalse(scoop.name_matches_asset({"name": "bar", "url": "http://x/y/bar.zip"}, pat))
        self.assertTrue(scoop.name_matches_asset({"name": "bar"}, None))

    def test_select_asset(self):
        manifest = {"checkver": {"regex": r"foo\\.zip"}}
        release = {"assets": [{"name": "foo.zip", "url": "http://x/y/foo.zip"}]}
        asset = scoop.select_asset(release, manifest)
        self.assertEqual(asset["name"], "foo.zip")
        # no match
        manifest2 = {"checkver": {"regex": r"bar\\.zip"}}
        with self.assertRaises(ValueError):
            scoop.select_asset(release, manifest2)
        # no assets
        with self.assertRaises(ValueError):
            scoop.select_asset({}, manifest)

    def test_normalize_version(self):
        self.assertEqual(scoop.normalize_version("v1.2.3"), "1.2.3")
        self.assertEqual(scoop.normalize_version("V2.0"), "2.0")
        self.assertEqual(scoop.normalize_version("1.0"), "1.0")

    @patch("scoop.requests.get")
    def test_download_sha256(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.iter_content.return_value = [b"abc", b"def"]
        mock_resp.raise_for_status.return_value = None
        mock_get.return_value = mock_resp
        result = scoop.download_sha256("http://fake")
        import hashlib
        expected = hashlib.sha256(b"abcdef").hexdigest()
        self.assertEqual(result, expected)

    @patch("scoop.download_sha256", return_value="deadbeef")
    @patch("scoop.save_manifest")
    def test_update_manifest(self, mock_save, mock_sha):
        manifest = {"checkver": {"regex": r"foo\\.zip"}}
        release = {"assets": [{"name": "foo.zip", "url": "http://x/y/foo.zip", "size": 123, "updated_at": "now", "name": "foo.zip"}], "tag_name": "v1.0", "body": "desc", "updated_at": "now"}
        path = Path("fake.json")
        changed = scoop.update_manifest(manifest.copy(), release, path)
        self.assertTrue(changed)
        # no change
        m2 = {"checkver": {"regex": r"foo\\.zip"}, "version": "1.0", "url": "http://x/y/foo.zip", "hash": "sha256:deadbeef", "body": "desc", "updated_at": "now", "size": 123, "asset_updated_at": "now", "name": "foo.zip"}
        changed = scoop.update_manifest(m2.copy(), release, path)
        self.assertFalse(changed)

    def test_iter_manifest_paths(self):
        with patch.object(Path, "glob", return_value=[Path("a.json"), Path("b.json")]):
            result = scoop.iter_manifest_paths(Path("bucket"))
            self.assertEqual(result, [Path("a.json"), Path("b.json")])
def test_generate_autoupdate():
    manifestpath = Path("./bucket/airbeep.json")
    resultpath = Path("./test/test_autoupdate.json")
    manifest = scoop.load_manifest(manifestpath)
    result = scoop.generate_autoupdate(manifest)
    scoop.save_manifest(resultpath, result)
    print(json.dumps(result, indent=2, ensure_ascii=False))
def test_extract_manifest_url():
    manifestpath = Path("./test/test_manifest.json")
    manifest = scoop.load_manifest(manifestpath)
    url = scoop.extract_manifest_url(manifest)
    print(f"Extracted URL: {url}")

if __name__ == "__main__":
    test_generate_autoupdate()
    # test_extract_manifest_url()
