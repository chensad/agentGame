"""Portable contracts for game pipelines."""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from . import policy

ROOT = Path(__file__).resolve().parents[1]


class Error(ValueError):
    """Actionable validation or workflow error."""


def identifier(value, name="ID", limit=64):
    if (not isinstance(value, str) or len(value) > limit
            or not re.fullmatch(r"[a-z][a-z0-9-]*", value)
            or Path(value).is_reserved()):
        raise Error(f"{name} 须以小写字母开头，只能有小写字母、数字、连字符，最多 {limit} 字符")
    return value


def content(value, name, limit=4000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise Error(f"{name} 不能为空，最多 {limit} 字符")
    return value.strip()


def validate(data, schema):
    path = ROOT / ".agent" / "schemas" / f"{schema}.schema.json"
    validator = Draft202012Validator(json.loads(path.read_text(encoding="utf8")))
    error = next(validator.iter_errors(data), None)
    if error:
        raise Error(f"{schema} {error.json_path}: {error.message}")


def safe_path(path):
    parts = path.removesuffix("/").split("/")
    if (any(s in ("", ".", "..") or s.lower() in (".git", ".agent", ".env")
            or s.endswith((" ", ".")) for s in parts)
            or re.search(r'[\\:*?"<>|\x00-\x1f]', path)):
        raise Error(f"不支持该路径 {path!r}")
    return path


def covers(scope, path):
    return path == scope or scope.endswith("/") and path.startswith(scope)


def overlap(a, b):
    return any(covers(x, y) or covers(y, x) or x.rstrip("/") == y.rstrip("/")
               or y.startswith(x + "/") or x.startswith(y + "/") for x in a for y in b)


def ancestors(stages, task_id):
    graph = {s["id"]: s["needs"] for s in stages}
    pending, result = [task_id], set()
    while pending:
        node = pending.pop()
        for parent in graph[node]:
            if parent not in graph:
                raise Error(f"{node} 引用了未知依赖 {parent}")
            if parent == task_id:
                raise Error(f"{parent} 存在循环依赖")
            if parent not in result:
                result.add(parent)
                pending.append(parent)
    return result


def check_workflow(spec, root=ROOT, team=None):
    validate(spec, "workflow")
    stages = spec["stages"]
    for stage in stages:
        validate(stage, "task")
        if not (root / ".agent" / "roles" / (stage["role"] + ".md")).is_file():
            raise Error(f"缺少角色 {stage['role']}")
        for path in stage["writes"] + stage["deliverables"]:
            safe_path(path)
        for path in stage["deliverables"]:
            if path.endswith("/") or not any(covers(w, path) for w in stage["writes"]):
                raise Error(f"{stage['id']} 的交付物超出写入范围或不是文件 {path}")
    if len({s["id"] for s in stages}) != len(stages):
        raise Error("流程内任务 ID 重复")
    graph = {s["id"]: ancestors(stages, s["id"]) for s in stages}
    for index, a in enumerate(stages):
        for b in stages[:index]:
            if (a["id"] not in graph[b["id"]] and b["id"] not in graph[a["id"]]
                    and overlap(a["writes"], b["writes"])):
                raise Error(f"{a['id']} 和 {b['id']} 并行写入冲突，请隔离目录或声明依赖")
    team = policy.load_team(root) if team is None else team
    for stage in stages:
        policy.check_task(team, stage)


def read_yaml(path):
    try:
        return yaml.safe_load(path.read_text(encoding="utf8"))
    except (yaml.YAMLError, FileNotFoundError) as exc:
        raise Error(f"无法读取 {path.name}: {exc}") from exc


def workflows(root=ROOT, team=None):
    team = policy.load_team(root) if team is None else team
    result = {}
    for path in sorted((root / ".agent/workflows").glob("*.yaml")):
        name = identifier(path.stem)
        spec = read_yaml(path)
        try:
            check_workflow(spec, root, team)
        except Error as exc:
            raise Error(f"{name}: {exc}") from exc
        result[name] = dict(spec, id=name)
    if not result:
        raise Error("没有可用工作流")
    return result


def config(root=ROOT):
    cfg = read_yaml(root / ".agent/config.yaml")
    if not isinstance(cfg, dict) or cfg.get("version") != 1 or cfg.get("workspace") not in ("auto", "copy", "git"):
        raise Error("配置版本必须为 1，workspace 必须为 auto、copy 或 git")
    if not isinstance(cfg.get("game_checks", {}), dict):
        raise Error("game_checks 应以游戏项目名分组")
    for game, commands in cfg.get("game_checks", {}).items():
        identifier(game, "游戏名", 40)
        if not isinstance(commands, list) or not all(
                isinstance(cmd, list) and cmd and all(isinstance(s, str) and s for s in cmd)
                for cmd in commands):
            raise Error("每条游戏测试命令都须为非空参数列表")
    for key in ("max_parallel", "max_attempts", "timeout_seconds"):
        if type(cfg.get(key)) is not int or cfg[key] < 1:
            raise Error(f"{key} 必须是正整数")
    return cfg
