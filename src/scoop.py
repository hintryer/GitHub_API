from __future__ import annotations
import time
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import unquote, urlparse, urlunparse
import copy

SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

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
    version = manifest.get("version")
    autoupdate = manifest.get("autoupdate")
    if not isinstance(autoupdate, dict) or not isinstance(version, str) or not version.strip():
        return copy.deepcopy(manifest)

    def replace_in_obj(obj: Any) -> Any:
        if isinstance(obj, str):
            return obj.replace("v$version", f"v{version}").replace("$version", version)
        if isinstance(obj, dict):
            return {key: replace_in_obj(value) for key, value in obj.items()}
        if isinstance(obj, list):
            return [replace_in_obj(value) for value in obj]
        return obj

    merged = copy.deepcopy(manifest)
    merged.update(replace_in_obj(autoupdate))
    return merged

def extract_filename_from_url(url: str) -> str:
    """提取并解码 URL 中的文件名。"""
    if not isinstance(url, str):
        return ""
    filename = unquote(urlparse(url.strip()).path.rsplit("/", 1)[-1])
    return filename.strip()


def extract_manifest_url(manifest: dict) -> str:
    """从 manifest 中提取下载 URL，优先使用 architecture.64bit.url。"""
    url = manifest.get("url")
    architecture = manifest.get("architecture")
    url_64 = None
    if isinstance(architecture, dict):
        arch_64 = architecture.get("64bit")
        if isinstance(arch_64, dict):
            url_64 = arch_64.get("url")

    selected_url = url_64 if isinstance(url_64, str) and url_64.strip() else url
    if not isinstance(selected_url, str) or not selected_url.strip():
        raise ValueError("manifest 缺少 url 字段或 architecture.64bit.url 字段")

    parsed = urlparse(selected_url)
    clean_url = urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, parsed.query, ""))
    if not clean_url:
        raise ValueError(f"无法从 url 中提取文件名: {selected_url}")
    return clean_url


def asset_regex(manifest: dict) -> Optional[re.Pattern[str]]:
    """读取 checkver.regex 并编译为忽略大小写的正则。"""
    checkver = manifest.get("checkver")
    regex_str = checkver.get("regex") if isinstance(checkver, dict) else None
    if not isinstance(regex_str, str) or not regex_str.strip():
        return None
    regex_str = regex_str.replace("\\\\.", "\\.").replace("\\\\/", "\\/")
    try:
        return re.compile(regex_str, re.IGNORECASE)
    except re.error as exc:
        raise ValueError(f"checkver.regex 无效: {regex_str}") from exc


def name_matches_asset(asset: dict, pattern: Optional[re.Pattern[str]]) -> bool:
    """按正则匹配 asset 名称或下载 URL 文件名；无正则时匹配任意 asset。"""
    if pattern is None:
        return True
    name = asset.get("name")
    if isinstance(name, str) and pattern.search(name):
        return True
    for key in ("url", "browser_download_url"):
        url = asset.get(key)
        if isinstance(url, str) and pattern.search(extract_filename_from_url(url)):
            return True
    return False


def download_sha256(url: str) -> str:
    """流式下载文件并计算 SHA-256，避免将整个文件载入内存。"""
    digest = hashlib.sha256()
    response = requests.get(url, stream=True, timeout=60)
    response.raise_for_status()
    for chunk in response.iter_content(chunk_size=1024 * 1024):
        if chunk:
            digest.update(chunk)
    return digest.hexdigest()


def select_asset(release: dict, manifest: dict) -> dict:
    """兼容旧函数名的 asset 选择入口。"""
    return select_asset_by_rule(release, manifest)


def select_asset_by_rule(release: dict, manifest: dict) -> dict:
    """根据 manifest 的 checkver.regex 或当前 URL 文件名选择 release asset。"""
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("release 中没有 assets")

    valid_assets = [asset for asset in assets if isinstance(asset, dict)]
    if not valid_assets:
        raise ValueError("release 中没有可用 assets")

    pattern = asset_regex(manifest)
    if pattern is not None:
        for asset in valid_assets:
            if name_matches_asset(asset, pattern):
                return asset
        raise ValueError(f"没有 asset 的 name 匹配 checkver.regex: {pattern.pattern}")

    manifest_url = extract_manifest_url(manifest)
    target_filename = extract_filename_from_url(manifest_url).casefold()
    if not target_filename:
        raise ValueError(f"无法从 manifest url 提取文件名: {manifest_url}")

    for asset in valid_assets:
        for key in ("url", "browser_download_url"):
            asset_url = asset.get(key)
            if isinstance(asset_url, str):
                asset_filename = extract_filename_from_url(asset_url).casefold()
                if asset_filename == target_filename:
                    return asset

    raise ValueError(f"没有 asset 的文件名匹配：{target_filename}")

def normalize_version(tag_name: str) -> str:
    """移除 Release 标签常见的首个 v 前缀，得到 Scoop 版本号。"""
    version = tag_name.strip()
    version = re.sub(r"^[vV]", "", version)
    return version

def update_manifest(manifest: dict, release: dict, manifest_path: Path, verify: bool = True) -> bool:
    """使用最新 Release 更新 Scoop 清单，并只在内容变化时写入一次。"""
    tag_name = release.get("tag_name")
    if not isinstance(tag_name, str) or not tag_name.strip():
        raise ValueError("最新 release 缺少 tag_name")

    updated = copy.deepcopy(manifest)
    updated["version"] = normalize_version(tag_name)
    updated = generate_autoupdate(updated)
    asset = select_asset_by_rule(release, updated)

    before = json.dumps(updated, ensure_ascii=False, sort_keys=True)
    asset_url = asset.get("browser_download_url") or asset.get("url")
    digest = asset.get("digest")
    if not isinstance(digest, str) or not digest:
        downloaded = download_sha256(asset_url) if verify and isinstance(asset_url, str) else None
        digest = f"sha256:{downloaded}" if downloaded else asset.get("hash")

    updated["body"] = release.get("body")
    updated["updated_at"] = release.get("updated_at")
    updated["size"] = asset.get("size")
    updated["name"] = asset.get("name")
    updated["url"] = asset_url
    updated["asset_updated_at"] = asset.get("updated_at")
    if digest:
        updated["hash"] = digest

    after = json.dumps(updated, ensure_ascii=False, sort_keys=True)
    if before != after:
        save_manifest(manifest_path, updated)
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
