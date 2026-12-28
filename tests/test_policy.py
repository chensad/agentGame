"""Check policy separately from workflow and Worker schemas."""
import copy
import shutil
import tempfile
import unittest
from pathlib import Path

import yaml

from agentgame.policy import check_result, check_task, load_team
from agentgame.spec import ROOT, Error, workflows


class TeamPolicy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.team = load_team(ROOT)

    def test_builtin_workflows_fit_role_ceilings(self):
        stages = [stage for flow in workflows().values() for stage in flow["stages"]]
        self.assertEqual({s["role"] for s in stages}, set(self.team))
        for task in stages:
            with self.subTest(role=task["role"], name=task["title"]):
                check_task(self.team, task)
                check_result(self.team, dict(task, status="running", agent="worker"),
                             dict(status="done", summary="验证权限"))

    def test_grants_can_narrow_but_not_expand(self):
        for role, scope, path in (
                ("developer", "src/player/", "src/player/input.js"),
                ("artist", "assets/ui/", "assets/ui/menu.png"),
                ("designer", "config/balance/", "config/balance/tiers.csv"),
                ("architect", "docs/interfaces.md", "docs/interfaces.md"),
                ("tester", "tests/qa/", "tests/qa/replay.js"),
                ("tester", "reports/evidence/", "reports/evidence/session.log"),
                ("reviewer", "reports/review.md", "reports/review.md")):
            with self.subTest(role=role, scope=scope):
                check_task(self.team, dict(role=role, writes=[scope], deliverables=[path]))
        with self.assertRaises(Error):
            check_task(self.team, dict(role="developer", writes=["src/player/"],
                                       deliverables=["src/enemy.js"]))

    def test_reject_invalid_scope_and_out_of_role_paths(self):
        for role, path in (
                ("designer", "src/"), ("designer", "config/"), ("artist", "game.js"),
                ("reviewer", "reports/"), ("reviewer", "reports/review.md/"),
                ("reviewer", "reports/review.md.bak"), ("manager", "src/main.js"),
                ("tester", "tests/"), ("tester", "reports/review.md"), ("tester", "src/main.js"),
                ("developer", "src"), ("developer", "src2/"), ("developer", "src/../config/"),
                ("developer", "src/.git/config"), ("developer", "src//"), ("developer", "src/./x"),
                ("developer", "src/..\\config"), ("developer", "/src/"), ("developer", "src/*"),
                ("developer", "src/.agent/team.yaml"), ("unknown", "src/")):
            with self.subTest(role=role, path=path), self.assertRaises(Error):
                check_task(self.team, dict(role=role, writes=[path], deliverables=[]))
        for task in (None, {}, dict(role="developer", writes=None, deliverables=[]),
                     dict(role="developer", writes=["src/"], deliverables=["src/"]),
                     dict(role="developer", writes=["src/"], deliverables=["src/../x"])):
            with self.subTest(task=task), self.assertRaises(Error):
                check_task(self.team, task)

    def test_rework_is_role_controlled(self):
        result = dict(status="rework", target="design", summary="需求冲突")
        for role in self.team:
            task = dict(role=role, writes=[], deliverables=[])
            if role in {"manager", "architect", "tester", "reviewer"}:
                check_result(self.team, task, result)
            else:
                with self.assertRaisesRegex(Error, "无权"):
                    check_result(self.team, task, result)
            for status in ("blocked", "decision", "failed"):
                check_result(self.team, task, dict(status=status, summary="需要协助"))
            with self.assertRaises(Error):
                check_result(self.team, task, dict(status="approve"))

    def test_invalid_team_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / ".agent/roles", root / ".agent/roles")
            path = root / ".agent/team.yaml"
            content = (ROOT / ".agent/team.yaml").read_text(encoding="utf8")
            for invalid in ("{}\n", content + "version: 1\n", content.replace("version: 1", "version: 2"),
                            content.replace("  developer:", "  unknown:"),
                            content.replace("docs/release.md", "../outside"),
                            content.replace("may_rework: true", "may_rework: maybe"),
                            content.replace("  tester:", "  tester:\n    approves_main: true")):
                path.write_text(invalid, encoding="utf8")
                with self.assertRaises(Error):
                    load_team(root)

    def test_custom_grants_come_from_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(ROOT / ".agent/roles", root / ".agent/roles")
            revised = copy.deepcopy(self.team)
            revised["artist"]["writes"] = ["sprites/"]
            (root / ".agent/team.yaml").write_text(
                yaml.safe_dump(dict(version=1, roles=revised), allow_unicode=True), encoding="utf8")
            team = load_team(root)
            check_task(team, dict(role="artist", writes=["sprites/menu.png"], deliverables=[]))
            with self.assertRaises(Error):
                check_task(team, dict(role="artist", writes=["assets/"], deliverables=[]))
