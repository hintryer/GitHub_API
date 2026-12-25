from __future__ import annotations

import re
from typing import Optional
from urllib.parse import unquote, urlparse, urlunparse


def github_repository(manifest: dict) -> Optional[str]:
    """从 checkver.github、homepage 或 url 中识别 GitHub 仓库。"""
    checkver = manifest.get("checkver")
    if isinstance(checkver, dict):
        github = checkver.get("github")
        if isinstance(github, str) and github.strip():
            return github.strip().strip("/").removesuffix(".git")

    for value in (manifest.get("homepage"), manifest.get("url")):
        if not isinstance(value, str):
            continue
        match = re.search(r"github\.com/([^/]+)/([^/#?]+)", value, re.I)
        if match:
            return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    return None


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


def extract_filename_from_url(url: str) -> str:
    """提取并解码 URL 中的文件名。"""
    if not isinstance(url, str):
        return ""
    filename = unquote(urlparse(url.strip()).path.rsplit("/", 1)[-1])
    return filename.strip()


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


def normalize_version(tag_name: str) -> str:
    """移除 Release 标签常见的首个 v 前缀，得到 Scoop 版本号。"""
    version = tag_name.strip()
    version = re.sub(r"^[vV]", "", version)
    return version