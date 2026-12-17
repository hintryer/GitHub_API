from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


class ReleaseError(RuntimeError):
    """GitHub release 操作失败时抛出的业务异常。"""


def _resolve_path(file_path: str | Path) -> Path:
    """将路径转换为绝对路径；相对路径相对于当前工作目录解析。"""
    if not isinstance(file_path, (str, Path)):
        raise TypeError("file_path 必须是字符串或 Path")
    return Path(file_path).expanduser().resolve()


def save_json(data: list[dict] | dict, file_path: str | Path) -> Path:
    """将 JSON 数据原子写入磁盘，避免更新时留下损坏文件。"""
    path = _resolve_path(file_path)
    temporary_path: Path | None = None

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{path.name}.",
            suffix=".tmp",
            dir=path.parent,
            text=True,
        )
        temporary_path = Path(temporary_name)

        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)
            file.write("\n")
            file.flush()
            os.fsync(file.fileno())

        os.replace(temporary_path, path)
    except (OSError, TypeError, ValueError) as exc:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
        raise ReleaseError(f"无法保存 JSON 文件: {path}") from exc

    return path


def load_json(json_path: str | Path = "./releases.json") -> list[dict] | dict:
    """读取本地 JSON 文件，并校验顶层必须是数组或对象。"""
    path = _resolve_path(json_path)

    try:
        with path.open("r", encoding="utf-8") as file:
            data: Any = json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ReleaseError(f"无法读取 JSON 文件: {path}") from exc

    if not isinstance(data, (list, dict)):
        raise ReleaseError(f"{path} 顶层必须是 JSON 数组或对象")

    if isinstance(data, list) and not all(isinstance(item, dict) for item in data):
        raise ReleaseError(f"{path} 中的数组元素必须都是 JSON 对象")

    return data