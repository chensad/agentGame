"""Loopback-only control panel. No HTTP endpoint accepts worker commands."""
from __future__ import annotations

import json
import mimetypes
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import journal
from .engine import public
from .runner import demo, run_workers
from .spec import Error, safe_path
from .storage import artifact

WEB = Path(__file__).with_name("web")
ACTIONS = {"pause", "resume", "approve", "reject", "retry", "unblock", "redo", "integrate"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, data, kind="application/json", code=200):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode("utf8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def dispatch(self, post):
        host = self.headers.get("Host")
        port = self.server.server_port
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return self.send({"error": "仅限本机"}, code=403)
        url = urlsplit(self.path)
        self.engine = self.server.engine
        try:
            if post:
                if (self.headers.get("X-AgentGame") != "1" or
                        self.headers.get_content_type() != "application/json" or
                        self.headers.get("Origin", f"http://{host}") != f"http://{host}"):
                    return self.send({"error": "无效请求来源"}, code=403)
                if url.path == "/api/action":
                    return self.action()
            elif url.path == "/api/state":
                return self.send(dict(team=self.engine.team, workflows=list(self.engine.flows.values()),
                                      memory_games=journal.memory_games(self.engine.root, self.engine.team),
                                      runs=[public(r) for r in self.engine.runs()]))
            elif url.path == "/api/memory":
                params = parse_qs(url.query)
                entries = self.engine.memory(params.get("game", [""])[0], params.get("role", [""])[0])
                return self.send({"entries": entries})
            elif url.path == "/api/artifact":
                params = parse_qs(url.query)
                run = self.engine.get(params.get("run", [""])[0])
                name = safe_path(params.get("path", [""])[0])
                if name.endswith(".md") and any(t["status"] == "done" and name in t["deliverables"]
                                                for t in run["tasks"]):
                    path = artifact(self.engine.root, run, name)
                    return self.send(path.read_bytes(), "text/plain")
            elif url.path.startswith("/play/") and url.path.count("/") == 3:
                _, _, run_id, name = url.path.split("/")
                run = self.engine.get(run_id)
                if run["playable"] and name in ("index.html", "game.js", "scene.js"):
                    # Only the known local demo may execute scripts on the console's origin.
                    data = artifact(self.engine.root, run, name).read_bytes()
                    if data == (self.engine.root / "examples/demo_assets" / name).read_bytes():
                        return self.send(data, mimetypes.guess_type(name)[0])
            elif url.path == "/favicon.ico":
                return self.send(b"", "image/x-icon", 204)
            elif url.path == "/" or url.path[1:] in {p.name for p in WEB.iterdir() if p.is_file()}:
                path = WEB / (url.path[1:] or "index.html")
                return self.send(path.read_bytes(), mimetypes.guess_type(path.name)[0])
            self.send({"error": "找不到资源"}, code=404)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            self.send({"error": str(exc)}, code=400)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)

    def action(self):
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 65536:
            raise Error("请求长度不正确")
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict) or not all(isinstance(v, str) for v in body.values()):
            raise Error("请使用 JSON 字符串字段")
        action, run_id = body.get("action"), body.get("run")
        if action == "create":
            run = self.engine.create(body.get("workflow"), body.get("game"), body.get("brief"))
        elif action == "message":
            if body.keys() - {"action", "run", "to", "kind", "text", "reply_to"}:
                raise Error("控制台仅允许主 Agent 发信")
            self.engine.send(run_id, body.get("to"), body.get("kind"), body.get("text"),
                             reply_to=body.get("reply_to"))
            return self.send({"id": run_id})
        elif action in ("demo", "run"):
            run = demo(self.engine) if action == "demo" else self.engine.get(run_id)
            if run["workflow"] != "demo" or run["status"] in ("done", "paused", "cancelled"):
                raise Error("仅支持启动未结束、未暂停的离线演示")
            threading.Thread(target=run_workers, args=(self.engine, run["id"]), daemon=True).start()
        elif action in ACTIONS:
            run = self.engine.action(run_id, action, body.get("task"), body.get("note", ""))
        else:
            raise Error("不支持此操作")
        self.send({"id": run["id"]})


def server(engine, port):
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    httpd.engine = engine
    return httpd


def serve(engine, port=8765):
    with server(engine, port) as httpd:
        print(f"AgentGame  http://127.0.0.1:{httpd.server_port}/  ·  Ctrl+C 退出", flush=True)
        httpd.serve_forever()
