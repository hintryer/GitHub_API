import unittest
from unittest.mock import MagicMock, patch

import GitHubAPI


class TestGitHubAPI(unittest.TestCase):
    def test_release_api_url(self):
        cases = {
            "LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
            "https://github.com/LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
            "https://api.github.com/repos/LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
            "https://api.github.com/repos/LiveContainer/LiveContainer/releases": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
        }
        for repo, expected in cases.items():
            self.assertEqual(GitHubAPI._release_api_url(repo), expected)

    @patch("GitHubAPI.requests.get")
    def test_get_releases(self, mock_get):
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = [{"tag_name": "v1.0"}]
        mock_get.return_value = response

        releases = GitHubAPI.get_releases("owner/repo")

        self.assertEqual(releases, [{"tag_name": "v1.0"}])

    @patch("GitHubAPI.get_releases")
    def test_get_latest_release_filters_prerelease(self, mock_get_releases):
        mock_get_releases.return_value = [
            {"tag_name": "v2.0", "prerelease": True, "published_at": "2026-01-02T00:00:00Z"},
            {"tag_name": "v1.9", "published_at": "2026-01-01T00:00:00Z"},
        ]

        latest = GitHubAPI.get_latest_release("owner/repo")

        self.assertEqual(latest["tag_name"], "v1.9")

    def test_extract_release_info(self):
        release = {
            "tag_name": "v1.0",
            "updated_at": "now",
            "body": "notes",
            "assets": [{
                "name": "demo.zip",
                "browser_download_url": "https://example.com/demo.zip",
                "size": 123,
                "updated_at": "now",
            }],
        }

        info = GitHubAPI.extract_release_info(release)

        self.assertEqual(info["tag_name"], "v1.0")
        self.assertEqual(info["assets"][0]["name"], "demo.zip")


if __name__ == "__main__":
    unittest.main()
