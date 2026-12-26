# CLI validation · v0.2

The [exercise](../examples/verification.json) uses synthetic data and one deliberately misleading memo. It tests a review workflow. A single example cannot establish that a team outperforms a single model or saves money.

## Three-client run on macOS

A fresh run used all three clients below. The IDs are the first 12 characters of each output SHA-256. Times exclude operator review and login.

| Stage | Client and requested model | Seconds | Receipt |
|---|---|---:|---|
| Draft | Codex, gpt-6.1-terra | 50 | a5a8ee51f286 |
| Audit | Claude Code, locally routed Sonnet alias | 32 | 2d568ffb24f3 |
| Final | Antigravity CLI 1.6.4, gemini-4-neon-medium | 23 | 56b3f7accedc |

The audit corrected the memo's denominator. Gemini returned enrollment 60/80 (75%), completion among enrolled participants 45/60 (75%) and completion among invitees 45/80 (56.25%). It correctly declined to infer effectiveness. Its wording about no comparison group should be read as **none reported in the input**. The replay verified all three accepted outputs and all three downstream input links. This checks handoff integrity, not which provider served a routed model.

## Earlier two-client run on macOS

| Stage | Client | Observed result | Time |
|---|---|---|---|
| Draft | Codex CLI 0.180.0-alpha.5.1, gpt-6.1-terra | Correctly reported 60/80 and 45/60 as 75% | 28 s |
| Audit, first attempt | Claude Code 2.1.358, configured default | Timed out. No deliverable. Downstream remained blocked. | 180 s |
| Audit, second attempt | Claude Code, Sonnet alias via local routing | Correctly rejected 75% of invitees and calculated 45/80 = 56.25% | 49 s |
| Final | Codex CLI, gpt-6-luna | Included all three fractions, percentages and the limit on inferring effectiveness | 28 s |

Elapsed times come from the ledger's start and delivery or timeout timestamps, excluding operator review. The timeout is included. After checking the first attempt, the operator explicitly authorized one text-only retry. Claude Code reported a client-side alias. The routed provider identity was not independently verified.

All three delivered outputs were reviewed. The [replay check](../examples/check_handoff.py) confirmed three accepted artifacts and three dependency edges. It compares each downstream input against the accepted upstream text and digest. It does not judge factual correctness.

## Gemini CLI coverage

The installed Google Gemini CLI 0.74.1 reached a local loopback test service with a synthetic task and returned the expected fixture text via the adapter. After an initial unauthenticated request (exit 41), the legacy CLI explicitly declined individual Code Assist access. The successful live Gemini inference above used the separate Antigravity CLI adapter. Live enterprise access through the legacy Gemini CLI remains untested.

## Reproduce

Run `python3 -B -m unittest discover -s tests -v` for deterministic checks including CLI fixtures, invalid responses, stale evidence, timeouts, concurrent claims and handoff tampering. Follow the [operator guide](cli.md) for a live run. Live client tests are opt-in and may consume quota. Never publish raw client logs or credentials.
