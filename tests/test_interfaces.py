"""Exercise the HTTP handler and Worker protocol without network, keys, or models."""
from io import BytesIO
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from agentgame.engine import Engine
from agentgame.runner import run_workers
from agentgame.server import Handler
from agentgame.spec import ROOT, Error


class Interfaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        shutil.copytree(ROOT / ".agent", self.root / ".agent",
                        ignore=shutil.ignore_patterns("workspaces", "memory", "*.lock"))
        self.engine = Engine(self.root)

    def request(self, path="/api/action", obj=None, origin="http://localhost:8765", expected=200):
        out = BytesIO()
        data = b"" if obj is None else json.dumps(obj).encode()
        request = (f"{'POST' if obj else 'GET'} {path} HTTP/1.0\r\nHost: localhost:8765\r\n"
                   f"Origin: {origin}\r\nX-AgentGame: 1\r\nContent-Type: application/json\r\n"
                   f"Content-Length: {len(data)}\r\n\r\n").encode() + data
        sock = SimpleNamespace(makefile=lambda *args: BytesIO(request), sendall=out.write)
        Handler(sock, ("127.0.0.1", 1234), SimpleNamespace(server_port=8765, engine=self.engine))
        headers, body = out.getvalue().split(b"\r\n\r\n", 1)
        self.assertIn(f" {expected} ".encode(), headers, body)
        return json.loads(body) if b"application/json" in headers else body

    def test_http_cli_and_archived_evidence(self):
        payload = dict(action="create", workflow="new-game", game="alpha", brief="一个本地双人游戏")
        self.request(obj=payload, origin="https://example.invalid", expected=403)
        rid = self.request(obj=payload)["id"]
        self.request(obj=dict(action="run", run=rid), expected=400)
        job = self.engine.claim(rid, "alice")
        state = self.request("/api/state")
        self.assertNotIn("lease", state["runs"][0]["tasks"][0])
        path = Path(job["workspace"]) / "docs/design.md"
        path.parent.mkdir()
        path.write_text("# v1")
        self.engine.finish(rid, "design", job["task"]["lease"], dict(status="done", summary="初版",
                                verification=list(job["task"]["criteria"])))
        (self.root / "games/alpha/docs/design.md").write_text("# v2")
        url = f"/api/artifact?run={rid}&path="
        self.assertEqual(self.request(url + "docs/design.md"), b"# v1")
        self.request(url + "../state.json", expected=400)
        self.request(url + "docs/other.md", expected=404)
        self.request(obj=dict(action="approve", run=rid, task="architecture"), expected=400)
        self.assertEqual(self.engine.get(rid)["status"], "approval")
        (self.root / "games/alpha/docs/design.md").write_text("# v1")
        self.request(obj=dict(action="approve", run=rid, task="architecture", note="按初版推进"))
        self.assertEqual(self.engine.get(rid)["status"], "ready")
        (self.root / "games/alpha/docs/design.md").write_text("# v3")
        with self.assertRaisesRegex(Error, "审批资料"):
            self.engine.claim(rid)
        self.request("/.agent/config.yaml", expected=404)

    def test_team_console_and_manager_messages(self):
        rid = self.engine.create("feature", "alpha", "触摸输入")["id"]
        self.assertEqual(self.request("/api/state")["team"], self.engine.team)
        self.request("/api/memory?game=alpha&role=unknown", expected=400)
        self.request("/api/memory?game=../alpha&role=designer", expected=400)
        self.assertEqual(self.request("/api/memory?game=alpha&role=designer"), {"entries": []})
        msg = dict(action="message", run=rid, to="design", kind="decision", text="覆盖横屏")
        self.request(obj=dict(msg, sender="qa"), expected=400)
        self.request(obj=dict(msg, lease="fake"), expected=400)
        self.request(obj=msg)
        p = self.engine.claim(rid)
        self.assertEqual(p["messages"][0]["sender"], "@manager")
        self.assertEqual(p["messages"][0]["text"], "覆盖横屏")

    def test_imported_memory_available_without_run_history(self):
        directory = self.root / ".agent/memory"
        for game in ("imported", "Invalid"):
            path = directory / game / "artist.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(dict(version=1, game=game, role="artist", entries=[], forgotten=[])))
        state = self.request("/api/state")
        self.assertEqual(state["runs"], [])
        self.assertEqual(state["memory_games"], ["imported"])
        self.assertEqual(self.request("/api/memory?game=imported&role=artist"), {"entries": []})

    def test_messages_blocked_and_cancel(self):
        rid = self.engine.create("feature", "alpha", "触摸输入")["id"]
        p = self.engine.claim(rid)
        self.engine.action(rid, "note", "design", "横屏")
        self.assertEqual(self.engine.packet(rid, "design")["notes"][0]["message"], "横屏")
        with self.assertRaises(Error):
            self.engine.action(rid, "cancel", note="等候")
        self.engine.finish(rid, "design", p["task"]["lease"], dict(status="blocked", summary="缺平台信息"))
        self.assertTrue(Path(p["workspace"]).exists())
        self.engine.action(rid, "unblock", "design", "浏览器")
        self.engine.action(rid, "cancel", note="需求改变")
        self.assertIsNone(self.engine.claim(rid))
        self.assertEqual(self.engine.get(rid)["status"], "cancelled")
        self.assertTrue(self.engine.create("feature", "alpha", "键盘输入"))

    def test_worker_waits_for_human_then_reworks(self):
        # This fixture tests control flow only. It does not implement a game.
        worker = self.root / "worker.py"
        worker.write_text("""
from pathlib import Path
import json, sys
job = json.load(sys.stdin)
task = job['task']
result = dict(status='done', summary='ok', verification=task['criteria'])
if task['role'] in ('tester','reviewer'):
    result['verdict'] = 'APPROVED'
if task['id'] == 'architecture':
    assert task['approved'] and 'confirmed' in job['notes'][-1]['message']
if task['id'] == 'qa' and task['attempts'] == 1:
    result = dict(status='rework', target='gameplay', summary='fix input')
for name in task['deliverables']:
    path = Path(name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(task['id'] + str(task['attempts']))
print(json.dumps(result))
""")
        rid = self.engine.create("new-game", "alpha", "协议测试")["id"]

        def human_decision(_seconds):
            self.assertEqual(self.engine.get(rid)["status"], "approval")
            self.request(obj=dict(action="approve", run=rid, task="architecture", note="confirmed"))

        with patch("agentgame.runner.time.sleep", side_effect=human_decision) as waiting:
            result = run_workers(self.engine, rid, [sys.executable, str(worker)], keep_waiting=True)
        waiting.assert_called_once()
        self.assertEqual(result["status"], "done")
        entries = self.request("/api/memory?game=alpha&role=developer")["entries"]
        self.assertEqual([e["id"] for e in entries], [f"{rid}:gameplay"])
        attempts = {task["id"]: task["attempts"] for task in result["tasks"]}
        self.assertEqual(attempts["gameplay"], 2)
        self.assertEqual(attempts["art"], 1)
        self.assertEqual(attempts["qa"], 2)
        self.assertEqual(attempts["review"], 2)
