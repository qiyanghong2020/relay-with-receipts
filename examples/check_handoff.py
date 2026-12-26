"""Offline replay check for the three-step verification.json exercise."""
import hashlib
import json
from pathlib import Path
import sqlite3
import sys


def check(root):
    plan = json.loads(Path(__file__).with_name("verification.json").read_text(encoding="utf-8"))
    db = sqlite3.connect((root / "ledger.sqlite").resolve().as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("BEGIN")
    accepted = {}
    for task in plan:
        key = task["id"]
        row = db.execute("SELECT * FROM tasks WHERE id=?", (key,)).fetchone()
        if not row or row["state"] != "accepted":
            raise ValueError(f"{key}: needs review")
        folder = root / row["run"]
        request = json.loads((folder / "input.json").read_text(encoding="utf-8"))
        if request["task"] != task:
            raise ValueError(f"{key}: plan mismatch")
        if request["inputs"] != {k: accepted[k] for k in task.get("needs", [])}:
            raise ValueError(f"{key}: input differs from accepted upstream output")
        data = (folder / "output.txt").read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        event = db.execute("SELECT 1 FROM events WHERE task=? AND run=? AND sha=? "
                           "AND state='accepted'", (key, row["run"], sha)).fetchone()
        if not event or sha != row["sha"]:
            raise ValueError(f"{key}: artifact or receipt mismatch")
        accepted[key] = {"sha256": sha, "text": data.decode("utf-8")}
        print(key, row["worker"], sha[:12], "verified")
    print("3 accepted artifacts and 3 dependency edges verified. Content needs human review.")


if __name__ == "__main__":
    try:
        check(Path(".relay"))
    except (OSError, KeyError, ValueError, sqlite3.Error) as exc:
        sys.exit(str(exc))
