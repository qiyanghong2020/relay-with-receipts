#!/usr/bin/env python3
"""Relay with Receipts. A local handoff ledger for trusted CLI workers."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from graphlib import TopologicalSorter

ROOT = Path(".relay")
DB = ROOT / "ledger.sqlite"
NAME = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def connect():
    require(DB.is_file(), "Run init first")
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def init(plan):
    tasks = json.loads(Path(plan).read_text(encoding="utf-8"))
    require(isinstance(tasks, list) and tasks, "Expected a nonempty task list")
    graph = {}
    for t in tasks:
        require(isinstance(t, dict) and set(t) <= {"id", "role", "prompt", "needs", "resource"},
                "Invalid task keys")
        for key in ("id", "role", "resource"):
            value = t.get(key, "none" if key == "resource" else "")
            require(isinstance(value, str) and NAME.fullmatch(value), "Invalid " + key)
        require(isinstance(t.get("prompt"), str) and t["prompt"].strip(), "Missing prompt")
        needs = t.get("needs", [])
        require(isinstance(needs, list) and all(isinstance(x, str) for x in needs)
                and len(needs) == len(set(needs)), "Invalid dependencies")
        require(t["id"] not in graph, "Duplicate task")
        graph[t["id"]] = needs
    require(all(n in graph for deps in graph.values() for n in deps), "Unknown dependency")
    list(TopologicalSorter(graph).static_order())
    ROOT.mkdir(mode=0o700, exist_ok=False)
    db = sqlite3.connect(DB)
    db.executescript("""
    CREATE TABLE tasks(id TEXT PRIMARY KEY, spec TEXT, state TEXT DEFAULT 'pending',
      attempt INTEGER DEFAULT 0, run TEXT, worker TEXT, resource TEXT UNIQUE,
      stamp INTEGER, sha TEXT, note TEXT);
    CREATE TABLE events(seq INTEGER PRIMARY KEY, task TEXT, run TEXT, state TEXT,
      worker TEXT, stamp INTEGER, sha TEXT, note TEXT);
    """)
    with db:
        db.executemany("INSERT INTO tasks(id,spec) VALUES (?,?)",
                       [(t["id"], json.dumps(t)) for t in tasks])
    print("Initialized", len(tasks), "tasks")


def get(db, key):
    row = db.execute("SELECT * FROM tasks WHERE id=?", (key,)).fetchone()
    require(row, "Unknown task")
    return row


def change(db, key, state, note="", **fields):
    fields.update(state=state, stamp=int(time.time()), note=note)
    if state not in ("running", "uncertain"):
        fields["resource"] = None
    sets = ", ".join(k + "=?" for k in fields)
    db.execute("UPDATE tasks SET " + sets + " WHERE id=?", (*fields.values(), key))
    db.execute("""INSERT INTO events(task,run,state,worker,stamp,sha,note)
               SELECT id,run,state,worker,stamp,sha,note FROM tasks WHERE id=?""", (key,))


def output(row):
    return ROOT / row["run"] / "output.txt"


def verified(row):
    data = output(row).read_bytes()
    require(digest(data) == row["sha"], "Artifact changed: " + row["id"])
    return data.decode("utf-8")


def claim(db, key, worker):
    require(NAME.fullmatch(worker), "Invalid worker label")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = get(db, key)
        require(row["state"] == "pending", "Task is not pending")
        spec = json.loads(row["spec"])
        inputs = {}
        for dep in spec.get("needs", []):
            parent = get(db, dep)
            require(parent["state"] == "accepted", "Waiting for acceptance: " + dep)
            inputs[dep] = {"sha256": parent["sha"], "text": verified(parent)}
        run = uuid.uuid4().hex
        change(db, key, "running", attempt=row["attempt"] + 1, run=run, worker=worker,
               resource=spec.get("resource"), sha=None)
    return run, json.dumps({"task": spec, "inputs": inputs, "feedback": row["note"] or ""}, ensure_ascii=False).encode()


def execute(args, cmd):
    require(cmd and args.timeout > 0, "Provide --timeout seconds and -- COMMAND")
    if os.sep in cmd[0]:
        cmd[0] = os.path.abspath(cmd[0])
    db = connect()
    run, payload = claim(db, args.task, args.worker)
    folder = ROOT / run
    folder.mkdir(mode=0o700)
    (folder / "input.json").write_bytes(payload)
    print("run", run, flush=True)
    state, note, sha = "uncertain", "Check worker and external side effects", None
    try:
        with (folder / "stderr.log").open("wb") as log:
            proc = subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=log, start_new_session=True)
            try:
                data, _ = proc.communicate(payload, timeout=args.timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
                note = "Timeout. Reconcile before retry."
            else:
                output_file = folder / "output.txt"
                output_file.write_bytes(data)
                if proc.returncode or not data.strip():
                    note = f"Exit {proc.returncode} or empty output. Check original run."
                else:
                    data.decode("utf-8")
                    sha = digest(data)
                    state, note = "delivered", "Awaiting review"
    except (OSError, UnicodeError) as exc:
        note = str(exc)
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = get(db, args.task)
        require(row["run"] == run and row["state"] == "running", "Stale worker result")
        change(db, args.task, state, note, sha=sha)
    print(state, sha or note)
    return 0 if state == "delivered" else 1


def decide(args):
    db = connect()
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = get(db, args.task)
        if args.action in ("accept", "reject"):
            require(row["state"] == "delivered" and row["sha"] == args.sha,
                    "Review the current delivered digest first")
            verified(row)
            if args.action == "accept":
                change(db, args.task, "accepted", args.note)
                return
        elif args.action == "reconcile":
            require(row["state"] in ("running", "uncertain") and row["run"] == args.run,
                    "Check the active run ID")
        else:
            require(row["state"] == "held" and row["run"] == args.run, "Check the held run ID")
        require(args.note.strip(), "Record a reason")
        if args.action == "reconcile" and args.outcome == "stop":
            change(db, args.task, "held", args.note)
        elif args.action == "resume":
            change(db, args.task, "pending", args.note, attempt=0)
        else:
            change(db, args.task, "held" if row["attempt"] >= 2 else "pending", args.note)


def status(db):
    db.execute("BEGIN")
    rows = list(db.execute("SELECT * FROM tasks ORDER BY rowid"))
    for row in rows:
        spec = json.loads(row["spec"])
        state = row["state"]
        if state == "pending":
            state = "ready"
            for dep in spec.get("needs", []):
                parent = get(db, dep)
                if parent["state"] != "accepted":
                    state = "waiting"
                    break
                try:
                    verified(parent)
                except (ValueError, OSError):
                    state = "blocked"
                    break
            if state == "ready" and db.execute("SELECT 1 FROM tasks WHERE resource=?",
                                               (spec.get("resource"),)).fetchone():
                state = "busy"
        if state in ("accepted", "delivered"):
            try:
                verified(row)
            except (ValueError, OSError):
                state = "changed"
        yield [row["id"], spec["role"], state, row["worker"] or "-", str(row["attempt"]),
               row["run"] or "-", row["sha"] or "-"]


def board(rows):
    doc = """<!doctype html><meta charset="utf-8"><title>Relay with Receipts</title>
    <style>body{font:16px system-ui;background:#f4f7fa;color:#142b3b;margin:5vw}
    table{border-collapse:collapse;width:100%;background:white}td,th{padding:14px;
    text-align:left;border-bottom:1px solid #dae5eb;overflow-wrap:anywhere}
    td:nth-child(3){font-weight:bold;color:#315b90}tr[data-s=accepted] td:nth-child(3){color:#087653}
    tr:is([data-s=held],[data-s=changed],[data-s=uncertain]) td:nth-child(3){color:#ac301d}
    td:nth-last-child(-n+2){font:12px monospace;max-width:18vw}</style>
    <h1>Relay with Receipts</h1><p>Local snapshot · """ + time.strftime("%Y-%m-%d %H:%M:%S %Z")
    doc += "</p><table><tr>" + "".join("<th>" + x + "</th>" for x in
            ["Task", "Role", "State", "Worker", "Attempt", "Run", "SHA-256"]) + "</tr>"
    for row in rows:
        doc += '<tr data-s="' + html.escape(row[2]) + '">' + "".join(
            "<td>" + html.escape(x) + "</td>" for x in row) + "</tr>"
    temp = ROOT / (uuid.uuid4().hex + ".tmp")
    temp.write_text(doc + "</table>", encoding="utf-8")
    temp.replace(ROOT / "board.html")


def main(argv):
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="action", required=True)
    subs.add_parser("init").add_argument("plan")
    s = subs.add_parser("status")
    s.add_argument("--board", action="store_true")
    subs.add_parser("history")
    r = subs.add_parser("run")
    r.add_argument("task")
    r.add_argument("--worker", required=True)
    r.add_argument("--timeout", type=int, default=600)
    for action in ("accept", "reject", "reconcile", "resume"):
        d = subs.add_parser(action)
        d.add_argument("task")
        if action in ("accept", "reject"):
            d.add_argument("sha")
        else:
            d.add_argument("run")
        if action == "reconcile":
            d.add_argument("outcome", choices=("retry", "stop"))
        d.add_argument("--note", required=True)
    split = argv.index("--") if "--" in argv else len(argv)
    args = p.parse_args(argv[:split])
    if args.action == "init":
        init(args.plan)
    elif args.action == "run":
        return execute(args, argv[split+1:])
    elif args.action == "history":
        for event in connect().execute("SELECT * FROM events ORDER BY seq"):
            print(json.dumps(dict(event)))
    elif args.action == "status":
        rows = list(status(connect()))
        for row in rows:
            print(*row, sep="\t")
        if args.board:
            board(rows)
    else:
        decide(args)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (ValueError, OSError, sqlite3.Error) as error:
        sys.exit(str(error))
