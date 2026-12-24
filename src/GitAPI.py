from __future__ import annotations

import subprocess
from datetime import datetime
from os import PathLike
from typing import Iterable, Optional, Sequence, Union

PathValue = Union[str, PathLike[str]]


def run_git(
    args: Sequence[str],
    cwd: Optional[PathValue] = None,
    timeout: Optional[float] = None,
) -> str:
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


def git_add(paths: Optional[Iterable[PathValue]] = None,cwd: Optional[PathValue] = None,) -> str:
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


def git_commit(    message: Optional[str] = None,    cwd: Optional[PathValue] = None,) -> bool:
    """
    提交已暂存变更；没有暂存变更时不创建空提交。
    """
    msg = (message or f"autoupdate {datetime.now():%Y-%m-%d %H:%M:%S}").strip()
    if not msg:
        raise ValueError("提交信息不能为空")

    staged = run_git(["diff", "--cached", "--name-only"], cwd=cwd)
    if not staged:
        print("没有需要提交的变更")
        return False

    run_git(["commit", "-m", msg], cwd=cwd)
    print("✅ commit 完成：", msg)
    return True


commit_message = git_commit


def git_push(remote: str = "origin",branch: Optional[str] = None,cwd: Optional[PathValue] = None,) -> str:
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


def git_auto(
    paths: Optional[Iterable[PathValue]] = None,
    commit_msg: Optional[str] = None,
    remote: str = "origin",
    branch: Optional[str] = None,
    cwd: Optional[PathValue] = None,
) -> int:
    """一键：add → commit（有变更才提交）→ push"""
    git_add(paths=paths, cwd=cwd)
    committed = git_commit(message=commit_msg, cwd=cwd)
    if committed:
        git_push(remote=remote, branch=branch, cwd=cwd)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """
    简单命令行入口。如果你想要命令行参数解析（自定义 message、路径），可以在这里加 argparse。
    这里默认就是当前目录一键提交推送。
    """
    try:
        return git_auto()
    except Exception as e:
        print(f"❌ 错误：{e}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
