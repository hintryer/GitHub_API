import json
import os
import re
from pathlib import Path
from typing import  Optional, Union
from datetime import datetime, timezone
import requests
import jsonpath


GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "hintryer/IOSlist")

class ReleaseError(RuntimeError):
    """GitHub release 操作失败时抛出的业务异常。"""


def _release_api_url(repo: Optional[str] = None) -> str:
    base = (repo or GITHUB_REPOSITORY).strip().rstrip("/")
    if "/releases" in base:
        return base
    if "api.github.com/repos/" in base:
        return f"{base}/releases"
    if base.startswith("http"):
        match = re.search(r"github\.com/([^/]+/[^/]+)", base)
        if match:
            return f"https://api.github.com/repos/{match.group(1)}/releases"
    return f"https://api.github.com/repos/{base}/releases"


def get_releases(repo: Optional[str] = None) -> list[dict]:
    """获取仓库的全部 GitHub releases。"""
    headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    print(f"Fetching releases from: {_release_api_url(repo)}")
    try:
        response = requests.get(
            _release_api_url(repo),
            headers=headers,
            timeout=15,
            verify=_requests_verify(),
        )
        if hasattr(response, "raise_for_status"):
            response.raise_for_status()
        elif getattr(response, "status_code", 200) != 200:
            raise requests.HTTPError(
                f"HTTP {getattr(response, 'status_code', 'unknown')}"
            )
        payload = response.json()
    except requests.RequestException as exc:
        print(f"Error fetching releases from {_release_api_url(repo)}: {exc}")
        raise ReleaseError("无法获取 GitHub 版本信息") from exc

    if not isinstance(payload, list):
        raise ReleaseError("GitHub 返回了无效的版本数据")
    return payload


def save_releases_json(
    releases_data: list[dict],
    destination_path: Union[str, Path] = "./releases.json",
) -> Path:
    """将 releases 保存为本地 JSON 文件。"""
    path = Path(destination_path)

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(releases_data, ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )
    except (OSError, TypeError, ValueError) as exc:
        raise ReleaseError(f"无法保存 JSON 文件: {path}") from exc

    return path


def load_releases_json(json_path: str | Path = "./releases.json") -> list[dict]:
    """读取本地 releases JSON 文件，并验证顶层类型。"""
    path = Path(json_path)
    if not path.is_absolute():
        project_root = Path(__file__).resolve().parent.parent
        path = project_root / path

    try:
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} 不是有效的 JSON 文件") from exc

    if not isinstance(data, list):
        raise ValueError("releases.json 顶层必须是 JSON 数组")

    return data


def getReleases(repo: Optional[str] = None) -> list[dict]:
    """兼容旧版本的驼峰式函数名."""
    return get_releases(repo=repo)

def _published_time(release: dict) -> float:
    """获取发布时间时间戳；缺少发布时间时回退到创建时间。"""
    value = release.get("published_at") or release.get("created_at")
    if not value:
        return 0.0

    try:
        published = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if published.tzinfo is None:
            published = published.replace(tzinfo=timezone.utc)
        return published.timestamp()
    except (AttributeError, TypeError, ValueError):
        return 0.0



def get_latest_release(
    repo: Optional[str] = None,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> Optional[dict]:
    """使用 python-jsonpath 读取本地 releases JSON，并获取最新符合条件的 release。"""
    data = get_releases(repo=repo)
    # data = load_releases_json(file_path)
    releases = jsonpath.findall("$[*]", data)
    filtered = []
    for release in releases:
        if not isinstance(release, dict):
            continue
        if release.get("draft", False) and not include_draft:
            continue
        if release.get("prerelease", False) and not include_prerelease:
            continue
        filtered.append(release)

    if not filtered:
        return None

    return max(filtered, key=_published_time)


def extract_release_info(release: dict) -> dict:
    """使用 python-jsonpath 从 latest release 中提取指定字段。"""
    tag_names = jsonpath.findall("$.tag_name", release)
    updated_times = jsonpath.findall("$.updated_at", release)
    bodies = jsonpath.findall("$.body", release)

    assets = []
    for asset in jsonpath.findall("$.assets[*]", release):
        if not isinstance(asset, dict):
            continue
        asset_names = jsonpath.findall("$.name", asset)
        download_urls = jsonpath.findall("$.browser_download_url", asset)
        api_urls = jsonpath.findall("$.url", asset)
        sizes = jsonpath.findall("$.size", asset)
        updated_at = jsonpath.findall("$.updated_at", asset)
        assets.append({
            "name": asset_names[0] if asset_names else None,
            "url": download_urls[0] if download_urls else (api_urls[0] if api_urls else None),
            "size": sizes[0] if sizes else asset.get("size"),
            "updated_at": updated_at[0] if updated_at else asset.get("updated_at"),
        })

    return {
        "tag_name": tag_names[0] if tag_names else release.get("tag_name"),
        "updated_at": updated_times[0] if updated_times else release.get("updated_at"),
        "assets": assets,
        "body": bodies[0] if bodies else release.get("body"),
    }


def get_latest_release_info(
    repo: Optional[str] = None,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> Optional[dict]:
    """获取最新 release，并提取所需字段摘要。"""
    latest = get_latest_release(
        repo=repo,
        include_draft=include_draft,
        include_prerelease=include_prerelease,
    )
    return extract_release_info(latest) if latest is not None else None


def _requests_verify() -> bool:
    value = os.getenv("GITHUB_VERIFY", "true").strip().lower()
    return value not in {"0", "false", "no", "off"}


if __name__ == "__main__":
    repo="https://github.com/LiveContainer/LiveContainer"
    print(json.dumps(get_latest_release_info(repo,False,True), ensure_ascii=False, indent=2))