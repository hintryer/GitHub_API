from __future__ import annotations

import argparse
import subprocess
from datetime import datetime
from os import PathLike
from typing import Iterable, Optional, Sequence, Union

PathValue = Union[str, PathLike[str]]


def run_git(args: Sequence[str], cwd: Optional[PathValue] = None, timeout: Optional[float] = None) -> str:
    """在指定目录执行 Git 命令，并返回去除首尾空白后的标准输出。"""
    if not args:
        raise ValueError("Git 参数不能为空")

    command = ["git", *(str(arg) for arg in args)]
    try:
        result = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"无法执行 Git 命令：{exc}") from exc

    if result.returncode != 0:
        command_text = " ".join(command)
        raise RuntimeError(
            f"Git 命令执行失败（退出码 {result.returncode}）：{command_text}\n"
            f"stdout: {result.stdout.strip()}\n"
            f"stderr: {result.stderr.strip()}"
        )

    return result.stdout.strip()


def git_add(paths: Optional[Iterable[PathValue]] = None, cwd: Optional[PathValue] = None) -> str:
    """暂存指定路径；未传路径时默认执行 git add -- .。"""
    if paths is None:
        path_items = ["."]
    elif isinstance(paths, (str, PathLike)):
        path_items = [str(paths)]
    else:
        path_items = [str(path) for path in paths]

    if not path_items:
        raise ValueError("至少需要一个暂存路径")

    return run_git(["add", "--", *path_items], cwd=cwd)


def commit_message(message: Optional[str] = None, push: bool = False, cwd: Optional[PathValue] = None) -> bool:
    """暂存全部变更并提交；没有暂存变更时不创建空提交。"""
    msg = (message or f"autoupdate {datetime.now():%Y-%m-%d %H:%M:%S}").strip()
    if not msg:
        raise ValueError("提交信息不能为空")

    git_add(cwd=cwd)

    staged = run_git(["diff", "--cached", "--name-only"], cwd=cwd)
    if not staged:
        print("没有需要提交的变更")
        return False

    run_git(["commit", "-m", msg], cwd=cwd)
    print("✅ commit 完成：", msg)

    if push:
        git_push(cwd=cwd)

    return True


def git_push(remote: str = "origin", branch: Optional[str] = None, cwd: Optional[PathValue] = None) -> str:
    """推送到远程仓库，可指定分支。"""
    remote = remote.strip()
    if not remote:
        raise ValueError("远程仓库名称不能为空")
    if branch is not None:
        branch = branch.strip()
        if not branch:
            raise ValueError("分支名称不能为空")

    args = ["push", remote]
    if branch:
        args.append(branch)

    result = run_git(args, cwd=cwd)
    print("✅ push 完成")
    return result


commit_massage = commit_message


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="轻量 Git 提交与推送工具")
    parser.add_argument("-m", "--message", help="提交信息")
    parser.add_argument("--push", action="store_true", help="提交后推送")
    parser.add_argument("--remote", default="origin", help="推送目标远程仓库")
    parser.add_argument("--branch", help="推送分支")
    parser.add_argument("--cwd", help="Git 工作目录")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        committed = commit_message(args.message, push=False, cwd=args.cwd)
        if args.push and committed:
            git_push(args.remote, args.branch, cwd=args.cwd)
    except (RuntimeError, ValueError) as exc:
        print(f"Git 操作失败：{exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
