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
            file_path=args.file,
            include_draft=args.draft,
            include_prerelease=args.prerelease,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f"读取失败：{exc}")
        return 1

    if latest:
        print(json.dumps(latest, indent=2, ensure_ascii=False))
    else:
        print("没有符合条件的 release")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
