import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import jsonpath


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_RELEASES_FILE = PROJECT_ROOT / "releases.json"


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
    file_path: str | Path = DEFAULT_RELEASES_FILE,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> Optional[dict]:
    """使用 python-jsonpath 读取本地 releases JSON，并获取最新符合条件的 release。"""
    path = Path(file_path)
    if not path.is_absolute():
        path = PROJECT_ROOT / path

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("releases.json 顶层必须是 JSON 数组")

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
        assets.append({
            "name": asset_names[0] if asset_names else None,
            "url": download_urls[0] if download_urls else (api_urls[0] if api_urls else None),
        })

    return {
        "tag_name": tag_names[0] if tag_names else release.get("tag_name"),
        "updated_at": updated_times[0] if updated_times else release.get("updated_at"),
        "assets": assets,
        "body": bodies[0] if bodies else release.get("body"),
    }


def get_latest_release_info(
    file_path: str | Path = DEFAULT_RELEASES_FILE,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> Optional[dict]:
    """获取 latest release 后提取字段摘要。"""
    latest = get_latest_release(file_path, include_draft, include_prerelease)
    return extract_release_info(latest) if latest else None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="读取本地 releases.json 获取最新 release")
    parser.add_argument("-f", "--file", default=str(DEFAULT_RELEASES_FILE), help="本地 releases JSON 路径")
    parser.add_argument("--draft", action="store_true", help="包含 draft")
    parser.add_argument("--prerelease", action="store_true", help="包含 prerelease")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        latest = get_latest_release(
            DEFAULT_RELEASES_FILE,
            False,
            True,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"读取失败：{exc}")
        return 1

    if latest:
        print(json.dumps(extract_release_info(latest), indent=2, ensure_ascii=False))
    else:
        print("没有符合条件的 release")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
