import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentgame.engine import Engine, find, public
from agentgame.runner import demo, run_workers
from agentgame.spec import ROOT, Error, check_workflow, validate


class Suite(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        shutil.copytree(ROOT / ".agent", self.root / ".agent",
                        ignore=shutil.ignore_patterns("workspaces", "memory", "*.lock"))
        shutil.copytree(ROOT / "examples", self.root / "examples")
        self.engine = Engine(self.root)

    def start(self, name="demo", game="test"):
        self.run_id = self.engine.create(name, game, "测试工作流")["id"]
        return self.run_id

    def claim(self, task=None, actor=None):
        return self.engine.claim(self.run_id, actor, task)

    def finish(self, packet, status="done", text="已执行测试", **kwargs):
        task = packet["task"]
        if status == "done":
            kwargs["verification"] = ["fixture " + c for c in task["criteria"]]
            if task["role"] in ("reviewer", "tester"):
                kwargs["verdict"] = "APPROVED"
        return self.engine.finish(self.run_id, task["id"], task["lease"],
                                  dict(status=status, summary=text, **kwargs))

    def complete(self, task=None, actor=None):
        p = self.claim(task, actor)
        for name in p["task"]["deliverables"]:
            path = Path(p["workspace"]) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("交付 " + name)
        return self.finish(p)

    def test_workflow_errors(self):
        spec = self.engine.flows["demo"]
        for field, value in [("needs", ["logic"]), ("needs", ["other"]),
                             ("writes", ["../a"]), ("writes", ["/root"]), ("writes", ["game.js"])]:
            flow = copy.deepcopy(spec)
            del flow["id"]
            flow["stages"][0][field] = value
            with self.assertRaises(Error):
                check_workflow(flow, self.root)
        flow = copy.deepcopy(spec)
        del flow["id"]
        flow["stages"][1]["writes"].append("index.html")
        with self.assertRaisesRegex(Error, "并行写入冲突"):
            check_workflow(flow, self.root)
        for invalid in ["../tmp", "/root", "中文", "a/", ".git"]:
            with self.assertRaises(Error):
                self.start(game=invalid)
        with self.assertRaises(Error):
            validate({"status": "rework", "summary": "问题"}, "result")

    def test_all_game_flows_reachable(self):
        for flow in ("feature", "bugfix", "new-game", "refactor", "release"):
            run = self.engine.get(self.start(flow, game=flow))
            for _ in run["tasks"]:
                if run["status"] == "approval":
                    stage = next(t for t in run["tasks"] if t["status"] == "approval")
                    self.engine.action(self.run_id, "approve", stage["id"])
                run = self.complete()
            self.assertEqual(run["status"], "done", flow)

    def test_gate_and_rejection(self):
        rid = self.start("new-game")
        self.assertEqual(self.complete()["status"], "approval")
        self.assertIsNone(self.claim())
        with self.assertRaises(Error):
            self.claim("architecture")
        with self.assertRaises(Error):
            self.engine.action(rid, "approve", "gameplay")
        self.engine.action(rid, "reject", "architecture", "请调整方向")
        with self.assertRaises(Error):
            self.engine.action(rid, "approve", "architecture")
        self.engine.action(rid, "unblock", "architecture", "范围已调整")
        self.assertIsNone(self.claim())
        self.engine.action(rid, "approve", "architecture", "同意")
        p = self.claim()
        self.assertIn("同意", p["notes"][-1]["message"])
        self.assertEqual(self.finish(p, "decision", "能否更换引擎？")["status"], "approval")
        self.assertIsNone(self.claim())
        self.engine.action(rid, "redo", "design", "改设计")
        self.assertEqual(self.complete()["status"], "approval")

    def test_parallel_claim_pause_restart(self):
        rid = self.start()
        self.complete()
        with ThreadPoolExecutor(max_workers=4) as pool:
            claimed = [p for p in pool.map(lambda _: self.claim(), range(4)) if p]
        self.assertEqual({p["task"]["id"] for p in claimed}, {"logic", "scene"})
        self.assertNotEqual(claimed[0]["workspace"], claimed[1]["workspace"])
        self.engine.action(rid, "pause")
        self.engine = Engine(self.root)
        self.assertEqual(self.engine.get(rid)["status"], "paused")
        self.assertIsNone(self.claim())
        self.assertNotIn("lease", json.dumps(public(self.engine.get(rid))))
        self.engine.action(rid, "resume")
        p = self.engine.packet(rid, "logic")
        self.engine.action(rid, "recover", "logic", "进程中断")
        self.assertTrue(Path(p["workspace"]).is_dir())
        with self.assertRaisesRegex(Error, "凭据"):
            self.finish(p)
        self.assertNotEqual(self.claim()["task"]["lease"], p["task"]["lease"])

    def test_rework_revokes_stale_results_only(self):
        self.start()
        self.complete()
        self.complete("logic", actor="coder")
        self.complete("scene")
        with self.assertRaisesRegex(Error, "独立"):
            self.claim("qa", actor="coder")
        review, qa = self.claim("review"), self.claim("qa")
        self.finish(qa, "rework", "碰撞错误", target="logic")
        self.complete("logic")
        run = self.finish(review)
        self.assertEqual(find(run, "review")["status"], "ready")
        self.assertEqual(find(run, "qa")["status"], "ready")
        self.assertEqual(find(run, "scene")["status"], "done")
        self.assertEqual(find(run, "delivery")["status"], "waiting")

    def test_scope_retry_and_merge_conflict(self):
        rid = self.start()
        p = self.claim()
        (Path(p["workspace"]) / "oops.txt").write_text("越权")
        self.assertIn("超出", find(self.finish(p), "brief")["summary"])
        self.assertFalse((self.root / "games/test/oops.txt").exists())
        self.assertIn("缺失", find(self.finish(self.claim()), "brief")["summary"])
        p = self.claim()
        for base in [Path(p["workspace"]), self.root / "games/test"]:
            (base / "docs").mkdir()
            (base / "docs/brief.md").write_text(str(base))
        result = self.finish(p)
        self.assertEqual(result["status"], "failed")
        self.assertIn("冲突", find(result, "brief")["summary"])
        self.assertEqual((self.root / "games/test/docs/brief.md").read_text(), str(self.root / "games/test"))
        self.engine.action(rid, "retry", "brief")
        self.complete()
        p = self.claim("logic")
        (Path(p["workspace"]) / "docs/brief.md").unlink()
        self.assertIn("删除", find(self.finish(p), "logic")["summary"])

    def test_parallel_limit_and_busy_game(self):
        run_ids = [self.start(game=game) for game in ("one", "two", "three", "four")]
        for rid in run_ids[:3]:
            self.assertTrue(self.engine.claim(rid))
        self.assertIsNone(self.claim())
        with self.assertRaisesRegex(Error, "未完成"):
            self.start("feature", game="one")

    def test_portable_handoff(self):
        rid = self.start("new-game")
        self.complete()
        target = self.root / "migrated"
        for name in (".agent", "tasks", "games"):
            shutil.copytree(self.root / name, target / name, ignore=shutil.ignore_patterns("workspaces"))
        new_host = Engine(target)
        self.assertEqual(new_host.get(rid)["status"], "approval")
        new_host.action(rid, "approve", "architecture")
        packet = new_host.claim(rid)
        self.assertEqual(packet["upstream"][0]["id"], "design")
        self.assertTrue(Path(packet["workspace"]).is_relative_to(target))
        self.assertTrue((Path(packet["workspace"]) / "docs/design.md").is_file())

    def test_invalid_worker_bounded(self):
        rid = self.start()
        result = run_workers(self.engine, rid, [sys.executable, "-c", "print('invalid')"])
        self.assertEqual(result["status"], "failed")
        self.assertEqual(find(result, "brief")["attempts"], 3)

    def test_demo(self):
        rid = demo(self.engine)["id"]
        result = run_workers(self.engine, rid)
        self.assertEqual(result["status"], "done")
        self.assertTrue(result["playable"])
        self.assertIn("交付", (self.root / f"reports/{rid}.md").read_text())
        self.assertIn("canvas", (self.root / "games" / result["game"] / "index.html").read_text())

    @unittest.skipUnless(shutil.which("git"), "Git 不可用")
    def test_git_worktree(self):
        def git(*args):
            return subprocess.check_output(["git", *args], cwd=self.root, text=True)
        git("init", "-q", "-b", "develop")
        git("config", "user.name", "Test")
        git("config", "user.email", "test@example.invalid")
        git("commit", "-q", "--allow-empty", "-m", "test baseline")
        rid = demo(self.engine, mode="git")["id"]
        self.assertEqual(run_workers(self.engine, rid)["status"], "done")
        self.assertEqual(len(git("worktree", "list").splitlines()), 1)
