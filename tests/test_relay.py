import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

BASE = Path(__file__).resolve().parents[1]
CLI = [sys.executable, str(BASE / "relay.py")]
OFFLINE = [sys.executable, str(BASE / "examples/offline.py")]


class Relay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.call("init", BASE / "examples/brief.json")

    def call(self, *flags, fail=False, env=None):
        p = subprocess.run(CLI + list(flags), cwd=self.dir, text=True,
                           capture_output=True, env=env, timeout=10)
        self.assertEqual(bool(p.returncode), fail, p.stderr + p.stdout)
        return p.stdout

    def row(self):
        return self.call("status").splitlines()[0].split("\t")

    def draft(self):
        self.call("run", "draft", "--worker", "writer", "--", *OFFLINE)
        return self.row()[-1]

    def test_dependency_and_board(self):
        self.call("run", "audit", "--worker", "r", "--", *OFFLINE, fail=True)
        sha = self.draft()
        self.call("accept", "draft", "bad", "--note", "wrong", fail=True)
        self.call("accept", "draft", sha, "--note", "ok")
        self.call("run", "audit", "--worker", "r", "--", *OFFLINE)
        self.call("status", "--board")
        self.assertIn("delivered", (self.dir / ".relay/board.html").read_text())
        self.assertEqual(len(self.call("history").splitlines()), 5)

    def test_changed(self):
        sha = self.draft()
        self.call("accept", "draft", sha, "--note", "ok")
        (self.dir / ".relay" / self.row()[5] / "output.txt").write_text("changed")
        self.assertEqual(self.row()[2], "changed")
        self.call("run", "audit", "--worker", "r", "--", *OFFLINE, fail=True)

    def test_hold_and_resume(self):
        for _ in range(2):
            self.call("reject", "draft", self.draft(), "--note", "revise")
        self.assertEqual(self.row()[2], "held")
        self.call("run", "draft", "--worker", "w", "--", *OFFLINE, fail=True)
        self.call("resume", "draft", self.row()[5], "--note", "new plan")
        self.assertEqual(self.row()[2], "ready")

    def test_timeout(self):
        self.call("run", "draft", "--worker", "w", "--timeout", "1", "--",
                  sys.executable, "-c", "import time;time.sleep(6)", fail=True)
        self.assertEqual(self.row()[2], "uncertain")
        self.call("reconcile", "draft", "stale", "retry", "--note", "checked", fail=True)
        self.call("reconcile", "draft", self.row()[5], "retry", "--note", "checked")
        self.draft()

    def test_concurrent_claim(self):
        cmd = CLI + ["run", "draft", "--worker", "w", "--"] + OFFLINE
        jobs = [subprocess.Popen(cmd, cwd=self.dir, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL) for _ in range(2)]
        self.assertEqual(sorted(j.wait(timeout=8) for j in jobs), [0, 1])

    def test_resource(self):
        self.dir = self.dir / "resource"
        self.dir.mkdir()
        plan = [{"id": k, "role": "r", "prompt": "q", "resource": "shared"} for k in "ab"]
        (self.dir / "plan").write_text(json.dumps(plan))
        self.call("init", "plan")
        self.call("run", "a", "--worker", "w", "--", sys.executable, "-c", "pass", fail=True)
        self.assertIn("busy", self.call("status"))
        self.call("run", "b", "--worker", "w", "--", *OFFLINE, fail=True)
        self.call("reconcile", "a", self.row()[5], "stop", "--note", "resource free")
        self.assertIn("ready", self.call("status"))

    def test_cycle(self):
        self.dir = self.dir / "cycle"
        self.dir.mkdir()
        (self.dir / "plan").write_text('[{"id":"x","role":"r","prompt":"p","needs":["x"]}]')
        self.call("init", "plan", fail=True)
        self.assertFalse((self.dir / ".relay").exists())

    def test_chat(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"choices":[{"message":{"content":"local response"}}]}')

        server = HTTPServer(("127.0.0.1", 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        for task, model in [("draft", "model-a"), ("audit", "model-b")]:
            env = dict(os.environ, RELAY_MODEL=model, RELAY_API_KEY="",
                       RELAY_CHAT_URL=f"http://127.0.0.1:{server.server_port}/chat/completions",
                       no_proxy="127.0.0.1")
            self.call("run", task, "--worker", model, "--", sys.executable,
                      BASE / "examples/chat.py", env=env)
            if task == "draft":
                self.call("accept", task, self.row()[-1], "--note", "test")
        self.assertEqual([r["model"] for r in requests], ["model-a", "model-b"])
        self.assertIn("local response", requests[1]["messages"][-1]["content"])
