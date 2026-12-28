"""Bounded parallel runner for explicitly selected local worker programs."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from .spec import Error, validate
from .journal import sensitive

DEMO_BRIEF = "星湾拾光 · 45 秒飞船拾星挑战，支持键盘和触控。内置离线脚本演示。"


def demo(engine, game=None, mode=None):
    return engine.create("demo", game or "starbay-" + secrets.token_hex(3), DEMO_BRIEF, mode)


def execute(command, packet, timeout):
    try:
        result = subprocess.run(command, cwd=packet["workspace"], encoding="utf8",
                                input=json.dumps(packet, ensure_ascii=False), capture_output=True,
                                timeout=timeout, env={**os.environ, "PYTHONUTF8": "1",
                                                      "PYTHONDONTWRITEBYTECODE": "1"})
        if result.returncode:
            raise Error(f"工作进程退出码 {result.returncode}，请检查本地程序")
        reply = json.loads(result.stdout)
        validate(reply, "result")
        return reply
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        detail = "返回内容含敏感字段，请检查本地日志" if sensitive(str(exc)) else str(exc)[:800]
        return {"status": "failed", "summary": f"Worker 执行失败：{detail}"}


def run_workers(engine, run_id, command=None, keep_waiting=False):
    if not command:
        if engine.get(run_id)["workflow"] != "demo":
            raise Error("请通过聊天接管，或在命令末尾用 --worker 指定可信的本地程序")
        command = [sys.executable, str(engine.root / "examples/demo_worker.py")]
    capacity = engine.cfg["max_parallel"]
    futures = {}
    with ThreadPoolExecutor(max_workers=capacity) as pool:
        while True:
            while len(futures) < capacity:
                packet = engine.claim(run_id)
                if not packet:
                    break
                future = pool.submit(execute, command, packet, engine.cfg["timeout_seconds"])
                futures[future] = packet["task"]
            if not futures:
                state = engine.get(run_id)
                if not keep_waiting or state["status"] in ("done", "cancelled"):
                    return state
                time.sleep(1)
                continue
            completed, _ = wait(futures, return_when=FIRST_COMPLETED)
            for future in completed:
                task = futures.pop(future)
                args = (run_id, task["id"], task["lease"])
                try:
                    engine.finish(*args, future.result())
                except Error as exc:
                    if not any(t.get("lease") == task["lease"] for t in engine.get(run_id)["tasks"]):
                        continue  # A manual recovery revoked this worker's lease.
                    detail = "请检查本地记录" if sensitive(str(exc)) else str(exc)[:800]
                    engine.finish(*args, {"status": "failed", "summary": f"结果无效：{detail}"})
