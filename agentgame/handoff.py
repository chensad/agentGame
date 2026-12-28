"""Structured handoffs for chat, CLI and process workers."""
from __future__ import annotations

from .spec import ROOT, Error
from .storage import read_json

FIELDS = {"verification": "验证证据", "issues": "遗留问题与未验证项", "risks": "风险与影响",
          "next_steps": "后续配合", "suggestions": "主动改进建议", "lessons": "角色经验"}
REVIEWS = {"tester", "reviewer"}
VERDICTS = {"done": "APPROVED", "rework": "CHANGES_REQUESTED", "blocked": "BLOCKED",
            "decision": "BLOCKED", "failed": "BLOCKED"}


def schema(task, version):
    """Generate the exact contract for this role and number of acceptance criteria."""
    spec = read_json(ROOT / ".agent/schemas/result.schema.json")
    if version < 2:
        return spec
    length = len(task["criteria"])
    done = next(rule["then"] for rule in spec["allOf"]
                if rule["if"]["properties"]["status"]["const"] == "done")
    done["required"] = ["verification"]
    done["properties"]["verification"].update(minItems=length, maxItems=length)
    if task["role"] in REVIEWS:
        done["required"].append("verdict")
        done["properties"]["verdict"] = {"const": "APPROVED"}
        for status, verdict in VERDICTS.items():
            if status != "done":
                spec["allOf"].append({"if": {"properties": {"status": {"const": status}}},
                                      "then": {"properties": {"verdict": {"const": verdict}}}})
    else:
        del spec["properties"]["verdict"]
    return spec


def check(task, result, version):
    if version >= 2 and result["status"] == "done":
        count = len(task["criteria"])
        if len(result.get("verification", [])) != count:
            raise Error(f"请按验收标准顺序提交 {count} 条验证证据，每项一条")
        if task["role"] in REVIEWS and result.get("verdict") != "APPROVED":
            raise Error("测试与审查通过时须明确填写 APPROVED 结论")
    if "verdict" in result:
        if task["role"] not in REVIEWS:
            raise Error("只有测试与审查角色可以提交验收结论")
        if result["verdict"] != VERDICTS[result["status"]]:
            raise Error("验收结论与交接状态不一致")
    if any("decision" == message["kind"] for message in result.get("messages", [])):
        raise Error("执行者不能发布主 Agent 协调意见")


def make(run, job, task, result, at):
    # Store the accepted status, not just the worker's claim of success.
    outcome = result["status"]
    summary = result["summary"].strip()
    if job.get("stale"):
        outcome, summary = "stale", "上游返工，本次交接已作废"
    elif outcome == "done" and task["status"] != "done":
        outcome, summary = "failed", task["summary"]
    data = dict(run=run["id"], task=job["id"], role=job["role"], actor=job["agent"],
                attempt=job["attempts"], at=at, status=outcome, summary=summary,
                criteria=job["criteria"], deliverables=job["deliverables"],
                changes=task["changes"] if outcome == "done" else [],
                target=result.get("target") if outcome == "rework" else None, branch=task.get("branch"),
                base_commit=task.get("base_commit"), commit=task.get("commit"),
                verdict=VERDICTS.get(outcome, "") if job["role"] in REVIEWS else "")
    data.update({name: result.get(name, []) if outcome != "stale" else [] for name in FIELDS})
    return data


def describe(data):
    """Render a self-contained Markdown record without credentials or machine paths."""
    lines = [f"### 第 {data['attempt']} 次交接 · {data['status']}", "",
             f"{data['at']} · {data['actor']} · {data['role']} · {data['task']}", "",
             data["summary"], ""]
    if data["verdict"]:
        lines.append(f"验收结论 {data['verdict']}")
    if data["target"]:
        lines.append(f"退回任务 {data['target']}")
    if data["branch"]:
        lines.append(f"分支 `{data['branch']}`　基线 `{data['base_commit']}`　提交 `{data['commit'] or '无'}`")
    for key, label in (("deliverables", "计划交付"), ("changes", "实际改动")):
        lines += ["", f"**{label}**", ""] + ([f"- `{item}`" for item in data[key]] or ["无"])
    for key, label in FIELDS.items():
        lines += ["", f"**{label}**", ""]
        entries = data[key]
        if key == "verification" and data["status"] == "done":
            entries = [f"{criterion} → {proof}" for criterion, proof in zip(data["criteria"], entries)]
        lines += [f"- {item}" for item in entries] or ["未填报"]
    return lines + [""]
