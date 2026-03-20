# Architecture Overview

## System Shape

This project is a non-live Polymarket copy-trading intelligence prototype built in phases. It is designed to analyze, simulate, review, and explain trading workflows without ever placing a real external order.

Core layers:

- `app/api`: FastAPI routes grouped by domain
- `app/models`: SQLAlchemy persistence models for analytics, execution, review, and safety artifacts
- `app/services`: business services for scoring, simulation, paper trading, diagnostics, execution boundaries, readiness, and safety review
- `app/demo`: deterministic reviewer-facing scenario summaries built on seeded data
- `app/db`: session management, model imports, and seed data

## Phase Evolution

1. Phase 1 built analytics, monitoring, storage, and control APIs.
2. Phase 1.5 added deterministic signal simulation.
3. Phase 2 added approval workflow and paper trading artifacts.
4. Phase 2.5 added portfolio analytics and diagnostics.
5. Phase 3 added execution boundaries and signer isolation.
6. Phase 3.5 added venue adapter contracts and stub lifecycle tracking.
7. Phase 4 added readiness reviews, connector profiles, guardrails, and config audit logs.
8. Phase 4.5 added threat models, deployment checklists, runbooks, and security review reports.
9. Phase 5 adds demo flow, documentation, diagrams, and reviewer-facing packaging.

## Key Design Boundaries

- Simulation is analytical, not executable.
- Paper trading is internal state mutation, not venue execution.
- Dry-run execution is boundary validation and audit logging, not a live connector.
- Venue stub execution is deterministic lifecycle modeling, not real venue interaction.
- Readiness and safety review layers are review-only and cannot activate live trading.

## Data Flow Summary

1. Trader activity is stored as `trader_trades`.
2. Rules generate `trade_signals`.
3. Signals can be evaluated into `simulated_trades`.
4. Approved signals can create `paper_orders`, `paper_fills`, and `paper_positions`.
5. Portfolio analytics aggregate paper state into diagnostics and attribution.
6. Execution requests can be routed to dry-run or stub-only venue boundaries.
7. Readiness and safety-review services inspect that state and generate review artifacts.
