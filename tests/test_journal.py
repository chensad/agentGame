"""Communication paths and cross-run memory. No models or network involved."""
from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from agentgame.journal import MANAGER, forget, messages, post, read_memory, remember, sensitive
from agentgame.spec import Error


def job(name, role, status="running"):
    return dict(id=name, role=role, agent=f"{name}-1", lease=f"lease-for-{name}",
                status=status, handoff=dict(summary="已按契约实现移动", lessons=["统一使用秒"]))


class Communication(unittest.TestCase):
    def setUp(self):
        self.run_data = dict(status="running", tasks=[
            job("logic", "developer"), job("art", "artist"), job("qa", "tester", "waiting"),
            job("delivery", "manager"),
        ])

    def test_direct_reply_and_visibility(self):
        run = self.run_data
        question = post(run, "art", "logic", "question", "锚点在中心吗？")
        self.assertEqual(question["actor"], "art-1")
        reply = post(run, "logic", "art", "reply", "中心点。", question["id"])
        note = post(run, "art", "qa", "info", "需要覆盖触摸设备")
        self.assertEqual(messages(run, "logic"), [question, reply])
        self.assertEqual(messages(run, "qa"), [note])
        self.assertEqual(messages(run, "delivery"), [])
        self.assertEqual(messages(run, MANAGER), [question, reply, note])
        self.assertNotIn("lease", json.dumps(run["messages"]))
        reply["actor"] = MANAGER
        self.assertEqual(messages(run, "art")[1]["actor"], "logic-1")

    def test_manager_messages_do_not_approve_or_reassign_tasks(self):
        run = self.run_data
        run["tasks"][2]["status"] = "approval"
        snapshot = json.dumps(run["tasks"])
        post(run, "logic", MANAGER, "suggestion", "建议新增手柄控制")
        post(run, "art", MANAGER, "escalation", "换纹理格式需协商")
        post(run, MANAGER, "qa", "decision", "请独立审查手柄输入")
        self.assertEqual(snapshot, json.dumps(run["tasks"]))
        self.assertEqual(len(messages(run, MANAGER)), 3)
        self.assertEqual(len(messages(run, "qa")), 1)

    def test_reject_misdirected_or_spoofed_messages(self):
        run = self.run_data
        first = post(run, "art", "logic", "question", "接口？")
        for sender, dest, kind, ref in [
            ("art", "unknown", "info", None), ("unknown", "art", "info", None),
            ("art", "art", "info", None), ("qa", "art", "info", None),
            ("art", "logic", "decision", None), ("delivery", "art", "decision", None),
            ("logic", "art", "escalation", None), ("art", "logic", "suggestion", None),
            ("logic", "art", "reply", None), ("logic", "art", "reply", "m-666"),
            ("art", "logic", "reply", first["id"]), ("delivery", "art", "reply", first["id"]),
            (MANAGER, "art", "info", first["id"]), ("art", MANAGER, "approve", None),
        ]:
            with self.subTest(sender=sender, dest=dest, kind=kind, ref=ref), self.assertRaises(Error):
                post(run, sender, dest, kind, "text", ref)
        run["tasks"][0]["stale"] = True
        with self.assertRaises(Error):
            post(run, "logic", MANAGER, "info", "stale")
        run["tasks"][1]["agent"] = "@manager"
        with self.assertRaises(Error):
            post(run, "art", MANAGER, "info", "spoof")
        with self.assertRaises(Error):
            messages(run, "anyone")
        run["status"] = "done"
        with self.assertRaises(Error):
            post(run, MANAGER, "logic", "decision", "closed")
        self.assertEqual(messages(run, MANAGER), [first])

    def test_sensitive_fields_and_bounds(self):
        for text in ["没必要保存 lease-for-logic", "job-" + "0" * 24,
                     "API_KEY=example", "Bearer exampletoken", "密码：示例", "密码:示例",
                     "https://name:pass@example.invalid", "name@example.invalid",
                     "路径 /home/local/file", r"D:\user\files", "-----BEGIN OPENSSH PRIVATE KEY-----",
                     "", "z" * 2001]:
            with self.subTest(text=text[:10]), self.assertRaises(Error):
                post(self.run_data, "art", "logic", "question", text)
        self.assertNotIn("messages", self.run_data)
        self.assertFalse(sensitive("release: task-movement https://example.org/assets/"))
        self.assertTrue(sensitive("secret=example"))
        post(self.run_data, "art", "logic", "info", "星" * 2000)


