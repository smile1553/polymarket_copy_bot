# API Overview

## Major Route Groups

- `/api/system`
  Health and control-state inspection.

- `/api/traders`
  Trader registration, lookup, and ranking.

- `/api/signals`
  Signal listing, detail, approval, and rejection.

- `/api/simulation`
  Deterministic latency/slippage simulation results.

- `/api/paper`
  Paper orders, fills, positions, and approval history.

- `/api/portfolio`
  Portfolio summaries, snapshots, drawdown, attribution, and diagnostics.

- `/api/execution`
  Execution requests, venue stub lifecycle, connector profiles, guardrails, readiness, safety review artifacts, and runbooks.

- `/api/demo`
  Reviewer-friendly seeded walkthrough endpoints.

## Phase 5 Discoverability Notes

- Demo endpoints exist to shorten review time.
- Execution endpoints are grouped around non-live boundary management and review.
- Safety-review endpoints exist only to inspect posture and artifacts, not to activate behavior.
