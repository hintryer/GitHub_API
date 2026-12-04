import json
import os
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = Path(__file__).resolve().parent
BUCKET = ROOT / "bucket"
TOKEN = os.getenv("GITHUB_TOKEN")
HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "IOSlist-Scoop-Bucket"}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"


def api(path: str):
    response = requests.get(f"https://api.github.com{path}", headers=HEADERS, timeout=30, verify=False)
    response.raise_for_status()
    return response.json()


def release(repo: str, tag: str | None = None):
    path = f"/repos/{repo}/releases/latest"
    if tag:
        path = f"/repos/{repo}/releases/tags/{tag}"
    return api(path)


def asset(rel: dict, name: str):
    for item in rel.get("assets", []):
        if item["name"] == name:
            digest = item.get("digest") or ""
            return item["browser_download_url"], digest.replace("sha256:", "")
    raise KeyError(f"Asset not found: {name}")


def repo_info(repo: str):
    data = api(f"/repos/{repo}")
    return {
        "homepage": data.get("homepage") or data["html_url"],
        "license": (data.get("license") or {}).get("spdx_id") or "Unknown",
        "description": data.get("description") or repo,
    }


def write(name: str, manifest: dict):
    path = BUCKET / f"{name}.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")


def ipa_manifest(repo: str, name: str, asset_name: str, tag: str | None = None):
    rel = release(repo, tag)
    url, sha = asset(rel, asset_name)
    info = repo_info(repo)
    version = rel["tag_name"].strip("v")
    manifest = {
        "version": version,
        "description": info["description"],
        "homepage": info["homepage"],
        "license": info["license"],
        "url": url,
        "hash": f"sha256:{sha}" if sha else "",
        "notes": [
            "This is an iOS/iPadOS IPA package. It cannot run on Windows; use SideStore, AltStore, or another iOS sideloading tool.",
        ],
    }
    if not manifest["hash"]:
        manifest.pop("hash")
    write(name, manifest)


BUCKET.mkdir(parents=True, exist_ok=True)

# Windows applications
repo = "nab138/iloader"
rel = release(repo)
url, sha = asset(rel, "iloader-windows-x64.exe")
info = repo_info(repo)
write("iloader", {
    "version": rel["tag_name"].strip("v"),
    "description": info["description"],
    "homepage": info["homepage"],
    "license": info["license"],
    "url": url,
    "hash": f"sha256:{sha}" if sha else "",
    "bin": [["iloader-windows-x64.exe", "iloader"]],
    "shortcuts": [["iloader-windows-x64.exe", "iloader"]],
    "checkver": {"github": f"https://github.com/{repo}", "regex": "tag/v([\\d.]+)"},
    "autoupdate": {"url": f"https://github.com/{repo}/releases/download/v$version/iloader-windows-x64.exe"},
})

repo = "bggRGjQaUbCoE/PiliPlus"
rel = release(repo)
asset_name = "PiliPlus_windows_2.2.1+5655_x64_portable.zip"
url, sha = asset(rel, asset_name)
info = repo_info(repo)
write("piliplus", {
    "version": rel["tag_name"] + "+5655",
    "description": info["description"],
    "homepage": info["homepage"],
    "license": info["license"],
    "url": url,
    "hash": f"sha256:{sha}" if sha else "",
    "extract_dir": "PiliPlus-Win",
    "bin": "piliplus.exe",
    "shortcuts": [["piliplus.exe", "PiliPlus"]],
})

repo = "huajideshutiao/legado"
rel = release(repo)
url, sha = asset(rel, "windows_x64_portable.zip")
info = repo_info(repo)
write("legado", {
    "version": rel["tag_name"],
    "description": info["description"],
    "homepage": info["homepage"],
    "license": info["license"],
    "url": url,
    "hash": f"sha256:{sha}" if sha else "",
    "extract_dir": "legado-portable-windows-x64",
    "bin": "legado.exe",
    "shortcuts": [["legado.exe", "Legado"]],
})

# iOS / iPadOS IPA packages
ipa_manifest("LiveContainer/LiveContainer", "livecontainer", "LiveContainer.ipa")
ipa_manifest("LinkPass888/AirBeep", "airbeep", "airbeep-v2.5.2-unsigned.ipa")
ipa_manifest("Lakr233/Asspp", "asspp", "Asspp.ipa")
ipa_manifest("mengangs/ipadn", "ipadn", "iPadn-2.3.5-lite-unsigned.ipa")
ipa_manifest("kolbicz/WQFiles", "wqfiles", "WQFiles.ipa")
ipa_manifest("infinityf4p/TiebaPure-iOS", "tieba-pure-ios", "TiebaPure-v1.4.15-unsigned.ipa")
ipa_manifest("huamurui/zhihu-minus-minus", "zhihu-minus-minus", "zhihu-minus-minus-v0.10.1-unsigned.ipa")
ipa_manifest("81199000/DouDuo", "douduo", "DouDuo-2.0.8-unsigned.ipa")
ipa_manifest("81199000/GuoDuo", "guoduo", "GuoDuo-1.1.6-unsigned.ipa")
ipa_manifest("huajideshutiao/legado", "legado-multiplatform-test", "legado-3.26.12030250-ios-unsigned.ipa", "multiplatform-test")

print(f"Generated {len(list(BUCKET.glob('*.json')))} manifests in {BUCKET}")
