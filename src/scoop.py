from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import requests
import jsonpath
from GitHubAPI import ReleaseError, get_latest_release_info


PROJECT_ROOT = Path(__file__).resolve().parent.parent
BUCKET_DIR = PROJECT_ROOT / "bucket"

def load_manifest(path: Path) -> dict:
    """读取并校验一个 Scoop JSON 清单。"""
    with path.open("r", encoding="utf-8") as file:
        manifest = json.load(file)
    if not isinstance(manifest, dict):
        raise ValueError("Scoop 清单顶层必须是 JSON 对象")
    return manifest


def save_manifest(path: Path, manifest: dict) -> None:
    """将清单原子写入磁盘，避免更新时留下损坏文件。"""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=4) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def github_repository(manifest: dict) -> Optional[str]:
    """从 checkver.github、homepage 或 url 中识别 GitHub 仓库。"""
    checkver = manifest.get("checkver")
    if isinstance(checkver, dict):
        github = checkver.get("github")
        if isinstance(github, str) and github.strip():
            return github.strip().strip("/")

    for value in (manifest.get("homepage"), manifest.get("url")):
        if not isinstance(value, str):
            continue
        match = re.search(r"github\.com/([^/]+)/([^/]+)", value, re.I)
        if match:
            return f"{match.group(1)}/{match.group(2)}"
    return None

def generate_autoupdate(manifest: dict) -> dict:
    """用 version 替换 autoupdate 字段中的 $version 占位符，返回新 manifest。"""
    autoupdate = manifest.get("autoupdate")
    version = manifest.get("version")
    if not isinstance(autoupdate, dict) or not isinstance(version, str) or not version.strip():
        return manifest.copy()

    def replace_in_obj(obj):
        if isinstance(obj, str):
            return obj.replace("v$version", f"v{version}").replace("$version", version)
        elif isinstance(obj, dict):
            return {k: replace_in_obj(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [replace_in_obj(i) for i in obj]
        return obj

    merged = manifest.copy()
    merged.update(replace_in_obj(autoupdate))
    return merged

def asset_regex(manifest: dict) -> Optional[re.Pattern[str]]:
    """读取并编译 Scoop 清单中的 checkver.regex。"""
    checkver = manifest.get("checkver")
    releases = jsonpath.findall("$[*]", data)
    if isinstance(checkver, dict):
        pattern = checkver.get("regex")
        if isinstance(pattern, str):
            try:
                return re.compile(pattern, re.I)
            except re.error as exc:
                raise ValueError(f"无效的 checkver 正则表达式: {exc}") from exc
    return None

def name_matches_asset(asset: dict, pattern: Optional[re.Pattern[str]]) -> bool:
    """判断 Release 资源名称或 URL 文件名是否符合清单规则。"""
    name = asset.get("name")
    url = asset.get("url")
    candidates = [name if isinstance(name, str) else ""]
    if isinstance(url, str):
        candidates.append(unquote(urlparse(url).path.rsplit("/", 1)[-1]))

    if pattern is not None:
        return any(pattern.search(candidate) for candidate in candidates)
    return bool(candidates[0])



def select_asset(release: dict, manifest: dict) -> dict:
    """根据清单的资源正则从最新 Release 中选择唯一下载资源。"""
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("最新 release 没有 assets 列表")

    pattern = asset_regex(manifest)
    matches = [
        asset
        for asset in assets
        if isinstance(asset, dict) and name_matches_asset(asset, pattern)
    ]

    if not matches:
        if pattern is None:
            raise ValueError("最新 release 没有可用资源")
        raise ValueError(f"没有资源名称匹配正则表达式: {pattern.pattern}")

    downloadable = [asset for asset in matches if isinstance(asset.get("url"), str)]
    if not downloadable:
        raise ValueError("匹配的资源没有下载 URL")
    return downloadable[0]


def update_manifest(manifest: dict, release: dict, manifest_path: Path, verify: bool = True) -> bool:
    """使用最新 Release 更新 Scoop 清单，并在内容变化时保存。"""
    asset = select_asset(release, manifest)

    tag_name = release.get("tag_name")
    if not isinstance(tag_name, str) or not tag_name.strip():
        raise ValueError("最新 release 缺少 tag_name")

    before = json.dumps(manifest, ensure_ascii=False, sort_keys=True)
    manifest["version"] = tag_name
    manifest["body"] = release.get("body")

    manifest["updated_at"] = release.get("updated_at")
    manifest["size"] = asset.get("size")
    manifest["name"] = asset.get("name")
    manifest["url"]  = asset.get("url")
    manifest["asset_updated_at"] = asset.get("updated_at")
    manifest["hash"] = asset.get("digest")

    after = json.dumps(manifest, ensure_ascii=False, sort_keys=True)
    if before != after:
        save_manifest(manifest_path, manifest)
    return before != after

def iter_manifest_paths(bucket_dir: Path) -> list[Path]:
    """枚举 bucket 文件夹中的全部 JSON 清单。"""
    return sorted(bucket_dir.glob("*.json"))


def main() -> int:
    """执行 Scoop bucket 清单批量更新入口."""
    bucket_dir = BUCKET_DIR.resolve()
    if not bucket_dir.is_dir():
        print(f"bucket 文件夹不存在: {bucket_dir}", file=sys.stderr)
        return 1

    failures = 0
    for manifest_path in iter_manifest_paths(bucket_dir):
        if not manifest_path.is_file():
            print(f"跳过不存在的清单: {manifest_path}", file=sys.stderr)
            failures += 1
            continue

        try:
            print(f"开始处理: {manifest_path.name}", file=sys.stderr)
            manifest = load_manifest(manifest_path)
            repository = github_repository(manifest)
            if not repository:
                raise ValueError("无法从 checkver.github 或 homepage 识别 GitHub 仓库")

            include_draft = manifest.get("draft") is True
            include_prerelease = manifest.get("prerelease") is True

            release = get_latest_release_info(
                repo=repository,
                include_draft=include_draft,
                include_prerelease=include_prerelease,
            )
            if release is None:
                raise ValueError("未获取到符合条件的 release")

            changed = update_manifest(manifest, release, manifest_path)
            state = "已更新" if changed else "无需更新"
            print(f"{manifest_path.name}: {state} -> {release['tag_name']}")
        except (OSError, ValueError, json.JSONDecodeError, requests.RequestException, ReleaseError, KeyError, TypeError) as exc:
            print(f"{manifest_path.name}: 更新失败: {exc}", file=sys.stderr)
            failures += 1

    if failures:
        print(f"共 {failures} 个清单更新失败，其余清单已继续处理", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
