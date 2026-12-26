"""Offline contract tests. Never use installed CLIs or real credentials."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "adapters/cli.py"
STUB = r'''
import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
args = sys.argv[1:]
assert args[args.index("--model")+1] == "mock-model"
prompt = sys.stdin.read()
if name == "agy":
    assert "--input-format" in args and "-p" not in args
    event = json.loads(prompt)
    assert event["event"] == "user"
    prompt = event["message"]["content"]
assert "café" in prompt and "source text" in prompt and "change it" in prompt
case = os.environ["CASE"]
if case == "exit":
    print('{"response":"must never be accepted"}')
    sys.exit(41)
if name == "codex":
    assert args[0] == "exec" and args[-1] == "-"
    assert "--ephemeral" in args and "read-only" in args
    print("diagnostic noise")
    if case != "bad":
        Path(args[args.index("--output-last-message")+1]).write_text("codex answer")
elif name == "agy":
    print(json.dumps({"event":"step_update","text_delta":"partial"}))
    print(json.dumps({"event":"result","result":{"status":"ERROR" if case=="bad" else "SUCCESS",
                                                  "response":"agy answer"}}))
elif name == "claude":
    assert args[args.index("--tools")+1] == "" and "--no-session-persistence" in args
    print(json.dumps(dict(type="result", subtype="success", is_error=case=="bad",
                          result="claude answer", modelUsage={"mock": {}})))
else:
    assert "--skip-trust" in args and "plan" in args
    print(json.dumps({"error":{"code":41}} if case=="bad" else {"response":"gemini answer"}))
'''


class Adapters(unittest.TestCase):
    def run_one(self, provider, case):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / provider
            path.write_text("#!/usr/bin/env python3\n" + STUB)
            path.chmod(0o700)
            data = {"task": {"prompt": "café"}, "inputs": {"x": {"text": "source text"}},
                    "feedback": "change it"}
            return subprocess.run([sys.executable, ADAPTER, provider, "--model", "mock-model"],
                                  input=json.dumps(data), capture_output=True, text=True,
                                  env=dict(os.environ, CASE=case, PATH=tmp+os.pathsep+os.environ["PATH"]),
                                  timeout=12)

    def test_only_final_output(self):
        for name in ("codex", "claude", "gemini", "agy"):
            with self.subTest(provider=name):
                p = self.run_one(name, "ok")
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertEqual(p.stdout, name + " answer")

    def test_missing_or_failed_result(self):
        for name in ("codex", "claude", "gemini", "agy"):
            for case in ("bad", "exit"):
                with self.subTest(provider=name, case=case):
                    p = self.run_one(name, case)
                    self.assertNotEqual(p.returncode, 0)
                    self.assertEqual(p.stdout, "")


class Replay(unittest.TestCase):
    def test_replay_and_modified_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cli = [sys.executable, ROOT / "relay.py"]
            check = [sys.executable, ROOT / "examples/check_handoff.py"]
            subprocess.run(cli + ["init", ROOT / "examples/verification.json"], cwd=root,
                           capture_output=True, check=True)
            for key in ("draft", "audit", "final"):
                result = subprocess.run(cli + ["run", key, "--worker", "sample", "--",
                                        sys.executable, "-c", "print('fixture')"],
                                        cwd=root, capture_output=True, check=True, text=True)
                digest = result.stdout.split()[-1]
                subprocess.run(cli + ["accept", key, digest, "--note", "test"], cwd=root, check=True)
            subprocess.run(check, cwd=root, capture_output=True, check=True)
            path = root / ".relay" / result.stdout.split()[1] / "input.json"
            doc = json.loads(path.read_text())
            doc["inputs"]["draft"]["text"] = "altered"
            path.write_text(json.dumps(doc))
            result = subprocess.run(check, cwd=root, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("input differs", result.stderr)
