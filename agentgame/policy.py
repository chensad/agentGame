"""Role-level ceilings. A workflow may only grant a subset to each task."""
from __future__ import annotations

from pathlib import Path

import yaml


class _TeamLoader(yaml.SafeLoader):
    """Fail closed on accidentally repeated permissions in team.yaml."""

    def construct_mapping(self, node, deep=False):
        from .spec import Error

        self.flatten_mapping(node)
        fields = {}
        for key, value in node.value:
            name = self.construct_object(key, deep=deep)
            if not isinstance(name, str) or name in fields:
                raise Error(f"团队配置第 {key.start_mark.line + 1} 行字段名无效或重复")
            fields[name] = self.construct_object(value, deep=deep)
        return fields


def load_team(root):
    """Load the seven portable role definitions and their maximum writable scopes."""
    from .spec import Error, safe_path, validate

    directory = Path(root) / ".agent"
    try:
        policy = yaml.load((directory / "team.yaml").read_text(encoding="utf8"), Loader=_TeamLoader)
    except (OSError, UnicodeError, yaml.YAMLError) as exc:
        raise Error(f"无法读取团队配置 team.yaml：{exc}") from exc
    validate(policy, "team")
    for role, profile in policy["roles"].items():
        if not (directory / "roles" / f"{role}.md").is_file():
            raise Error(f"缺少角色说明 {role}.md")
        for path in profile["writes"]:
            safe_path(path)
    return policy["roles"]


def check_task(team, task):
    """Validate a workflow stage or a persisted runtime task before using its grants."""
    from .spec import Error, covers, safe_path

    role = task.get("role") if isinstance(task, dict) else None
    if not isinstance(role, str) or role not in team:
        raise Error(f"未登记的团队角色 {role!r}")
    for field in ("writes", "deliverables"):
        paths = task.get(field)
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise Error(f"{role} 的 {field} 必须是路径列表")
        for path in paths:
            safe_path(path)
    for path in task["writes"]:
        if not any(covers(scope, path) for scope in team[role]["writes"]):
            raise Error(f"{role} 越权写入 {path}，请向项目经理提交变更建议")
    for path in task["deliverables"]:
        if path.endswith("/") or not any(covers(scope, path) for scope in task["writes"]):
            raise Error(f"{role} 的交付物超出任务写入范围或不是文件 {path}")


def check_result(team, task, result):
    """Enforce role authority in addition to the engine's ancestor and lease checks."""
    from .spec import Error

    check_task(team, task)
    role = task["role"]
    if not isinstance(result, dict) or result.get("status") not in (
            "done", "failed", "blocked", "decision", "rework"):
        raise Error(f"{role} 的交接状态无效")
    if result["status"] == "rework" and not team[role]["may_rework"]:
        raise Error(f"{role} 无权直接退回上游任务，请提出改进建议或上报项目经理")
