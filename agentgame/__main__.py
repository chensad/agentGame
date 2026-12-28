"""CLI for both human operators and chat-driven agent hosts."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from .engine import Engine, public, report
from . import handoff, journal
from .runner import demo, run_workers
from .spec import Error

ACTIONS = {"cancel": "结束本轮并保留已合入成果", "note": "发送任务交接消息",
           "pause": "暂停派发", "resume": "恢复派发", "approve": "批准决策",
           "reject": "驳回决策", "unblock": "解除阻塞", "retry": "重新尝试",
           "recover": "撤回中断的任务并保留原工作区", "redo": "退回已完成的上游任务"}


def output(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def parser():
    cli = argparse.ArgumentParser(prog="agent", description="AgentGame 游戏研发工作台")
    cmds = cli.add_subparsers(required=True, dest="command")

    def add(name, help_text, run=False, task=False):
        p = cmds.add_parser(name, help=help_text, description=help_text)
        if run:
            p.add_argument("run", metavar="RUN")
        if task:
            p.add_argument("task", metavar="TASK")
        return p

    add("verify", "检查工作流、角色与任务范围")
    add("guard-main", "为本地仓库安装 main 引用和推送保护")
    add("main-plan", "只读预览 main 和 develop 的版本及差异")
    add("workflows", "查看完整流程定义")
    p = add("team", "查看七个岗位与权限上限")
    p.add_argument("role", nargs="?")
    p = add("memory", "查看一个游戏内指定角色已验收的长期记忆")
    p.add_argument("game")
    p.add_argument("role")
    p.add_argument("--limit", type=int)
    p = add("forget", "从角色记忆中移除指定记录，保留交接历史")
    p.add_argument("game")
    p.add_argument("role")
    p.add_argument("entry")
    p = add("messages", "查看本轮消息，按任务筛选收发记录", True)
    p.add_argument("--task", default="@manager")
    p = add("send", "向同轮的任务或 @manager 发送消息", True)
    p.add_argument("--from", dest="sender", default="@manager")
    p.add_argument("--to", required=True)
    p.add_argument("--lease", help="以任务身份发信必须提供当前凭据")
    p.add_argument("--kind", choices=journal.KINDS, default="info")
    p.add_argument("--reply-to")
    p.add_argument("--text", required=True)
    p = add("handoffs", "查看所有交接尝试及实际交付结果", True)
    p.add_argument("--task")
    add("integrate", "重新检查候选分支并尝试合入本地 develop", True)
    for cmd in ("create", "demo"):
        p = add(cmd, "创建游戏研发流程" if cmd == "create" else "一键运行离线示例")
        if cmd == "create":
            p.add_argument("workflow")
            p.add_argument("game")
            p.add_argument("brief")
        else:
            p.add_argument("--game")
        p.add_argument("--workspace", choices=["copy", "git"])
    p = add("status", "查看项目列表或指定任务详情")
    p.add_argument("run", nargs="?")
    p.add_argument("--json", action="store_true")
    p = add("run", "并行执行到需要决策、阻塞或结束", True)
    p.add_argument("--wait", action="store_true", help="等待网页或 CLI 审批并继续派发")
    p.add_argument("--worker", nargs=argparse.REMAINDER, help="本地 JSON Worker 的命令与参数")
    p = add("claim", "领取一个就绪任务并输出 JSON 任务包", True)
    p.add_argument("--task")
    p.add_argument("--agent", required=True)
    add("packet", "重新读取执行中的任务包", True, True)
    p = add("finish", "提交交付结果", True, True)
    p.add_argument("--lease", required=True)
    p.add_argument("--status", default="done", choices=["done", "failed", "blocked", "decision", "rework"])
    p.add_argument("--summary", required=True)
    p.add_argument("--target", help="需要返工的上游任务 ID")
    p.add_argument("--verdict", choices=sorted(set(handoff.VERDICTS.values())))
    for key, label in handoff.FIELDS.items():
        p.add_argument("--" + key.replace("_", "-"), action="append", help=f"{label}，可重复")
    for name, title in ACTIONS.items():
        p = add(name, title, True, name not in ("pause", "resume", "cancel"))
        if name not in ("pause", "resume"):
            p.add_argument("--note", default="", required=name in ("reject", "recover", "unblock", "redo", "cancel", "note"))
    add("report", "输出本轮 Markdown 报告", True)
    p = add("serve", "启动本机管理界面")
    p.add_argument("--port", type=int, default=8765)
    return cli


def show(run, detail=True):
    done = sum(t["status"] == "done" for t in run["tasks"])
    print(f"{run['id']}  {run['workflow']}  {run['status']}  {done}/{len(run['tasks'])}  games/{run['game']}/")
    if detail:
        if info := run.get("git"):
            print(f"  {info['branch']} @ {info['head'][:12]} → develop  {info['status']}")
            for check in info.get("checks", []):
                print(f"  {'✓' if check['ok'] else '×'} {check['name']}  {check['summary']}")
            if info.get("reason"):
                print("  阻塞原因", info["reason"])
            if info.get("develop_commit"):
                print(f"  develop @ {info['develop_commit']}  合入 main 前须另行确认")
        for task in run["tasks"]:
            print(f"  {task['status']:9} {task['id']:15} {task['role']:10} {task['title']}")
            if task.get("branch"):
                print(f"    {task['branch']}  {task.get('commit', '')[:12]}")
            if task["summary"] and task["status"] != "done":
                print("   ", task["summary"])


def main():
    args = parser().parse_args()
    cmd = args.command
    engine = Engine()
    if cmd == "verify":
        print(f"✓ {len(engine.team)} 个角色及其权限范围")
        for name, flow in engine.flows.items():
            print(f"✓ {name:12} {len(flow['stages'])} 阶段  {flow['name']}")
    elif cmd in ("guard-main", "main-plan"):
        from . import main_guard
        if cmd == "guard-main":
            main_guard.install(engine.root)
            print("已安装本地 main 引用和推送保护，仅对当前仓库及其 worktree 生效。")
        else:
            print(main_guard.plan(engine.root))
    elif cmd == "workflows":
        output(list(engine.flows.values()))
    elif cmd == "team":
        if args.role and args.role not in engine.team:
            raise Error("角色不存在")
        output(engine.team[args.role] if args.role else engine.team)
    elif cmd == "memory":
        output(engine.memory(args.game, args.role, limit=args.limit))
    elif cmd == "forget":
        engine.forget(args.game, args.role, args.entry)
        print("已从该角色后续任务的记忆中移除，交接历史保留。")
    elif cmd == "messages":
        output(journal.messages(engine.get(args.run), args.task))
    elif cmd == "send":
        output(engine.send(args.run, args.to, args.kind, args.text, sender=args.sender,
                           lease=args.lease, reply_to=args.reply_to))
    elif cmd == "handoffs":
        output([r for r in engine.get(args.run).get("handoffs", [])
                if not args.task or r["task"] == args.task])
    elif cmd == "serve":
        from .server import serve
        serve(engine, args.port)
    elif cmd == "create":
        show(engine.create(args.workflow, args.game, args.brief, args.workspace))
    elif cmd == "integrate":
        result = engine.integrate(args.run)
        show(result)
        return 0 if result["status"] == "done" else 2
    elif cmd == "demo":
        run = demo(engine, args.game, args.workspace)
        result = run_workers(engine, run["id"])
        show(result)
        return 0 if result["status"] == "done" else 1
    elif cmd == "status":
        runs = [public(engine.get(args.run))] if args.run else [public(r) for r in engine.runs()]
        if args.json:
            output(runs[0] if args.run else runs)
        else:
            for run in runs:
                show(run, bool(args.run))
            if not runs:
                print("还没有运行记录。使用 ./agent demo 体验完整流程。")
    elif cmd == "run":
        result = run_workers(engine, args.run, args.worker, args.wait)
        show(result)
        return 0 if result["status"] == "done" else 2
    elif cmd == "claim":
        packet = engine.claim(args.run, args.agent, args.task)
        if not packet:
            raise Error("没有可领取的任务，请检查暂停、依赖、审批或并发上限")
        output(packet)
    elif cmd == "packet":
        output(engine.packet(args.run, args.task))
    elif cmd == "finish":
        result = dict(status=args.status, summary=args.summary)
        for key in (*handoff.FIELDS, "verdict"):
            if getattr(args, key):
                result[key] = getattr(args, key)
        if args.target:
            result["target"] = args.target
        run = engine.finish(args.run, args.task, args.lease, result)
        show(run)
        if run.get("git", {}).get("status") == "blocked":
            return 2
        if args.status == "done" and next(t for t in run["tasks"] if t["id"] == args.task)["status"] != "done":
            return 2
    elif cmd in ACTIONS:
        show(engine.action(args.run, cmd, getattr(args, "task", None), getattr(args, "note", "")))
    elif cmd == "report":
        print(report(engine.get(args.run)), end="")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"错误：{exc}")
    except KeyboardInterrupt:
        sys.exit(130)
