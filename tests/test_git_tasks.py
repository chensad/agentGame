"""Exercise Git isolation without touching the enclosing repository or a remote."""
import shutil
import tempfile
import unittest
from pathlib import Path

from agentgame import git_tasks, storage
from agentgame.git_tasks import git
from agentgame.spec import Error


@unittest.skipUnless(shutil.which("git"), "Git 不可用")
class GitTasks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name).resolve()
        self.run_data = dict(id="flight-v1", game="flight", workspace="git", workflow="feature")
        git(root, "init", "-q", "-b", "main")
        git(root, "config", "user.name", "Test")
        git(root, "config", "user.email", "test@example.invalid")
        (root / ".gitignore").write_text(".agent/workspaces/\n.env\n")
        git(root, "add", ".gitignore")
        git(root, "commit", "-q", "-m", "base")
        self.base = git(root, "rev-parse", "HEAD")
        git(root, "branch", "develop")

    def claim(self, task_id, name="brief.md", attempt=1):
        task = dict(id=task_id, title="计划", agent=task_id, attempts=attempt,
                    lease=f"job-{task_id}-{attempt}", writes=[name], deliverables=[name])
        path = storage.prepare(self.root, self.run_data, task)
        return task, path / name

    def finish(self, task):
        result = storage.integrate(self.root, self.run_data, task)
        storage.cleanup(self.root, self.run_data, task)
        return result

    def test_parallel_isolated_commits_and_merges(self):
        run = self.run_data
        git_tasks.start(self.root, run)
        first, f = self.claim("design")
        other, g = self.claim("art", "画面 文档.md")
        self.assertNotEqual(first["branch"], other["branch"])
        self.assertEqual(first["branch"], "agent/flight-v1/design-1")
        self.assertEqual(first["base_commit"], other["base_commit"])
        self.assertEqual(git(f.parent, "branch", "--show-current"), first["branch"])
        f.write_text("draft\n", encoding="utf8")
        g.write_text("images\n", encoding="utf8")
        self.assertEqual(self.finish(first), [f.name])
        previous = run["git"]["head"]
        self.assertEqual(self.finish(other), [g.name])
        self.assertEqual(git_tasks.read_markdown(self.root, run, f.name), "draft\n")
        self.assertEqual(git_tasks.read_markdown(self.root, run, g.name), "images\n")
        self.assertEqual(git(self.root, "rev-parse", other["branch"]), other["commit"])
        self.assertEqual(git(self.root, "rev-parse", run["git"]["branch"]), run["git"]["head"])
        self.assertEqual(git(self.root, "show", "-s", "--format=%P", run["git"]["branch"]),
                         f"{previous} {other['commit']}")
        self.assertEqual(git(self.root, "rev-parse", "develop"), self.base)
        self.assertEqual(git(self.root, "rev-parse", "main"), self.base)
        self.assertEqual(git(self.root, "branch", "--show-current"), "main")
        self.assertFalse((self.root / "games/flight").exists())
        self.assertEqual(len(git(self.root, "worktree", "list").splitlines()), 1)

    def test_uncommitted_game_refused(self):
        game = self.root / "games/flight"
        game.mkdir(parents=True)
        f = game / "brief.md"
        f.write_text("original")
        with self.assertRaisesRegex(Error, "未跟踪"):
            git_tasks.start(self.root, self.run_data)
        git(self.root, "add", "games")
        with self.assertRaisesRegex(Error, "未提交"):
            git_tasks.start(self.root, self.run_data)
        self.assertEqual(git(self.root, "branch", "--list", "integration/*"), "")
        self.assertEqual(f.read_text(), "original")

    def test_conflict_does_not_advance_candidate(self):
        run = self.run_data
        git_tasks.start(self.root, run)
        first, f = self.claim("design")
        second, g = self.claim("art")
        f.write_text("A\n")
        g.write_text("B\n")
        self.finish(first)
        reviewed = run["git"]["head"]
        with self.assertRaisesRegex(Error, "合入冲突"):
            self.finish(second)
        self.assertEqual(git(self.root, "rev-parse", run["git"]["branch"]), reviewed)
        self.assertEqual(g.read_text(), "B\n")
        retry, new = self.claim("art", attempt=2)
        self.assertNotEqual(retry["branch"], second["branch"])
        self.assertEqual(new.read_text(), "A\n")

    def test_rejects_prestaged_outside_game_and_untracked_file(self):
        git_tasks.start(self.root, self.run_data)
        for i, stage in enumerate((True, False), 1):
            with self.subTest(stage=stage):
                task, f = self.claim("design", attempt=i)
                f.write_text("valid")
                checkout = f.parents[2]
                (checkout / "outside").write_text("forbidden")
                if stage:
                    git(checkout, "add", "outside")
                with self.assertRaisesRegex(Error, "越权"):
                    self.finish(task)
                self.assertEqual(git(self.root, "rev-parse", task["branch"]), self.base)
                self.assertTrue(f.exists())

    def test_checks_whitespace_and_drift(self):
        git_tasks.start(self.root, self.run_data)
        task, f = self.claim("design")
        f.write_text("trailing space \n")
        with self.assertRaisesRegex(Error, "diff"):
            self.finish(task)
        f.write_text("ok\n")
        git(f.parent, "commit", "-q", "--allow-empty", "-m", "rogue")
        with self.assertRaisesRegex(Error, "HEAD"):
            self.finish(task)
        retry, new = self.claim("design", attempt=2)
        new.write_text("good\n")
        git(new.parent, "switch", "-q", "-c", "unexpected")
        with self.assertRaisesRegex(Error, "分支"):
            self.finish(retry)
        self.assertEqual(git(self.root, "rev-parse", self.run_data["git"]["branch"]), self.base)
