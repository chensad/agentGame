"""Task worktrees and local, per-run integration refs. Never publish develop or main."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .spec import Error, identifier, safe_path


def _output(cwd, *args):
    try:
        process = subprocess.run(["git", *args], cwd=cwd, text=True, encoding="utf8",
                                 capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise Error(f"Git {args[0]} 执行失败：{exc}") from exc
    if process.returncode:
        message = (process.stderr or process.stdout).strip()[:1000]
        raise Error(f"Git {args[0]} 失败：{message or process.returncode}")
    return process.stdout


def git(cwd, *args):
    return _output(cwd, *args).rstrip("\n")


def _game(run):
    return f"games/{identifier(run['game'])}"


def _candidate(run):
    return "integration/" + identifier(run["id"])


def _branch(run, task):
    attempt = task["attempts"]
    if type(attempt) is not int or attempt < 1:
        raise Error("无效任务尝试次数")
    return f"agent/{identifier(run['id'])}/{identifier(task['id'])}-{attempt}"


def _status(root, *paths):
    return git(root, "status", "--porcelain=v1", "-z", "--no-renames",
               "--untracked-files=all", "--ignored", "--", *paths)


def start(root, run):
    """Fork the run from a committed develop, without checking out either ref."""
    version = re.search(r"(\d+)\.(\d+)", git(root, "--version"))
    if not version or tuple(map(int, version.groups())) < (2, 38):
        raise Error("Git 工作流需要 Git 2.38 或更高版本")
    if Path(git(root, "rev-parse", "--show-toplevel")).resolve() != root.resolve():
        raise Error("工作目录必须为 Git 仓库根目录")
    git(root, "var", "GIT_AUTHOR_IDENT")
    git(root, "var", "GIT_COMMITTER_IDENT")
    if _status(root, _game(run)):
        raise Error("游戏目录存在未提交、未跟踪或忽略的文件，请先核对原件")
    base = git(root, "rev-parse", "--verify", "refs/heads/develop^{commit}")
    branch = _candidate(run)
    git(root, "branch", "--no-track", branch, base)
    run["git"] = dict(branch=branch, base=base, head=base)


def _head(root, run):
    info = run.get("git", {})
    ref = "refs/heads/" + _candidate(run)
    if info.get("branch") != _candidate(run) or git(root, "rev-parse", "--verify", ref) != info.get("head"):
        raise Error("候选分支与运行记录不一致，请检查分支历史")
    return info["head"]


def read_markdown(root, run, name):
    """Read the exact approved text, including final newlines."""
    return _output(root, "show", f"{_head(root, run)}:{_game(run)}/{safe_path(name)}")


def prepare(root, run, task, checkout):
    head = _head(root, run)
    branch = _branch(run, task)
    git(root, "worktree", "add", "--quiet", "-b", branch, str(checkout), head)
    task.pop("commit", None)
    task.update(branch=branch, base_commit=head)


def _changed(root, *revisions):
    names = git(root, "diff", "--no-renames", "--name-only", "-z", *revisions, "--")
    return set(names.split("\0")) - {""}


def concurrent_changes(root, run, task):
    """An earlier concurrent task may have advanced the candidate since claim."""
    base, head = task["base_commit"], _head(root, run)
    if base == head:
        return set()
    git(root, "merge-base", "--is-ancestor", base, head)
    prefix = _game(run) + "/"
    return {p[len(prefix):] for p in _changed(root, base, head) if p.startswith(prefix)}


def integrate(root, run, task, checkout, changes):
    """Commit exactly the scoped delta, then merge using a compare-and-swap ref."""
    branch = _branch(run, task)
    head = _head(root, run)
    base = task["base_commit"]
    ref = "refs/heads/" + _candidate(run)
    if ("branch " + ref) in git(root, "worktree", "list", "--porcelain", "-z").split("\0"):
        raise Error("候选分支已被检出，请先释放该工作树")
    if (task.get("branch") != branch
            or git(checkout, "symbolic-ref", "HEAD") != f"refs/heads/{branch}"
            or git(checkout, "rev-parse", "HEAD") != base):
        raise Error("任务工作树的分支或 HEAD 已变化，拒绝提交")

    # Check the whole checkout, including staged paths and ignored files. Use -z
    # so spaces, non-ASCII names and special characters remain unambiguous.
    allowed = {f"{_game(run)}/{name}" for name in changes}
    for line in _status(checkout).split("\0"):
        if line and (line.startswith("!!") or line[3:] not in allowed):
            raise Error(f"工作树中有越权或被忽略的改动：{line[3:]}")
    if changes:
        git(checkout, "add", "--", _game(run))
    if _changed(checkout, "--cached", base) != allowed:
        raise Error("实际暂存文件与已核对的交付物不一致")
    git(checkout, "diff", "--cached", "--check", base, "--")
    tree = git(checkout, "write-tree")
    # An unchanged retest or audit still gets a traceable commit.
    git(checkout, "commit", "--quiet", "--allow-empty", "-m",
        f"[{run['id']}/{task['id']}] {task['title']} ({task['agent']})")
    commit = git(checkout, "rev-parse", "HEAD")
    if (git(checkout, "show", "-s", "--format=%T %P", commit) != f"{tree} {base}"
            or git(checkout, "symbolic-ref", "HEAD") != f"refs/heads/{branch}"
            or _status(checkout)):
        raise Error("提交结果与已核对的任务快照不一致")
    task["commit"] = commit

    # merge-tree leaves both checkouts untouched on conflicts. A concurrent
    # external change to the candidate causes update-ref to fail atomically.
    merged_tree = git(root, "merge-tree", "--write-tree", head, commit).splitlines()[0]
    if _changed(root, head, merged_tree) != allowed:
        raise Error("合并结果与已核对的文件范围不一致")
    message = f"Merge {branch} into {_candidate(run)}"
    merged = git(root, "commit-tree", merged_tree, "-p", head, "-p", commit, "-m", message)
    git(root, "update-ref", "--no-deref", "-m", message, ref, merged, head)
    run["git"]["head"] = merged
