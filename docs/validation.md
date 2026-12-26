# CLI validation · v0.2

The [exercise](../examples/verification.json) uses synthetic data and one deliberately misleading memo. It tests a review workflow. A single example cannot establish that a team outperforms a single model or saves money.

## Live handoff on macOS

| Stage | Client | Observed result | Time |
|---|---|---|---|
| Draft | Codex CLI 0.180.0-alpha.5.1, gpt-6.1-terra | Correctly reported 60/80 and 45/60 as 75% | 28 s |
| Audit, first attempt | Claude Code 2.1.358, configured default | Timed out. No deliverable. Downstream remained blocked. | 180 s |
| Audit, second attempt | Claude Code, Sonnet alias via local routing | Correctly rejected 75% of invitees and calculated 45/80 = 56.25% | 49 s |
| Final | Codex CLI, gpt-6-luna | Included all three fractions, percentages and the limit on inferring effectiveness | 28 s |

Elapsed times come from the ledger's start and delivery or timeout timestamps, excluding operator review. The timeout is included. After checking the first attempt, the operator explicitly authorized one text-only retry. Claude Code reported a client-side alias. The routed provider identity was not independently verified.

All three delivered outputs were reviewed. The [replay check](../examples/check_handoff.py) confirmed three accepted artifacts and three dependency edges. It compares each downstream input against the accepted upstream text and digest. It does not judge factual correctness.

## Gemini CLI coverage

The installed Google Gemini CLI 0.74.1 reached a local loopback test service with a synthetic task and returned the expected fixture text via the adapter. A live request lacked authentication (exit 41). No Google-hosted inference is claimed. The live exercise above used Codex for the final stage.

## Reproduce

Run `python3 -B -m unittest discover -s tests -v` for deterministic checks including CLI fixtures, invalid responses, stale evidence, timeouts, concurrent claims and handoff tampering. Follow the [operator guide](cli.md) for a live run. Live client tests are opt-in and may consume quota. Never publish raw client logs or credentials.