class RoleMemory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.run_data = dict(status="done", id="moon-123", game="moon", tasks=[
            job("logic", "developer", "done"), job("art", "artist", "done")])
        self.run_data["tasks"][0]["commit"] = "a" * 40
        self.path = self.root / ".agent/memory/moon/developer.json"

    def read(self, role="developer", game="moon", **kwargs):
        return read_memory(self.root, game, role, **kwargs)

    def test_isolate_game_and_role_and_keep_provenance(self):
        run = self.run_data
        run["messages"] = [{"text": "private-message"}]
        run["tasks"][0]["handoff"]["verification"] = ["private-test-log"]
        self.assertEqual(remember(self.root, run), 2)
        self.assertEqual(remember(self.root, run), 0)
        self.assertEqual(len(self.read()), 1)
        record = self.read()[0]
        self.assertEqual(record["run"], run["id"])
        self.assertEqual(record["task"], "logic")
        self.assertEqual(record["commit"], "a" * 40)
        self.assertEqual(self.read("artist")[0]["task"], "art")
        self.assertEqual(self.read("tester"), [])
        self.assertEqual(self.read(game="mars"), [])
        data = self.path.read_text()
        for text in ("private-message", "private-test-log", "lease-for", str(self.root)):
            self.assertNotIn(text, data)
        dest = self.root / "another-host"
        shutil.copytree(self.root / ".agent/memory", dest / ".agent/memory")
        self.assertEqual(read_memory(dest, "moon", "developer"), [record])

    def test_only_accepted_handoffs(self):
        run = self.run_data
        for status in ("running", "paused", "failed", "cancelled", "blocked", "approval"):
            run["status"] = status
            self.assertEqual(remember(self.root, run), 0)
        run.update(status="done", git={"status": "checking"})
        self.assertEqual(remember(self.root, run), 0)
        run["git"]["status"] = "integrated"
        run["tasks"][0]["stale"] = True
        run["tasks"][1]["status"] = "failed"
        self.assertEqual(remember(self.root, run), 0)
        self.assertFalse(self.path.exists())

    def test_skip_private_content_without_losing_other_entries(self):
        run = self.run_data
        run["tasks"][0]["handoff"]["lessons"] += ["token=hidden", "lease-for-art", "密钥=隐藏"]
        run["tasks"][1]["handoff"]["summary"] = "password=hidden"
        self.assertEqual(remember(self.root, run), 1)
        self.assertEqual(self.read()[0]["lessons"], ["统一使用秒"])
        self.assertEqual(self.read("artist"), [])

    def test_generated_run_suffix_does_not_look_like_a_secret(self):
        self.run_data.update(id="sk-racer-d9b926e5", game="sk-racer")
        self.assertEqual(remember(self.root, self.run_data), 2)
        self.assertTrue(self.read(game="sk-racer"))

    def test_multiple_accepted_tasks_of_one_role(self):
        self.run_data["tasks"].append(job("input", "developer", "done"))
        handoff = self.run_data["tasks"][-1]["handoff"]
        handoff["summary"] = "文" * 1200
        handoff["lessons"] = ["字" * 500] * 10
        self.assertEqual(remember(self.root, self.run_data), 3)
        records = self.read()
        self.assertEqual([e["task"] for e in records], ["logic", "input"])
        self.assertEqual(len(records[1]["summary"]), 600)
        self.assertEqual(len(records[1]["lessons"]), 8)
        self.assertEqual(len(records[1]["lessons"][0]), 400)

    def test_recall_bound_and_forget_single_record(self):
        run = self.run_data
        for day in reversed(range(1, 13)):
            run.update(id=f"moon-{day}", updated_at=f"2026-05-{day:02d}T00:00:00+00:00")
            remember(self.root, run)
        self.assertEqual(len(self.read()), 10)
        self.assertEqual(len(self.read(limit=None)), 12)
        self.assertEqual([e["run"] for e in self.read(limit=2)], ["moon-11", "moon-12"])
        record_id = self.read(limit=None)[0]["id"]
        with self.assertRaises(Error):
            forget(self.root, "moon", "artist", record_id)
        forget(self.root, "moon", "developer", record_id)
        self.assertEqual(remember(self.root, run), 0)
        self.assertEqual(len(self.read(limit=None)), 11)
        self.assertEqual(len(self.read("artist", limit=None)), 12)
        with self.assertRaises(Error):
            forget(self.root, "moon", "developer", record_id)
        for limit in (0, -1, False, "bad"):
            with self.assertRaises(Error):
                self.read(limit=limit)

    def test_reject_cross_scope_and_invalid_paths(self):
        remember(self.root, self.run_data)
        for role in ("unknown", "../developer", "artist/../reviewer"):
            with self.assertRaises(Error):
                self.read(role)
        with self.assertRaises(Error):
            self.read(game="../moon")
        self.path.write_text(self.path.with_name("artist.json").read_text())
        with self.assertRaises(Error):
            self.read()
        self.path.unlink()
        self.path.symlink_to(self.path.with_name("artist.json"))
        with self.assertRaises(Error):
            self.read()
