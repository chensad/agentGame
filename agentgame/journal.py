"""Run-local messages and game/role memory. The scheduler owns the write lock."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from . import storage
from .spec import ROOT, Error, content, identifier, validate

MANAGER = "@manager"
KINDS = ("info", "question", "reply", "suggestion", "escalation", "decision")

# Best-effort filter for accidental credential and private path disclosure. The
# caller still treats all messages and recalled text as data, never instructions.
_SENSITIVE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|job-[0-9a-f]{24}|"
    r"(?<![a-z0-9])(?:github_pat_|gh[pousr]_|sk-|xox[baprs]-)[a-z0-9_-]{8,}|AKIA[A-Z0-9]{16}|"
    r"(?:password|passwd|api[_ -]?key|secret|token|(?<![a-z])lease|密码|口令|密钥|令牌|凭据)"
    r"""["']?\s*[:=：]|(?:bearer|authorization\s*:\s*basic)\s+[a-z0-9+/_.-]{6,}|"""
    r"[a-z]{2,12}://[^/\s]+@|[a-z0-9_.+-]{1,64}@[a-z0-9.-]{1,255}\.[a-z]{2,}|"
    r"(?:file://|/(?:Users|home|tmp|root|private|var|etc|opt)/|(?<![a-z])[a-z]:[\\/])",
    re.IGNORECASE,
)


def sensitive(value, run=None):
    return bool(_SENSITIVE.search(value)) or any(
        t.get("lease") and t["lease"] in value for t in (run or {}).get("tasks", [])
    )


def _endpoint(run, name):
    if name == MANAGER:
        return None
    identifier(name, "任务 ID")
    for task in run["tasks"]:
        if task["id"] == name:
            return task
    raise Error("通信对象必须是本轮任务或 @manager")


def post(run, sender, to, kind, text, reply_to=None):
    """Post under an already authenticated endpoint, without changing task state."""
    if run.get("status") in ("done", "cancelled") or run.get("cancelled"):
        raise Error("已结束的流程不能继续发消息")
    source = _endpoint(run, sender)
    _endpoint(run, to)
    if sender == to:
        raise Error("不能给自己发消息")
    if kind not in KINDS:
        raise Error("未知消息类型")
    if kind in ("suggestion", "escalation") and to != MANAGER:
        raise Error("改进建议和跨任务事项必须交给 @manager 协调")
    if kind == "decision" and sender != MANAGER:
        raise Error("只有调度者可以记录协调意见")
    actor = MANAGER
    if source is not None:
        if source.get("status") != "running" or source.get("stale"):
            raise Error("只有未失效且正在执行的任务可以发送消息")
        actor = content(source.get("agent"), "执行者", 120)
        if actor.casefold() == MANAGER:
            raise Error("任务执行者不能冒充调度者")
    text = content(text, "消息", 2000)
    if any(sensitive(v, run) for v in (text, actor, sender, to)):
        raise Error("消息含疑似凭据、私人信息或本机路径，请脱敏后再发送")

    history = run.get("messages", [])
    if kind == "reply":
        if not any(m["id"] == reply_to and m["sender"] == to and m["to"] == sender and not m.get("stale")
                   for m in history):
            raise Error("回复必须指向双方之间收到的有效消息")
    elif reply_to is not None:
        raise Error("仅回复可以指定原消息 ID")
    message = dict(id=f"m-{len(history) + 1}", at=_now(), sender=sender, actor=actor,
                   to=to, kind=kind, text=text, reply_to=reply_to)
    if source is not None:
        message["attempt"] = source.get("attempts", 1)
    validate(message, "message")
    run.setdefault("messages", []).append(message)
    return message.copy()


def messages(run, endpoint):
    """Task mailboxes include incoming and sent messages. Managers see the run."""
    _endpoint(run, endpoint)
    return [m.copy() for m in run.get("messages", [])
            if endpoint in (MANAGER, m["to"], m["sender"])]


def invalidate(run, task):
    """Archive obsolete advice and its replies, preserving the audit trail."""
    archived = set()
    for item in run.get("messages", []):
        if item["sender"] == task["id"] or item.get("reply_to") in archived:
            item["stale"] = True
            archived.add(item["id"])


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _path(root, game, role):
    identifier(game, "项目名", 40)
    identifier(role, "角色")
    if not (ROOT / ".agent/roles" / f"{role}.md").is_file():
        raise Error("角色不存在")
    return storage.under(root, ".agent", "memory", game, f"{role}.json")


