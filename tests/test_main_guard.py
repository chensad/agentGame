"""Try real local ref updates and pushes in throwaway repositories."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentgame.git_tasks import git
from agentgame.main_guard import install, plan
from agentgame.spec import Error


@unittest.skipUnless(shutil.which("git"), "Git 不可用")
class MainGuard(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.local = self.root / "local"
        self.remote = self.root / "remote"
        git(self.root, "init", "--bare", "-q", "-b", "main", str(self.remote))
        git(self.root, "init", "-q", "-b", "main", str(self.local))
        git(self.local, "config", "user.name", "Test")
        git(self.local, "config", "user.email", "test@example.invalid")
        git(self.local, "remote", "add", "origin", str(self.remote))
        self.main = self.commit("baseline")
        git(self.local, "push", "-q", "origin", "main")
        git(self.local, "switch", "-qc", "develop")
        self.tip = self.commit("work")

    def commit(self, summary):
        git(self.local, "commit", "-q", "--allow-empty", "-m", summary)
        return git(self.local, "rev-parse", "HEAD")

    def test_blocks_unapproved_fast_forward_and_push(self):
        install(self.local)
        install(self.local)
        self.assertIn(self.tip, plan(self.local))
        git(self.local, "push", "origin", "develop")
        git(self.local, "switch", "main")
        with self.assertRaisesRegex(Error, "requires separate approval"):
            git(self.local, "merge", "--ff-only", "develop")
        with self.assertRaisesRegex(Error, "requires separate approval"):
            git(self.local, "push", "origin", "develop:main")
        self.assertEqual(git(self.local, "rev-parse", "main"), self.main)
        self.assertEqual(git(self.remote, "rev-parse", "main"), self.main)
        self.assertEqual(git(self.remote, "rev-parse", "develop"), self.tip)

    def test_only_exact_pair_can_pass(self):
        install(self.local)
        old = self.tip
        tip = self.commit("amended scope")
        git(self.local, "switch", "main")
        with patch.dict(os.environ, AGENTGAME_MAIN_APPROVAL=f"{self.main}:{old}"):
            for candidate in (old, tip):
                with self.assertRaises(Error):
                    git(self.local, "update-ref", "refs/heads/main", candidate, self.main)
        with patch.dict(os.environ, AGENTGAME_MAIN_APPROVAL=f"{self.main}:{tip}"):
            git(self.local, "merge", "--ff-only", "develop")
            git(self.local, "push", "origin", "main")
        self.assertEqual(git(self.remote, "rev-parse", "main"), tip)

    def test_existing_hooks_preserved(self):
        path = self.local / ".git/hooks/pre-push"
        path.write_text("original")
        with self.assertRaisesRegex(Error, "现有钩子"):
            install(self.local)
        self.assertEqual(path.read_text(), "original")
        self.assertFalse((path.parent / "reference-transaction").exists())
        git(self.local, "config", "core.hooksPath", ".custom")
        with self.assertRaisesRegex(Error, "自定义"):
            install(self.local)
