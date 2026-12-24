import unittest
from unittest.mock import patch

import GitAPI


class TestGitAPI(unittest.TestCase):
    @patch("GitAPI.run_git", return_value="")
    def test_git_add_defaults_to_dot(self, run_git):
        GitAPI.git_add()
        run_git.assert_called_once_with(["add", "--", "."], cwd=None)

    @patch("GitAPI.run_git", return_value="")
    def test_git_add_accepts_single_path(self, run_git):
        GitAPI.git_add("bucket/demo.json")
        run_git.assert_called_once_with(["add", "--", "bucket/demo.json"], cwd=None)

    @patch("GitAPI.run_git", side_effect=["", "", ""])
    def test_commit_message_skips_empty_commit(self, run_git):
        with patch("GitAPI.git_add", return_value=""):
            with patch("builtins.print"):
                committed = GitAPI.commit_message("test", cwd=".")
        self.assertFalse(committed)

    def test_git_push_rejects_empty_remote(self):
        with self.assertRaises(ValueError):
            GitAPI.git_push(" ")


if __name__ == "__main__":
    unittest.main()
