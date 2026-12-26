# Relay with Receipts

**v0.2 CLI adapters** · [Run Codex, Claude Code, Antigravity and Gemini CLI](docs/cli.md) · [Live test and limitations](docs/validation.md)

[简体中文](README.zh-CN.md) · [Start with a sample plan](examples/brief.json) · [MIT](LICENSE)

**Give one model a task. Review the exact text it produced. Pass that version to a different model.**

A small Python CLI for people who coordinate multiple model providers and local scripts. The ledger records which output was accepted, what each downstream worker received and where to resume after an interrupted run. Checking status and building the HTML board make zero model calls.

```text
               independent workers              approval required
               ┌─ extract ──────── accepted ──┐
research plan ─┤                              ├─ synthesis ── review
               └─ limitations ──── accepted ──┘
                     each run saves input.json, output.txt and stderr.log
```

## Try it offline

Use Python 3.9+ on macOS or Linux. No dependency install, account or API key required.

```sh
git clone https://github.com/qiyanghong2020/relay-with-receipts.git
cd relay-with-receipts
sh examples/demo.sh
```

The demo runs two deterministic fixtures in a fresh temporary directory, accepts both tutorial outputs and prints a path to a local HTML board. Inspect the two run IDs to trace the draft into the reviewer's input. It leaves the demo directory available for inspection.

## Run your first handoff

Run these commands from the clone. Each working directory holds one plan. Use a fresh directory for another plan and invoke relay.py by absolute path.

```sh
python3 relay.py init examples/brief.json
python3 relay.py run draft --worker writer -- python3 "$PWD/examples/offline.py"
python3 relay.py status --board
```

The status columns are task, role, state, worker label, attempt, run ID and SHA-256. The draft is now **delivered**. The audit is **waiting**. Inspect the output before approving it.

```sh
cat .relay/RUN_ID/output.txt
python3 relay.py accept draft SHA256 --note "Checked the release claim"
python3 relay.py run audit --worker reviewer -- python3 "$PWD/examples/offline.py"
python3 relay.py history
python3 relay.py status --board
```

Replace RUN_ID and SHA256 with the values from status. Open `.relay/board.html` after refreshing. An accepted output that changes on disk is flagged and cannot be passed to a new worker.

## Connect two real models

Start with a fresh plan. The included [adapter](examples/chat.py) expects a trusted Chat Completions endpoint and a text response. Set the full endpoint URL in `RELAY_CHAT_URL` and supply `RELAY_API_KEY` via your environment when needed. The following example assumes a local service with two models. Substitute the names and port your service actually exposes.

```sh
export RELAY_CHAT_URL=http://127.0.0.1:8000/v1/chat/completions
RELAY_MODEL=model-a python3 relay.py run draft --worker model-a -- python3 "$PWD/examples/chat.py"
# Inspect output and accept draft using the command above.
RELAY_MODEL=model-b python3 relay.py run audit --worker model-b -- python3 "$PWD/examples/chat.py"
```

You can change endpoints between runs. The adapter sends the prompt, dependency outputs and feedback to the selected service. Check the data and endpoint first. Real calls may incur fees. Only the caller supplies executable commands. A plan cannot select an executable.

### Bring another CLI

The worker receives a UTF-8 JSON object on stdin with `task`, `inputs` (dependency ID to text and SHA-256) and `feedback`. Write the deliverable as nonempty UTF-8 text to stdout and diagnostics to stderr. Use absolute script paths. The working directory is a new run directory. For tools that emit logs or structured events on stdout, use a wrapper to extract the final answer.

For parallel work, initialize [research.json](examples/research.json) and run `extract` and `limitations` from separate terminals in the same workspace. Accept both before running `synthesis`. Assign the same optional `"resource": "browser"` to tasks that must run one at a time in that ledger.

## Failure and recovery

| Observation | Operator action |
|---|---|
| Output needs changes | `reject TASK SHA --note "specific correction"` returns feedback on the next attempt. |
| Timeout, nonzero exit or empty text | The run becomes uncertain. Inspect the saved files and check for external effects before retrying. |
| Controller crashed | A running claim stays reserved. Verify the process has exited and any shared resource is safe to release. |
| Prior action is safe to repeat | `reconcile TASK RUN retry --note "checked original run"` |
| Action may already have taken effect | Keep it uncertain until the resource is free. Then use `reconcile TASK RUN stop --note "reason"` to hold it. |
| Two unsuccessful attempts | The task is held. Use `resume TASK RUN --note "changed approach"` only after review. History is retained. |

Commands in the table follow `python3 relay.py`. No automatic retries. A timeout (default 600 seconds, override with `--timeout 90` before `--`) targets the local process group. Detached processes, remote jobs and provider charges can continue. Model identity is a caller-provided label. The ledger cannot enforce provider budgets, verify an independent reviewer or undo an external submission.

## How it works

- SQLite transactions serialize claims and enforce exclusive resource names within one local workspace. Independent workers run outside the transaction.
- Each run saves its input and captures output in a separate directory. SQLite stores task state and transition history. The board is a derived snapshot.
- Plans are imported once. An accepted task is final for that plan. Start a fresh workspace for a revised plan.
- Use trusted workers on a single machine. They inherit your environment and filesystem access. A run directory is **not a sandbox**. Keep output small, protect the local ledger and exclude `.relay/` from version control in every project. A checksum detects changed content, not a malicious operator. Keep untrusted submissions out of privileged workers.

## Development and references

Run `python3 -B -m unittest discover -s tests -v`. Tests include concurrent claims, timeout recovery, artifact tampering and two model labels against a local mock HTTP server. See the validation log for the separate live handoff trial.

[Beads](https://github.com/gastownhall/beads) illustrates dependency-aware claims. [Gas Town](https://github.com/gastownhall/gastown) explores persistent multi-agent workspaces. For terminal and worktree workflows, see [Claude Squad](https://github.com/smtg-ai/claude-squad) and [Vibe Kanban](https://github.com/BloopAI/vibe-kanban). For iterative agent loops see [Ralph Orchestrator](https://github.com/mikeyobrien/ralph-orchestrator). Relay is an independent implementation focused on explicit text handoffs. None of these projects are runtime dependencies.
