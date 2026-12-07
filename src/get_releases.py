import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Optional, Union

import requests

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "hintryer/IOSlist")

REQUEST_TIMEOUT = 15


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
    "User‑Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"
    print(f"Fetching releases from: {_release_api_url(repo)}")
    try:
        response = requests.get(
            _release_api_url(repo),
            headers=headers,
            timeout=REQUEST_TIMEOUT,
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


def save_releases_to_json(
    destination: Union[str, Path] = "releases.json",
    repo: Optional[str] = None,
) -> Path:
    """获取 releases 并将其保存为本地 JSON 文件。"""
    path = Path(destination)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(get_releases(repo=repo), ensure_ascii=False, indent=4) + "\n",
            encoding="utf-8",
        )
    except OSError as exc:
        raise ReleaseError(f"无法写入文件: {path}") from exc
    return path


def getReleases(repo: Optional[str] = None) -> list[dict]:
    """兼容旧版本的驼峰式函数名."""
    return get_releases(repo=repo)




def get_last_release(draft: bool = False, prerelease: bool = False,
                     repo: Optional[str] = None) -> Optional[dict]:
    """按语义版本号获取最新 release."""
    candidates = []
    for release in get_releases(repo=repo):
        if release.get("draft") and not draft:
            continue
        if release.get("prerelease") and not prerelease:
            continue

        tag = release.get("tag_name")

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def getLastRelease(draft: bool = False, prerelease: bool = False,
                   repo: Optional[str] = None) -> Optional[dict]:
    """兼容旧版本的驼峰式函数名."""
    return get_last_release(draft=draft, prerelease=prerelease, repo=repo)


def get_current_version() -> str:
    """从构建环境读取当前版本；未配置时返回空版本字符串."""
    for name in ("IOSLIST_VERSION", "APP_VERSION", "CURRENT_VERSION"):
        value = os.getenv(name)
        if value:
            return value
    return "0.0.0"


def getCurrentVersion() -> str:
    """兼容旧版本的驼峰式函数名."""
    return get_current_version()

def download_file(url: str, destination: Optional[Union[str, Path]] = None) -> Path:
    """流式下载文件，并返回保存后的本地路径."""
    if destination is None:
        destination = Path(url.rsplit("/", 1)[-1].split("?", 1)[0])
    destination = Path(destination)

    headers = {"Accept": "application/octet-stream"}
    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    try:
        response = requests.get(
            url,
            headers=headers,
            stream=True,
            timeout=REQUEST_TIMEOUT,
        )
        if hasattr(response, "raise_for_status"):
            response.raise_for_status()
        elif getattr(response, "status_code", 200) != 200:
            raise requests.HTTPError(
                f"HTTP {getattr(response, 'status_code', 'unknown')}"
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as output:
            chunks = getattr(response, "iter_content", None)
            if callable(chunks):
                for chunk in chunks(chunk_size=1024 * 1024):
                    if chunk:
                        output.write(chunk)
            else:
                output.write(getattr(response, "content", b""))
    except requests.RequestException as exc:
        raise ReleaseError(f"无法下载文件: {url}") from exc
    except OSError as exc:
        raise ReleaseError(f"无法写入文件: {destination}") from exc

    return destination


def downloadFile(url: str, destination: Optional[Union[str, Path]] = None) -> Path:
    """兼容旧版本的驼峰式函数名."""
    return download_file(url, destination)


def download_last_release_file(file_name: str, prerelease: bool = False,
                              destination: Optional[Union[str, Path]] = None,
                              repo: Optional[str] = None) -> Path:
    """下载最新 release 中指定名称的资源."""
    release_info = get_last_release(prerelease=prerelease, repo=repo)
    if release_info is None:
        raise ReleaseError("没有可用的发布版本")

    for asset in release_info.get("assets", []):
        if asset.get("name") == file_name:
            return download_file(asset["browser_download_url"], destination)

    raise ReleaseError(f"在最新发布中找不到资源: {file_name}")


def downloadLastReleaseFile(fileName: str, prerelease: bool = False,
                           repo: Optional[str] = None) -> Path:
    """兼容旧版本的驼峰式函数名."""
    return download_last_release_file(fileName, prerelease=prerelease, repo=repo)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="查询或下载 GitHub 发布资源")
    parser.add_argument("--repo", help="仓库地址或 GitHub API 地址")
    parser.add_argument("--draft", action="store_true", help="允许包含草稿")
    parser.add_argument("--prerelease", action="store_true", help="允许包含预发布")
    parser.add_argument("--asset", help="要下载的资源文件名")
    parser.add_argument("--output", help="下载后的保存路径")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出版本信息")
    return parser


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)

    repo = args.repo or GITHUB_REPOSITORY

    try:
        release = get_last_release(
            draft=args.draft,
            prerelease=args.prerelease,
            repo=repo,
        )
        if release is None:
            raise ReleaseError("没有可用的发布版本")

        if args.asset:
            path = download_last_release_file(
                args.asset,
                prerelease=args.prerelease,
                destination=args.output,
                repo=repo,
            )
            print(path)
        elif args.json:
            print(json.dumps(release, ensure_ascii=False))
        else:
            print(release["tag_name"])
        return 0
    except (ReleaseError, KeyError) as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    ro="https://github.com/LiveContainer/LiveContainer"
    save_releases_to_json(destination="releases.json", repo=ro)
