import githubapi

# 测试获取 releases
repo="LiveContainer/LiveContainer"  # 替换为你想测试的 GitHub 仓库
releases = githubapi.get_releases(repo=repo)
print(f"get_releases: {type(releases)}, count: {len(releases)}")

# 测试保存 releases
save_path = githubapi.save_releases_json(releases, "./test/test_releases.json")
print(f"save_releases_json: {save_path}")

# 测试读取 releases
loaded = githubapi.load_releases_json("./test/test_releases.json")
print(f"load_releases_json: {type(loaded)}, count: {len(loaded)}")

# 测试保存 get_latest_release
latest = githubapi.get_latest_release(repo=repo)
save_path = githubapi.save_releases_json(latest, "./test/test_latest_releases.json")
print(f"get_latest_release: {latest['tag_name'] if latest else None}")

# 测试保存 extract_release_info
if latest:
    info = githubapi.extract_release_info(latest)
    save_path = githubapi.save_releases_json([info], "./test/test_extracted_info.json")

# 测试保存 get_latest_release_info
latest_info = githubapi.get_latest_release_info(repo=repo)
save_path = githubapi.save_releases_json([latest_info], "./test/test_latest_release_info.json")
print(f"get_latest_release_info: {latest_info['tag_name'] if latest_info else None}")

# 测试兼容旧函数名
gh_releases = githubapi.getReleases(repo=repo)
print(f"getReleases: {type(gh_releases)}, count: {len(gh_releases)}")

def test_release_api_url():
    """验证仓库名、GitHub URL、API URL 和已有 releases URL 的归一化."""
    cases = {
        "LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
        "https://github.com/LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
        "https://api.github.com/repos/LiveContainer/LiveContainer": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
        "https://api.github.com/repos/LiveContainer/LiveContainer/releases": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
        "  LiveContainer/LiveContainer/  ": "https://api.github.com/repos/LiveContainer/LiveContainer/releases",
    }

    for repo, expected in cases.items():
        actual = githubapi._release_api_url(repo)
        assert actual == expected, f"{repo}: expected {expected}, got {actual}"

    print("test_release_api_url: passed")


test_release_api_url()
