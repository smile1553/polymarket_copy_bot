# Demo Walkthrough

## Purpose

The demo flow is designed for reviewers, professors, interviewers, and maintainers who want to understand the system quickly from seeded data.

All demo endpoints are read-only and deterministic.

## Suggested Walkthrough

1. Open `GET /api/demo/overview`
   This gives a seeded system summary and the available named scenarios.

2. Open `GET /api/demo/scenarios/signal_to_simulation`
   This shows how a source trade becomes a signal and a simulated trade result.

3. Open `GET /api/demo/scenarios/approval_to_paper_execution`
   This shows the approval path into paper order, fill, and position state.

4. Open `GET /api/demo/scenarios/portfolio_diagnostics`
   This shows portfolio snapshots, diagnostics, and attribution artifacts.

5. Open `GET /api/demo/scenarios/execution_boundary_and_stub_lifecycle`
   This shows execution requests, venue orders, and stub lifecycle events.

6. Open `GET /api/demo/scenarios/readiness_and_guardrails`
   This shows connector profiles, environment guardrails, readiness reports, and config audit logs.

7. Open `GET /api/demo/scenarios/operational_safety_review`
   This shows threat model entries, deployment checklists, runbooks, and security review reports.

## Reviewer Notes

- The project is intentionally non-live.
- Seeded data is meant to make system behavior inspectable, not to simulate real trading performance claims.
- Demo scenarios summarize existing seeded entities; they do not create new trading state.
