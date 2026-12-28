"""Check a complete candidate on an isolated tree before advancing develop."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .git_tasks import git, read_markdown
from .spec import Error, covers, identifier, safe_path
from .storage import artifact


def revision(root, branch):
    return git(root, "rev-parse", "--verify", f"refs/heads/{branch}^{{commit}}")


def ensure_candidate(root, run):
    info = run["git"]
    branch = "integration/" + identifier(run["id"])
    if info["branch"] != branch or revision(root, branch) != info["head"]:
        raise Error("候选分支与任务记录不一致，请检查分支历史")
    if git(root, "branch", "--show-current") != "develop":
        raise Error("请在主工作区切换到 develop 后重试，其他分支不会被修改")
    if git(root, "status", "--porcelain", "-uno"):
        raise Error("develop 有暂存或未提交的修改，请先处理")
    if git(root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--",
           f"games/{identifier(run['game'])}/"):
        raise Error("游戏目录存在本地改动或未跟踪文件，请先核实")


def names(root, before, after):
    files = git(root, "diff", "--no-renames", "--name-only", "-z", before, after, "--")
    return [s for s in files.split("\0") if s]


def inspect(root, run):
    """Require independent QA and review of the same code that will ship."""
    info = run["git"]
    base, head = info["base"], info["head"]
    git(root, "merge-base", "--is-ancestor", base, head)
    git(root, "diff", "--check", base, head, "--")
    prefix = f"games/{run['game']}/"
    scopes = [scope for t in run["tasks"] for scope in t["writes"]]
    files = names(root, base, head)
    for path in files:
        name = safe_path(path.removeprefix(prefix))
        if not path.startswith(prefix) or not any(covers(scope, name) for scope in scopes):
            raise Error(f"候选版本越界修改 {path}")
    if not files:
        raise Error("没有可集成的变更")
    roles = {"tester": [], "reviewer": []}
    authors = set()
    for task in run["tasks"]:
        git(root, "merge-base", "--is-ancestor", task["commit"], head)
        if task["role"] in roles:
            roles[task["role"]].append(task)
        else:
            authors.add(task["agent"])
    if not all(roles.values()):
        raise Error("缺少测试或独立审查阶段")
    testers = {t["agent"] for t in roles["tester"]}
    reviewers = {t["agent"] for t in roles["reviewer"]}
    if testers & reviewers or (testers | reviewers) & authors:
        raise Error("实现、测试和审查必须由不同执行者完成")
    for task in roles["tester"] + roles["reviewer"]:
        reports = [n for n in task["deliverables"] if n.startswith("reports/") and n.endswith(".md")]
        if not reports:
            raise Error(f"{task['id']} 缺少报告")
        for name in reports:
            text = read_markdown(root, run, name)
            if not text.strip() or text != artifact(root, run, name).read_text(encoding="utf8"):
                raise Error(f"验收报告与候选版本不符 {name}")
        for path in names(root, task["base_commit"], head):
            name = path.removeprefix(prefix)
            if name == "README.md" or name.startswith("reports/") and name.endswith(".md"):
                continue
            if run["workflow"] == "release" and name.startswith("dist/") and task["id"] != "smoke":
                continue
            raise Error(f"{task['id']} 领取后代码又发生变化，请重新验收 {path}")
    return f"范围与格式检查通过，共 {len(files)} 个文件，测试与审查报告已核对"


def candidate(root, run):
    """Also test the combined tree if another game landed during this run."""
    info = run["git"]
    current = revision(root, "develop")
    head = info["head"]
    git(root, "merge-base", "--is-ancestor", info["base"], current)
    if current == info["base"]:
        return current, head
    if names(root, info["base"], current):
        tree = git(root, "merge-tree", "--write-tree", current, head).splitlines()[0]
        if git(root, "diff", "--name-only", head, tree, "--", f"games/{run['game']}/"):
            raise Error("develop 中的同一游戏已更新，请基于新版本重新开发和审查")
        combined = git(root, "commit-tree", tree, "-p", current, "-p", head,
                       "-m", f"Integrate {run['id']} into develop")
        return current, combined
    tree = git(root, "rev-parse", f"{head}^{{tree}}")
    return current, git(root, "commit-tree", tree, "-p", current, "-p", head,
                        "-m", f"Integrate {run['id']} into develop")


def test_commands(game, cfg):
    commands = []
    tests = game / "tests"
    if tests.is_dir() and any(tests.glob("test*.py")):
        commands.append([sys.executable, "-m", "unittest", "discover", "-s", "tests"])
    js_tests = [p.relative_to(game).as_posix() for p in sorted(tests.rglob("*.test.*"))
                if p.suffix in (".js", ".mjs", ".cjs")]
    if js_tests:
        commands.append(["node", "--test", *js_tests])
    for command in cfg.get("game_checks", {}).get(game.name, []):
        commands.append([sys.executable if s == "{python}" else s for s in command])
    return commands


def test_tree(root, run, cfg, commit):
    """Execute trusted project checks against the exact tree to be integrated."""
    with tempfile.TemporaryDirectory(prefix="agentgame-check-") as folder:
        checkout = Path(folder) / "tree"
        git(root, "worktree", "add", "--quiet", "--detach", str(checkout), commit)
        try:
            game = checkout / "games" / run["game"]
            for task in run["tasks"]:
                for name in task["deliverables"]:
                    path = game / safe_path(name)
                    if not path.is_file() or not path.stat().st_size:
                        raise Error(f"成品缺少交付物 {name}")
            commands = test_commands(game, cfg)
            for cmd in commands:
                result = subprocess.run(cmd, cwd=game, capture_output=True, encoding="utf8",
                                        errors="replace", timeout=cfg["timeout_seconds"],
                                        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
                if result.returncode:
                    output = (result.stderr or result.stdout).strip()[-800:]
                    raise Error(f"测试未通过（{Path(cmd[0]).name}，退出码 {result.returncode}）{output}")
            if git(checkout, "status", "--porcelain", "-uno") or git(checkout, "rev-parse", "HEAD") != commit:
                raise Error("测试修改了受版本控制的内容")
            return f"交付物完整性通过，执行 {len(commands)} 条附加游戏测试命令"
        finally:
            git(root, "worktree", "remove", "--force", str(checkout))


def check(root, run, cfg):
    info = run["git"]
    checks = info["checks"]
    name = "分支与审查"
    try:
        ensure_candidate(root, run)
        summary = inspect(root, run)
        checks.append(dict(name=name, ok=True, summary=summary))
        name = "集成测试"
        previous, commit = candidate(root, run)
        summary = test_tree(root, run, cfg, commit)
        checks.append(dict(name=name, ok=True, summary=summary))
        return previous, commit
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        checks.append(dict(name=name, ok=False, summary=str(exc)))
        raise


def advance(root, run, previous, commit):
    ensure_candidate(root, run)
    if revision(root, "develop") != previous:
        raise Error("检查期间 develop 已更新，请重试集成")
    # Never switch branches or target main. Advance to precisely the tested object.
    git(root, "merge", "--ff-only", "--no-overwrite-ignore", commit)
    if revision(root, "develop") != commit:
        raise Error("请核实 develop 分支位置")
