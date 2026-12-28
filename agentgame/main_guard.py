"""Local guards for main. This module deliberately has no merge or push operation."""
from __future__ import annotations

from pathlib import Path

from .git_tasks import git
from .integration import revision
from .spec import Error

GUARD = r"""#!/bin/sh
# AgentGame main guard v1
set -eu

guard() {
    [ "$3" = refs/heads/main ] || return 0
    [ "$1" != "$2" ] || return 0
    tip=$(git rev-parse --verify refs/heads/develop) || exit 1
    if [ "$2" != "$tip" ] || [ "${AGENTGAME_MAIN_APPROVAL:-}" != "$1:$2" ]; then
        echo "AgentGame: main requires separate approval for this exact main -> develop pair. Run ./agent main-plan." >&2
        exit 1
    fi
    git merge-base --is-ancestor "$1" "$2" || exit 1
}

case "$0" in
    */pre-push|pre-push)
        while read -r local_ref new remote_ref old; do
            guard "$old" "$new" "$remote_ref"
        done ;;
    *)
        [ "$1" = prepared ] || exit 0
        while read -r old new ref; do
            guard "$old" "$new" "$ref"
        done ;;
esac
"""


def install(root):
    """Only install into the default local hooks directory. Never replace other hooks."""
    if git(root, "config", "--default", "", "--get", "core.hooksPath"):
        raise Error("仓库已有自定义 hooks 路径，请手动整合保护规则")
    common = Path(git(root, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    directory = common / "hooks"
    if directory.is_symlink():
        raise Error("hooks 目录是符号链接，请手动整合保护规则")
    directory.mkdir(exist_ok=True)
    hooks = [directory / name for name in ("reference-transaction", "pre-push")]
    for hook in hooks:
        if hook.is_symlink() or (hook.exists() and hook.read_bytes() != GUARD.encode()):
            raise Error(f"保留现有钩子 {hook.name}，请手动整合保护规则")
    for hook in hooks:
        if not hook.exists():
            with hook.open("xb") as fp:
                fp.write(GUARD.encode())
        hook.chmod(0o755)


def plan(root):
    main = revision(root, "main")
    develop = revision(root, "develop")
    git(root, "merge-base", "--is-ancestor", main, develop)
    summary = git(root, "diff", "--stat", main, develop, "--")
    return (f"main     {main}\ndevelop  {develop}\n{summary or '无内容变更'}\n"
            "仅预览。确认测试与独立审查后，合入 main 前仍需用户明确同意这两个版本。")
