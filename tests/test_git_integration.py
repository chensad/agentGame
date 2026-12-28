"""End-to-end Git workflow checks in disposable repositories, without remotes."""
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from agentgame.engine import Engine, find
from agentgame.git_tasks import git
from agentgame.runner import demo, execute, run_workers
from agentgame.spec import ROOT, Error


@unittest.skipUnless(shutil.which("git"), "Git 不可用")
class GitIntegration(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        shutil.copytree(ROOT / ".agent", self.root / ".agent",
                        ignore=shutil.ignore_patterns("workspaces", "memory", "*.lock"))
        shutil.copytree(ROOT / "examples", self.root / "examples")
        shutil.copy2(ROOT / ".gitignore", self.root)
        git(self.root, "init", "-q", "-b", "main")
        git(self.root, "config", "user.name", "Test")
        git(self.root, "config", "user.email", "test@example.invalid")
        git(self.root, "add", ".agent", ".gitignore", "examples")
        git(self.root, "commit", "-q", "-m", "base")
        self.base = self.revision("main")
        git(self.root, "switch", "-q", "-c", "develop")
        self.engine = Engine(self.root)
        self.rid = demo(self.engine, "orbit")["id"]
        self.worker = [sys.executable, str(self.root / "examples/demo_worker.py")]

    def revision(self, branch):
        return git(self.root, "rev-parse", f"refs/heads/{branch}")

    def tearDown(self):
        self.assertEqual(self.revision("main"), self.base)
        self.assertEqual(git(self.root, "remote"), "")

    def finish(self, packet, result=None):
        task = packet["task"]
        if result is None:
            result = execute(self.worker, packet, 15)
            self.assertEqual(result["status"], "done", result)
        return self.engine.finish(self.rid, task["id"], task["lease"], result)

    def prepare_delivery(self):
        for task in ("brief", "logic", "scene", "qa", "review"):
            self.finish(self.engine.claim(self.rid, task_id=task))
        self.assertEqual(self.revision("develop"), self.base)
        self.assertFalse((self.root / "games/orbit").exists())
        return self.engine.claim(self.rid, task_id="delivery")

    def assert_integrated(self, run):
        self.assertEqual(run["status"], "done", run["git"])
        self.assertEqual(run["git"]["status"], "integrated")
        self.assertTrue(run["git"]["checks"])
        self.assertTrue(all(item["ok"] for item in run["git"]["checks"]))
        self.assertEqual(run["git"]["develop_commit"], self.revision("develop"))
        self.assertNotEqual(self.revision("develop"), self.base)
        self.assertTrue((self.root / "games/orbit/index.html").is_file())
        self.assertEqual(run["memory_status"], "saved")
        for job in run["tasks"]:
            record = job["handoff"]
            self.assertEqual(record["branch"], job["branch"])
            self.assertEqual(record["commit"], job["commit"])
            self.assertEqual(self.engine.memory(run["game"], job["role"])[0]["commit"], job["commit"])

    def test_parallel_commits_rework_and_independent_review(self):
        self.finish(self.engine.claim(self.rid))
        with ThreadPoolExecutor(max_workers=2) as pool:
            logic, scene = list(pool.map(lambda name: self.engine.claim(self.rid, name, name),
                                         ("logic", "scene")))
            self.assertNotEqual(logic["workspace"], scene["workspace"])
            self.assertEqual(logic["task"]["base_commit"], scene["task"]["base_commit"])
            for p in (logic, scene):
                self.assertEqual(git(p["workspace"], "branch", "--show-current"), p["task"]["branch"])
            list(pool.map(self.finish, (logic, scene)))
        with self.assertRaises(Error):
            self.engine.claim(self.rid, "logic", "review")
        qa = self.engine.claim(self.rid, "tester", "qa")
        review = self.engine.claim(self.rid, "reviewer", "review")
        self.finish(qa, dict(status="rework", target="logic", summary="重新验证碰撞"))
        self.finish(review, dict(status="done", summary="旧审查必须作废"))
        self.assertEqual(self.revision("develop"), self.base)
        run = run_workers(self.engine, self.rid)
        self.assert_integrated(run)
        self.assertNotEqual(find(run, "logic")["branch"], logic["task"]["branch"])
        self.assertEqual(find(run, "scene")["attempts"], 1)
        for task in ("logic", "qa", "review"):
            self.assertEqual(find(run, task)["attempts"], 2)
        for task in run["tasks"]:
            self.assertEqual(self.revision(task["branch"]), task["commit"])
            git(self.root, "merge-base", "--is-ancestor", task["commit"], "develop")
        self.assertEqual(len(git(self.root, "worktree", "list").splitlines()), 1)

    def test_failed_external_check_blocks_until_retry(self):
        flag = self.root / "ready"
        command = ["{python}", "-c",
                   "from pathlib import Path; import sys; "
                   "assert Path('index.html').is_file(); sys.exit(not Path(sys.argv[1]).exists())",
                   str(flag)]
        self.engine.cfg["game_checks"] = {"orbit": [command]}
        failed = run_workers(self.engine, self.rid)
        self.assertEqual(failed["git"]["status"], "blocked")
        self.assertFalse(failed["git"]["checks"][-1]["ok"])
        self.assertEqual(self.engine.memory("orbit", "tester"), [])
        self.assertEqual(self.revision("develop"), self.base)
        self.assertFalse((self.root / "games/orbit").exists())
        flag.touch()
        self.assert_integrated(self.engine.action(self.rid, "integrate"))

    def test_mismatched_review_evidence_blocks_and_requires_fresh_report(self):
        delivery = self.prepare_delivery()
        snapshot = self.root / "tasks" / self.rid / "artifacts/reports/review.md"
        snapshot.write_text("unrelated approval")
        run = self.finish(delivery)
        self.assertEqual(run["git"]["status"], "blocked")
        self.assertEqual(self.revision("develop"), self.base)
        self.engine.action(self.rid, "redo", "review", "重新执行独立审查")
        review = self.engine.claim(self.rid, task_id="review")
        run = self.finish(review, dict(status="done", summary="旧文件不能代替本次审查",
                                       verdict="APPROVED", verification=["旧报告"]))
        self.assertNotEqual(find(run, "review")["status"], "done")
        self.assert_integrated(run_workers(self.engine, self.rid))

    def test_resume_after_last_task_allows_integration_retry(self):
        delivery = self.prepare_delivery()
        self.engine.action(self.rid, "pause")
        self.assertEqual(self.finish(delivery)["status"], "paused")
        self.assertEqual(self.revision("develop"), self.base)
        pending = self.engine.action(self.rid, "resume")
        self.assertEqual(pending["git"]["status"], "blocked")
        self.assert_integrated(self.engine.action(self.rid, "integrate"))

    def test_other_game_on_same_base_preserves_both_deliveries(self):
        other = demo(self.engine, "nova")["id"]
        self.assert_integrated(run_workers(self.engine, self.rid))
        first = self.revision("develop")
        run = run_workers(self.engine, other)
        self.assert_integrated(run)
        self.assertEqual(run["git"]["base"], self.base)
        self.assertTrue((self.root / "games/nova/index.html").is_file())
        self.assertEqual(git(self.root, "show", "-s", "--format=%P", "develop"),
                         f"{first} {run['git']['head']}")

    def test_intervening_same_game_change_cannot_escape_review(self):
        delivery = self.prepare_delivery()
        file = self.root / "games/orbit/new-code.js"
        file.parent.mkdir(parents=True)
        file.write_text("const pending = 1;\n")
        git(self.root, "add", "games/orbit/new-code.js")
        git(self.root, "commit", "-q", "-m", "other change to orbit")
        previous = self.revision("develop")
        run = self.finish(delivery)
        self.assertEqual(run["git"]["status"], "blocked")
        self.assertEqual(self.revision("develop"), previous)
        self.assertEqual(file.read_text(), "const pending = 1;\n")

    def test_switch_to_main_before_finish_never_promotes(self):
        delivery = self.prepare_delivery()
        git(self.root, "switch", "-q", "main")
        run = self.finish(delivery)
        self.assertEqual(run["git"]["status"], "blocked")
        self.assertEqual(self.revision("develop"), self.base)
        self.assertEqual(git(self.root, "branch", "--show-current"), "main")
        git(self.root, "switch", "-q", "develop")
        self.assert_integrated(self.engine.integrate(self.rid))

    def test_stage_approval_only_releases_next_worktree(self):
        self.rid = self.engine.create("new-game", "moon", "首个可玩版本")["id"]
        p = self.engine.claim(self.rid, task_id="design")
        design = Path(p["workspace"]) / "docs/design.md"
        design.parent.mkdir()
        design.write_text("# Moon\n")
        pending = self.finish(p, dict(status="done", summary="设计待审批",
                                              verification=list(p["task"]["criteria"])))
        self.assertEqual(pending["status"], "approval")
        self.assertIsNone(self.engine.claim(self.rid))
        self.engine.action(self.rid, "approve", "architecture", "同意设计")
        next_job = self.engine.claim(self.rid, task_id="architecture")
        self.assertEqual((Path(next_job["workspace"]) / "docs/design.md").read_text(), "# Moon\n")
        self.assertNotEqual(next_job["task"]["branch"], p["task"]["branch"])
        self.assertEqual(self.revision("develop"), self.base)
        self.assertFalse((self.root / "games/moon").exists())
