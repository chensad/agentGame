"""Local atomic state and isolated per-attempt game directories."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from . import git_tasks
from .spec import Error, covers, identifier, safe_path

_MUTEX = threading.RLock()


@contextmanager
def locked(root):
    # A process lock protects against CLI and dashboard racing for the same task.
    with _MUTEX, (root / ".agent/runtime.lock").open("a+b") as file:
        if os.name == "nt":
            import msvcrt
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(file, fcntl.LOCK_EX)
        yield


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf8") as fp:
            fp.write(text)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def save_json(path, obj):
    atomic_text(path, json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf8"))
    except (OSError, ValueError) as exc:
        raise Error(f"无法读取 {path.name}，请检查记录是否存在且可解析") from exc


def under(root, *parts):
    path = root.joinpath(*parts)
    if path.resolve() != path:
        raise Error(f"工作目录不能包含软链接或上级目录 {path}")
    return path


def game_dir(root, run):
    return under(root, "games", identifier(run["game"]))


def artifact(root, run, name):
    return under(root, "tasks", identifier(run["id"]), "artifacts", safe_path(name))


def manifest(base):
    result = {}
    if base.is_symlink() or not base.is_dir():
        raise Error(f"无效的游戏目录 {base}")
    for path in base.rglob("*"):
        name = safe_path(path.relative_to(base).as_posix())
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise Error(f"不允许链接或特殊文件 {name}")
        if path.is_file():
            digest = hashlib.sha256()
            with path.open("rb") as fp:
                for chunk in iter(lambda: fp.read(1024 * 1024), b""):
                    digest.update(chunk)
            result[name] = [digest.hexdigest(), path.stat().st_mode & 0o777]
    return result


def scratch(root, run, task):
    return under(root, ".agent", "workspaces", identifier(run["id"]), identifier(task["lease"]))


def workspace(root, run, task):
    return under(scratch(root, run, task), "checkout", "games", identifier(run["game"]))


def prepare(root, run, task):
    folder = scratch(root, run, task)
    folder.mkdir(parents=True, exist_ok=False)
    if run["workspace"] == "git":
        git_tasks.prepare(root, run, task, folder / "checkout")
        dest = workspace(root, run, task)
        dest.mkdir(parents=True, exist_ok=True)
        files = manifest(dest)
    else:
        source = game_dir(root, run)
        dest = workspace(root, run, task)
        files = manifest(source)
        shutil.copytree(source, dest)
        if manifest(dest) != files:
            raise Error("创建工作区期间文件有变动，请重试")
    save_json(folder / "baseline.json", files)
    if run["workspace"] == "git" and task.get("role") in ("tester", "reviewer"):
        # Force this attempt to produce its own report, even after a rework.
        # Only the disposable task checkout is affected.
        for name in task["deliverables"]:
            if name.startswith("reports/") and name.endswith(".md"):
                under(dest, safe_path(name)).unlink(missing_ok=True)
    return dest


def cleanup(root, run, task):
    folder = scratch(root, run, task)
    if run["workspace"] == "git":
        git_tasks.git(root, "worktree", "remove", str(folder / "checkout"))
    shutil.rmtree(folder)


def integrate(root, run, task):
    """Publish the verified delta only. Keep a rollback copy until all writes finish."""
    folder = scratch(root, run, task)
    base = read_json(folder / "baseline.json")
    dest, work = game_dir(root, run), workspace(root, run, task)
    proposed = manifest(work)
    if run["workspace"] == "git":
        concurrent = git_tasks.concurrent_changes(root, run, task)
    else:
        current = manifest(dest)
        concurrent = {p for p in current.keys() | base.keys() if current.get(p) != base.get(p)}
    removed = base.keys() - proposed.keys()
    if removed:
        raise Error(f"禁止自动删除文件，请提交重大决策 {sorted(removed)}")
    changes = sorted(name for name in proposed if proposed[name] != base.get(name))
    for name in changes:
        if not any(covers(scope, name) for scope in task["writes"]):
            raise Error(f"文件超出写入范围 {name}")
        if name in concurrent:
            raise Error(f"合入冲突，保留主目录原件 {name}")
    for name in task["deliverables"]:
        if name not in proposed or not (work / name).stat().st_size:
            raise Error(f"交付物缺失或为空 {name}")
        if name in concurrent:
            raise Error(f"交付物在执行期间已被更改 {name}")
    # A later iteration may replace the same design or test report in games/.
    for name in task["deliverables"]:
        if name.endswith(".md"):
            atomic_text(artifact(root, run, name), (work / name).read_text(encoding="utf8"))
    if run["workflow"] == "demo":
        for name in ("index.html", "game.js", "scene.js"):
            if name in changes:
                atomic_text(artifact(root, run, name), (work / name).read_text(encoding="utf8"))
    if run["workspace"] == "git":
        git_tasks.integrate(root, run, task, folder / "checkout", changes)
        return changes
    applied = []
    try:
        for name in changes:
            target = dest / name
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                backup = folder / "backup" / name
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, backup)
            temp = folder / "incoming"
            shutil.copy2(work / name, temp)
            os.replace(temp, target)
            applied.append(name)
    except OSError:
        for name in reversed(applied):
            if name in base:
                os.replace(folder / "backup" / name, dest / name)
            else:
                (dest / name).unlink()
        raise
    return changes
