from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

try:
    from .API import load_json, save_json
except ImportError:
    from API import load_json, save_json

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")


class ReleaseError(RuntimeError):
    """GitHub release 操作失败时抛出的业务异常。"""


def _release_api_url(repo: str | None = None) -> str:
    base = (repo or "").strip().rstrip("/")
    if not base:
        raise ValueError("仓库地址不能为空")
    if "/releases" in base:
        return base
    if "api.github.com/repos/" in base:
        return f"{base}/releases" if not base.endswith("/releases") else base
    if base.startswith("http"):
        match = re.search(r"github\.com/([^/]+/[^/]+)", base)
        if match:
            return f"https://api.github.com/repos/{match.group(1)}/releases"
    return f"https://api.github.com/repos/{base}/releases"


def _headers() -> dict[str, str]:
    headers = {
        "User-Agent": "Scoop-Manifest-AutoUpdater/1.0",
        "Accept": "application/vnd.github+json",
    }
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    return headers


def get_releases(repo: str | None = None) -> list[dict[str, Any]]:
    """获取仓库的全部 GitHub releases。"""
    url = _release_api_url(repo)
    try:
        response = requests.get(url, headers=_headers(), timeout=15)
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise ReleaseError(f"无法获取 GitHub 版本信息: {url}") from exc

    if not isinstance(payload, list):
        raise ReleaseError("GitHub 返回了无效的版本数据")
    if not all(isinstance(release, dict) for release in payload):
        raise ReleaseError("GitHub 返回的 release 列表包含无效元素")
    return payload


def getReleases(repo: str | None = None) -> list[dict[str, Any]]:
    """兼容旧版本的驼峰式函数名。"""
    return get_releases(repo=repo)


def _published_time(release: dict[str, Any]) -> float:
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
    repo: str | None = None,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> dict[str, Any] | None:
    """获取最新符合条件的 release。"""
    releases = get_releases(repo=repo)
    filtered = [
        release
        for release in releases
        if isinstance(release, dict)
        and (include_draft or not release.get("draft", False))
        and (include_prerelease or not release.get("prerelease", False))
    ]
    return max(filtered, key=_published_time) if filtered else None


def extract_release_info(release: dict[str, Any]) -> dict[str, Any]:
    """提取 release 中用于更新 Scoop 清单的字段。"""
    assets: list[dict[str, Any]] = []
    for asset in release.get("assets", []):
        if not isinstance(asset, dict):
            continue
        assets.append({
            "name": asset.get("name"),
            "url": asset.get("browser_download_url") or asset.get("url"),
            "size": asset.get("size"),
            "updated_at": asset.get("updated_at"),
            "digest": asset.get("digest"),
            "hash": asset.get("hash"),
        })

    return {
        "tag_name": release.get("tag_name"),
        "updated_at": release.get("updated_at"),
        "assets": assets,
        "body": release.get("body"),
    }


def get_latest_release_info(
    repo: str | None = None,
    include_draft: bool = False,
    include_prerelease: bool = False,
) -> dict[str, Any] | None:
    """获取最新 release，并提取所需字段摘要。"""
    latest = get_latest_release(
        repo=repo,
        include_draft=include_draft,
        include_prerelease=include_prerelease,
    )
    return extract_release_info(latest) if latest is not None else None


def save_releases_json(data: list[dict[str, Any]] | dict[str, Any], file_path: str | Path) -> Path:
    """兼容旧接口：保存 releases JSON。"""
    return save_json(data, file_path)


def load_releases_json(file_path: str | Path = "./releases.json") -> list[dict[str, Any]] | dict[str, Any]:
    """兼容旧接口：读取 releases JSON。"""
    return load_json(file_path)
