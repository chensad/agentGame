"""Exercise v2 across roles and sessions using protocol fixtures, without game code."""
from pathlib import Path
import shutil
import tempfile
import unittest

from jsonschema import Draft202012Validator

from agentgame import journal, storage
from agentgame.engine import Engine, find
from agentgame.spec import ROOT, Error


class TeamContract(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        shutil.copytree(ROOT / ".agent", self.root / ".agent",
                        ignore=shutil.ignore_patterns("workspaces", "memory", "*.lock"))
        self.engine = Engine(self.root)
        self.rid = self.engine.create("new-game", "orbit", "协议测试")["id"]

    def claim(self, name, actor=None):
        return self.engine.claim(self.rid, actor or name, name)

    def finish(self, packet, **result):
        task = packet["task"]
        return self.engine.finish(self.rid, task["id"], task["lease"], result)

    def complete(self, packet, **extra):
        task = packet["task"]
        for filename in task["deliverables"]:
            path = Path(packet["workspace"]) / filename
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(f"{task['id']} attempt {task['attempts']}", encoding="utf8")
        result = dict(status="done", summary=f"fixture {task['id']}",
                      verification=[f"fixture {i}" for i, _ in enumerate(task["criteria"])],
                      lessons=[f"{task['role']} lesson {task['attempts']}"])
        if task["role"] in ("tester", "reviewer"):
            result["verdict"] = "APPROVED"
        result.update(extra)
        Draft202012Validator(packet["result_schema"]).validate(result)
        return self.finish(packet, **result)

    def parallel(self):
        self.complete(self.claim("design"))
        self.engine.action(self.rid, "approve", "architecture", "按方案试做")
        self.complete(self.claim("architecture"))
        return self.claim("gameplay", "Author"), self.claim("art")

    def test_each_role_recalled_in_a_new_session_for_the_same_game_only(self):
        developer, artist = self.parallel()
        self.assertEqual(developer["version"], 2)
        self.assertEqual(developer["permissions"]["effective_writes"], developer["task"]["writes"])
        self.assertNotIn("lessons", artist["upstream"][0]["handoff"])
        self.assertIn("verification", artist["upstream"][0]["handoff"])
        self.complete(developer, risks=["低端机帧率"], next_steps=["测试真机"])
        self.complete(artist)
        self.complete(self.claim("qa"), suggestions=["扩充触控回归"])
        self.complete(self.claim("review"))
        self.assertEqual(self.engine.memory("orbit", "designer"), [])
        end = self.complete(self.claim("delivery"))
        self.assertEqual(end["memory_status"], "saved")
        self.assertEqual(len(end["handoffs"]), 7)
        self.assertEqual(end["messages"][-1]["to"], "@manager")
        self.assertEqual(end["messages"][-1]["kind"], "suggestion")
        report = (self.root / "reports" / f"{self.rid}.md").read_text(encoding="utf8")
        for marker in ("低端机帧率", "测试真机", "扩充触控回归", "APPROVED", "→ fixture 0"):
            self.assertIn(marker, report)
        self.engine = restarted = Engine(self.root)
        first = self.rid
        self.rid = rid = restarted.create("feature", "orbit", "下一轮")["id"]
        for i in range(7):
            packet = restarted.claim(rid, f"next-{i}")
            role = packet["task"]["role"]
            self.assertEqual(len(packet["memory"]), 1)
            entry = packet["memory"][0]
            self.assertEqual(entry["lessons"], [f"{role} lesson 1"])
            self.assertEqual((entry["run"], entry["role"]), (first, role))
            self.assertEqual(packet["messages"], [])
            if role == "designer":
                restarted.forget("orbit", "designer", f"{first}:design")
                self.assertEqual(journal.remember(self.root, restarted.get(first)), 0)
                self.assertEqual(restarted.packet(rid, "design")["memory"], [])
            self.complete(packet)
        other = restarted.create("feature", "nova", "另一个游戏")["id"]
        self.assertEqual(restarted.claim(other)["memory"], [])
        self.assertTrue(restarted.memory("orbit", "artist"))
        self.assertEqual(len(restarted.get(first)["handoffs"]), 7)

    def test_live_task_mail_and_coordinator_are_separate(self):
        developer, artist = self.parallel()
        key = developer["task"]["lease"]
        send = self.engine.send
        question = send(self.rid, "art", "question", "锚点？", sender="gameplay", lease=key)
        self.assertEqual(self.engine.packet(self.rid, "art")["messages"], [question])
        reply = send(self.rid, "gameplay", "reply", "中心", reply_to=question["id"],
                     sender="art", lease=artist["task"]["lease"])
        self.assertEqual(Engine(self.root).packet(self.rid, "gameplay")["messages"], [question, reply])
        send(self.rid, "qa", "decision", "覆盖触控")
        for sender, lease in (("gameplay", None), ("art", key), ("@manager", key)):
            with self.assertRaises(Error):
                send(self.rid, "qa", "info", "假消息", sender=sender, lease=lease)
        with self.assertRaises(Error):
            send(self.rid, "qa", "decision", "越权", sender="gameplay", lease=key)
        self.engine.action(self.rid, "recover", "gameplay", "连接中断")
        replacement = self.claim("gameplay", "another")
        self.assertEqual(replacement["messages"], [])
        self.assertTrue(all(m.get("stale") for m in journal.messages(self.engine.get(self.rid), "art")))
        with self.assertRaises(Error):
            send(self.rid, "qa", "info", "过期", sender="gameplay", lease=key)
        self.complete(replacement, messages=[dict(to="qa", kind="info", text="已准备好")])
        self.complete(artist)
        qa = self.claim("qa")
        self.assertEqual([m["text"] for m in qa["messages"]], ["覆盖触控", "已准备好"])

    def test_rejected_handoffs_leave_lease_and_approval_intact(self):
        p = self.claim("design")
        valid = dict(status="done", summary="ok", verification=["a", "b", "c"])
        for data in (dict(status="done", summary="ok"), dict(valid, verification=["a"]),
                     dict(valid, verification=["a"] * 4), dict(valid, verdict="APPROVED"),
                     dict(valid, lessons=["密码=不要写入"]), dict(valid, summary=p["task"]["lease"])):
            with self.assertRaises(Error):
                self.finish(p, **data)
        self.assertEqual(self.engine.get(self.rid)["handoffs"], [])
        self.complete(p)
        self.engine.send(self.rid, "architecture", "decision", "可行")
        self.assertIsNone(self.engine.claim(self.rid))
        self.assertEqual(self.engine.get(self.rid)["status"], "approval")
        self.assertEqual(self.engine.memory("orbit", "designer"), [])

    def test_manager_reply_survives_approval_and_unblock(self):
        for status, action in (("blocked", "unblock"), ("decision", "approve")):
            p = self.claim("design")
            state = self.finish(p, status=status, summary="确认目标设备")
            question = state["messages"][-1]
            self.assertEqual(question["kind"], "escalation")
            reply = self.engine.send(self.rid, "design", "reply", "横屏测试机",
                                     reply_to=question["id"])
            self.assertIsNone(self.engine.claim(self.rid))
            self.engine.action(self.rid, action, "design", "范围已明确")
        packet = self.claim("design")
        self.assertEqual(len(packet["messages"]), 4)
        self.assertEqual(packet["messages"][-2:], [question, reply])

    def test_rework_does_not_publish_stale_messages_or_memories(self):
        dev, art = self.parallel()
        with self.assertRaisesRegex(Error, "无权"):
            self.finish(dev, status="rework", target="architecture", summary="接口不明")
        self.complete(dev)
        self.complete(art)
        with self.assertRaisesRegex(Error, "独立"):
            self.claim("qa", "author")
        qa, review = self.claim("qa", "tester"), self.claim("review", "checker")
        for verdict in ({}, {"verdict": "BLOCKED"}):
            with self.assertRaises(Error):
                self.finish(qa, status="done", summary="ok", verification=["a", "b"], **verdict)
        self.engine.send(self.rid, "delivery", "info", "旧结论", sender="review", lease=review["task"]["lease"])
        self.finish(qa, status="rework", target="gameplay", summary="重开失败")
        with self.assertRaisesRegex(Error, "独立"):
            self.claim("gameplay", "TESTER")
        with self.assertRaises(Error):
            self.engine.send(self.rid, "qa", "info", "过期", sender="review", lease=review["task"]["lease"])
        state = self.finish(review, status="rework", target="untrusted", summary="过期", suggestions=["作废"])
        self.assertIsNone(state["handoffs"][-1]["target"])
        self.assertEqual(find(state, "gameplay")["changes"], [])
        self.assertEqual([r["status"] for r in state["handoffs"][-2:]], ["rework", "stale"])
        self.assertEqual(len(state["messages"]), 1)
        self.assertTrue(state["messages"][0]["stale"])
        self.assertEqual(state["messages"][0]["attempt"], 1)
        for name in ("gameplay", "qa", "review", "delivery"):
            packet = self.claim(name)
            self.assertEqual(packet["messages"], [])
            self.complete(packet)
        self.assertEqual(self.engine.memory("orbit", "developer")[0]["lessons"], ["developer lesson 2"])
        self.assertEqual(self.engine.memory("orbit", "reviewer")[0]["lessons"], ["reviewer lesson 2"])

    def test_failed_publication_rolls_back_messages(self):
        p = self.claim("design")
        (Path(p["workspace"]) / "extra").write_text("outside scope")
        state = self.complete(p, suggestions=["未接受的建议"])
        self.assertEqual(state["handoffs"][0]["status"], "failed")
        self.assertEqual(state["messages"], [])
        self.assertEqual(self.engine.memory("orbit", "designer"), [])

    def test_broken_archive_does_not_block_other_roles(self):
        path = self.root / ".agent/memory/orbit/designer.json"
        path.parent.mkdir(parents=True)
        path.write_text("{")
        self.assertIn("失败", self.claim("design")["context_notice"])
        self.complete(self.engine.packet(self.rid, "design"))
        self.engine.action(self.rid, "approve", "architecture")
        for name in ("architecture", "gameplay", "art", "qa", "review", "delivery"):
            state = self.complete(self.claim(name))
        self.assertEqual((state["status"], state["memory_status"]), ("done", "warning"))
        self.assertEqual(path.read_text(), "{")
        self.assertTrue(self.engine.memory("orbit", "manager"))

    def test_v1_in_flight_still_accepts_original_result(self):
        run = self.engine.get(self.rid)
        for key in ("protocol", "messages", "handoffs"):
            run.pop(key)
        storage.save_json(self.engine._path(self.rid), run)
        p = self.claim("design")
        self.assertEqual(p["version"], 1)
        target = Path(p["workspace"]) / "docs/design.md"
        target.parent.mkdir()
        target.write_text("legacy")
        state = self.finish(p, status="done", summary="v1")
        self.assertEqual(find(state, "design")["status"], "done")
        self.assertNotIn("handoffs", state)