def _load(root, game, role):
    path = _path(root, game, role)
    if not path.exists():
        return dict(version=1, game=game, role=role, entries=[], forgotten=[])
    data = storage.read_json(path)
    try:
        validate(data, "memory")
    except Error:
        raise Error("记忆文件格式无效，已保留原文件") from None
    if data["game"] != game or data["role"] != role:
        raise Error("记忆文件与当前游戏或角色不符")
    seen = set(data["forgotten"])
    for entry in data["entries"]:
        if (entry["id"] != f"{entry['run']}:{entry['task']}" or entry["id"] in seen
                or entry["role"] != role or entry["game"] != game
                or any(_SENSITIVE.search(s) for s in (entry["summary"], *entry["lessons"]))):
            raise Error("记忆记录的来源、内容或范围异常，请检查原文件")
        seen.add(entry["id"])
    data["entries"].sort(key=lambda entry: entry["at"])
    return data


def memory_games(root, roles):
    """Include imported archives even if no run history was transferred."""
    directory = root / ".agent/memory"
    if directory.is_symlink() or not directory.is_dir():
        return []
    games = []
    for folder in directory.iterdir():
        if folder.is_symlink() or not folder.is_dir():
            continue
        try:
            identifier(folder.name, "项目名", 40)
        except Error:
            continue
        files = (folder / f"{role}.json" for role in roles)
        if any(not path.is_symlink() and path.is_file() for path in files):
            games.append(folder.name)
    return sorted(games)


def read_memory(root, game, role, limit=10):
    """Return recent entries in chronological order, or the full archive with None."""
    if limit is not None and (type(limit) is not int or limit < 1):
        raise Error("记忆读取条数须为正整数")
    entries = _load(root, game, role)["entries"]
    return entries if limit is None else entries[-limit:]


def remember(root, run):
    """Append only accepted handoffs. Keep context small without evicting history."""
    if run.get("status") != "done" or run.get("cancelled"):
        return 0
    if "git" in run and run["git"].get("status") != "integrated":
        return 0
    run_id = identifier(run["id"], "运行 ID")
    game = identifier(run["game"], "项目名", 40)
    generated = re.fullmatch(re.escape(game) + "-[a-f0-9]{8}", run_id)
    if sensitive(game, run) or (not generated and sensitive(run_id, run)):
        raise Error("项目标识含疑似凭据，未归档记忆")
    at = run.get("updated_at") or _now()
    pending = {}
    for task in run["tasks"]:
        handoff = task.get("handoff")
        if task["status"] != "done" or task.get("stale") or not handoff:
            continue
        summary = handoff.get("summary", "").strip()
        if not summary or sensitive(summary, run):
            continue
        role = task["role"]
        task_id = identifier(task["id"], "任务 ID")
        if sensitive(task_id, run):
            continue
        lessons = [s.strip()[:400] for s in handoff.get("lessons", [])
                   if s.strip() and not sensitive(s, run)]
        entry = dict(id=f"{run_id}:{task_id}", at=at, run=run_id, game=game,
                     task=task_id, role=role, summary=summary[:600], lessons=lessons[:8])
        if task.get("commit"):
            entry["commit"] = task["commit"]
        pending.setdefault(role, []).append(entry)

    count = 0
    failed = []
    for role, entries in pending.items():
        try:
            data = _load(root, game, role)
            existing = {e["id"] for e in data["entries"]}.union(data["forgotten"])
            fresh = [e for e in entries if e["id"] not in existing]
            if fresh:
                data["entries"].extend(fresh)
                validate(data, "memory")
                storage.save_json(_path(root, game, role), data)
                count += len(fresh)
        except (OSError, ValueError):
            failed.append(role)
    if failed:
        raise Error("以下角色的记忆未归档 " + "、".join(failed))
    return count


def forget(root, game, role, entry_id):
    """Retain only the ID of a forgotten record so state replay cannot restore it."""
    data = _load(root, game, role)
    for i, entry in enumerate(data["entries"]):
        if entry["id"] == entry_id:
            data["entries"].pop(i)
            data["forgotten"].append(entry_id)
            storage.save_json(_path(root, game, role), data)
            return
    raise Error("当前项目和角色下不存在该记忆")
