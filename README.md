# Polymarket Copy Trading Intelligence System

## Overview

This project is a safety-oriented prototype for a copy-trading intelligence system inspired by Polymarket-style workflows.

It is intentionally non-live.

The codebase focuses on:

- analytics and monitoring
- deterministic simulation
- approval workflow and paper trading
- execution boundaries and venue stubs
- readiness and guardrail checks
- operational safety review artifacts
- real-data shadow mode with virtual capital
- demo and presentation support
- optional Telegram read-only monitoring
- internal server-rendered control panel UI

It does not place real orders, sign transactions, submit external orders, call live venues, or automate live trading.

## Problem Statement

Copy trading is risky because it can make someone else’s behavior look safer and more repeatable than it really is. Latency, slippage, approval errors, configuration drift, operational mistakes, and missing guardrails can all create losses or unsafe automation.

This project treats that risk seriously. Instead of jumping straight to execution, it builds the system in phases so each layer can be reviewed before the next one is added.

## Why The System Is Intentionally Non-Live

- no real connector exists
- no wallet signer exists
- no private key handling exists
- no external venue network calls are made
- no review artifact can activate live trading
- no stub or dry-run path can place an external order

## Architecture By Phase

1. Phase 1: analytics, monitoring, storage, and control APIs
2. Phase 1.5: deterministic simulation with latency/slippage approximations
3. Phase 2: approval workflow and internal paper execution artifacts
4. Phase 2.5: portfolio analytics, attribution, and diagnostics
5. Phase 3: execution boundary and signer isolation
6. Phase 3.5: venue adapter contracts and stub lifecycle
7. Phase 4: readiness reviews, connector profiles, guardrails, and config audits
8. Phase 4.5: threat models, deployment checklists, runbooks, and security reviews
9. Phase 5: demo support, docs, diagrams, and developer ergonomics
10. Phase 5.5: real-data shadow mode foundation with public-data ingestion, virtual account state, and configurable copy sizing
11. Phase 5.6: explainable trader selection, rotation, and active-follow-set management
12. Phase 5.7: historical replay using the same shadow-mode, sizing, risk, and trader-selection logic
13. Phase 5.8: live shadow runner for scheduled non-live ingestion, selection, follow processing, snapshotting, and runner visibility
14. Phase 5.9: position lifecycle and legacy-position exit policy handling after trader rotation

## Module Layout

- `app/api`: FastAPI routes
- `app/core`: settings, enums, logging
- `app/db`: sessions, seed data, model imports
- `app/demo`: deterministic reviewer-facing demo scenarios
- `app/integrations/polymarket`: read-only Polymarket public-data clients and ingestion services
- `app/integrations/telegram`: optional read-only Telegram bot, formatter, and handlers
- `app/models`: SQLAlchemy persistence models
- `app/schemas`: Pydantic request and response models
- `app/services`: domain services and review logic
- `docs`: architecture, walkthrough, API, security, and presentation material
- `tests`: pytest coverage

## Data Flow

1. Traders and markets are stored.
2. Read-only public Polymarket data can be ingested for markets and tracked wallets.
3. Trader trades are normalized into internal records.
4. Rules create signals.
5. Signals can be simulated.
6. Approved signals can create paper orders, fills, and positions.
7. Shadow mode can evaluate tracked-wallet trades against active sizing/risk config and record only virtual-account effects.
8. Paper and shadow state roll into portfolio diagnostics.
9. Execution requests can be routed to dry-run or venue stub paths.
10. Readiness, guardrail, threat, checklist, and security-review layers inspect that state.
11. Demo endpoints summarize the seeded flows for reviewers.
12. Optional Telegram commands can summarize the same non-live state for mobile monitoring.

## Real-Data Shadow Mode

Real-data shadow mode means:

- market and tracked-wallet inputs may come from real public Polymarket data
- follow evaluation still stays entirely internal
- capital changes are recorded only in a virtual account and virtual ledger
- resulting orders and positions are still paper artifacts

What is still intentionally non-live:

- no authenticated trading endpoints
- no wallet signing
- no private key handling
- no external order submission path
- no automatic live connector activation

Key shadow-mode endpoints:

- `GET /api/shadow/account`
- `GET /api/shadow/account/snapshots`
- `GET /api/shadow/account/ledger`
- `GET /api/shadow/config`
- `PATCH /api/shadow/config/portfolio`
- `PATCH /api/shadow/config/risk`
- `PATCH /api/shadow/config/copytrade`
- `GET /api/shadow/sync/status`
- `POST /api/shadow/sync/run`
- `GET /api/shadow/tracked-wallets`

Current sizing modes:

- `fixed_amount`
- `portfolio_pct`
- `source_position_pct`
- `capped_hybrid`

## Trader Selection And Rotation

Shadow mode can now use an explainable trader-selection layer before follow decisions are allowed.

What it does:

- scores tracked traders using recent performance, recency, drawdown, and shadow relevance
- ranks traders deterministically
- keeps only the top-N eligible traders in the active follow set
- moves others to watchlist / disabled / ignored with stored reasons
- records state transitions as rotation events

State meanings:

- `active`: can feed shadow follow decisions
- `watchlist`: still monitored, but not followed
- `disabled`: explicitly blocked because the current profile considers the trader unsafe or weak
- `ignored`: not part of the current tracked-follow universe

High-level scoring inputs:

- `roi_7d` / `roi_30d`
- `win_rate_7d` / `win_rate_30d`
- `recent_trade_count`
- staleness based on `last_trade_at`
- approximate trader drawdown
- shadow paper-performance relevance when available
- average signal delay usefulness
- simple category specialization concentration

Selection endpoints:

- `GET /api/shadow/selection/profile`
- `PATCH /api/shadow/selection/profile`
- `GET /api/shadow/selection/states`
- `GET /api/shadow/selection/states/{trader_id}`
- `GET /api/shadow/selection/events`
- `POST /api/shadow/selection/evaluate`

This remains fully explainable and non-live. The selection engine only gates paper/shadow follow decisions. It does not place orders and does not use AI or opaque models.

## Position Lifecycle And Exit Policy

Trader rotation creates a real bookkeeping problem: a trader can leave the active follow set while an older paper/shadow position is still open.

This layer makes that state explicit instead of leaving those positions mixed together.

Lifecycle meanings:

- `active_follow`: opened while the source trader was still in the active follow set
- `legacy`: the source trader is no longer active, but the position remains open
- `closing`: reserved for in-progress non-live close handling
- `closed`: the position was closed by paper/shadow exit policy logic
- `forced_closed`: the position was closed because a force-close rule applied

Behavior:

- when a trader rotates out of the active follow set, matching open positions are marked `legacy`
- legacy positions stay visible, but they cannot receive additive follow actions
- exit policy evaluation stays deterministic and non-live
- closing still happens only through paper/shadow artifacts and virtual-account updates

Supported legacy exit modes:

- `hold_until_resolution`
- `immediate_shadow_close`
- `timed_exit`
- `pnl_threshold`
- `risk_forced`

Position lifecycle endpoints:

- `GET /api/shadow/exit-policy`
- `PATCH /api/shadow/exit-policy`
- `GET /api/shadow/positions/lifecycle`
- `GET /api/shadow/positions/lifecycle/{position_id}`
- `GET /api/shadow/positions/legacy`
- `GET /api/shadow/positions/exit-events`
- `POST /api/shadow/positions/evaluate-exit-policy`

Evaluation outputs now distinguish:

- `active_follow_pnl`
- `legacy_position_pnl`
- `legacy_position_count`
- `forced_close_count`
- `legacy_hold_count`

This remains strictly non-live. Legacy exit handling only updates paper positions, paper fills, and the virtual account. It does not submit external orders.

## Historical Replay

Historical replay lets the system process tracked historical trades over a chosen time window and evaluate:

- trader selection / rotation changes
- active-only follow behavior
- shadow sizing decisions
- risk rejections and halt behavior
- virtual account, ledger, and final equity outcomes

How replay differs from live shadow mode:

- replay runs over a fixed historical window
- events are processed in explicit time order
- the system records replay runs, replay events, and replay results
- execution still stays paper-only and non-live

Replay endpoints:

- `POST /api/shadow/replay/run`
- `GET /api/shadow/replay/runs`
- `GET /api/shadow/replay/runs/{id}`
- `GET /api/shadow/replay/runs/{id}/events`
- `GET /api/shadow/replay/runs/{id}/results`

Minimal replay example:

```bash
curl -X POST http://127.0.0.1:8000/api/shadow/replay/run \
  -H "Content-Type: application/json" \
  -d '{
    "from_time": "2026-03-19T00:00:00+00:00",
    "to_time": "2026-03-20T00:00:00+00:00",
    "reset_virtual_account_before_run": true,
    "run_name": "manual-replay"
  }'
```

Replay outputs to inspect:

- replay run status and summary
- ordered replay events
- final replay result
- virtual account state after the run

This is still intentionally non-live. Replay uses real or recorded historical inputs, but it never signs, never submits external orders, and never turns into live execution.

## Evaluation And Comparison

This layer helps a solo operator answer a practical question: which replay or shadow setup actually looks better once you compare pnl, drawdown, churn, and risk friction side by side.

It supports:

- single replay summaries
- shadow-period summaries
- replay-vs-replay comparisons
- baseline-vs-candidate config comparisons
- simple explainable recommendation hints

Supported strategy-tuning metrics include:

- `final_equity`
- `realized_pnl`
- `unrealized_pnl`
- `pnl_pct`
- `max_drawdown_pct`
- `win_rate`
- `total_followed_trades`
- `total_skipped_trades`
- `total_risk_rejections`
- `total_rotation_events`
- `average_position_size`
- `average_exposure`
- `halt_triggered_count`
- `active_trader_churn`
- top / worst contributing traders

Evaluation endpoints:

- `POST /api/shadow/evaluation/replay-summary`
- `POST /api/shadow/evaluation/shadow-summary`
- `POST /api/shadow/evaluation/compare-runs`
- `POST /api/shadow/evaluation/compare-configs`
- `GET /api/shadow/evaluation/reports`
- `GET /api/shadow/evaluation/reports/{id}`
- `GET /api/shadow/evaluation/latest`

How to interpret the outputs:

- replay comparisons are better for controlled historical A/B checks
- live shadow summaries are better for understanding how the current continuous setup has behaved over a recent window
- config comparison is summary-oriented, not automated optimization
- recommendation hints are deliberately explainable and conservative, not AI-generated decisions

## Live Shadow Runner

The live shadow runner is the continuous non-live counterpart to replay.

What it does:

- periodically ingests public market and tracked-wallet data
- periodically evaluates trader selection / rotation
- periodically processes shadow follow decisions
- periodically snapshots the virtual account
- records runner state, cycles, and runner events
- can trigger existing Telegram alerting when runner problems appear

How it differs from replay:

- replay runs a fixed historical window once
- the live shadow runner keeps polling on an interval
- both stay strictly paper-only and non-live

Runner endpoints:

- `GET /api/shadow/runner/status`
- `POST /api/shadow/runner/run-once`
- `POST /api/shadow/runner/start`
- `POST /api/shadow/runner/pause`
- `POST /api/shadow/runner/resume`
- `GET /api/shadow/runner/cycles`
- `GET /api/shadow/runner/cycles/{id}`
- `GET /api/shadow/runner/events`

Useful runner config:

```bash
POLYMARKET_INGESTION_ENABLED=true
SHADOW_RUNNER_ENABLED=false
SHADOW_RUNNER_INTERVAL_SECONDS=60
SHADOW_RUNNER_SELECTION_INTERVAL_CYCLES=1
SHADOW_RUNNER_SNAPSHOT_INTERVAL_CYCLES=1
SHADOW_RUNNER_SUMMARY_NOTIFICATION_INTERVAL_MINUTES=30
```

Typical local flow:

1. Start the API with `make dev`
2. Run one cycle manually with `POST /api/shadow/runner/run-once`
3. Check `GET /api/shadow/runner/status`
4. Inspect `GET /api/shadow/runner/cycles` and `GET /api/shadow/runner/events`
5. If you want the loop behavior, call `POST /api/shadow/runner/start`

This still remains strictly non-live:

- data can be real and public
- follow logic can run continuously
- execution remains paper-only
- there is still no signer, no private key handling, and no external order submission path

## Self-Monitoring Endpoints

For self-use monitoring, the API now exposes compact aggregated views:

- `GET /api/self/overview`
- `GET /api/self/recent`

`/api/self/overview` is a concise operator-facing summary of:

- system health and control state
- recent signal counts
- active / watchlist trader counts
- legacy position count and recent exit-policy activity
- open position and pnl summary
- virtual account summary when shadow mode is configured
- execution issue counts
- latest readiness / checklist / security-review status
- latest evaluation status and recent config-comparison hint when available
- whether the current state likely needs attention

`/api/self/recent` is a short recent timeline across layers, including:

- signal approval / rejection / skip events
- execution rejected / dry_run_completed / stub_submitted
- paper fills
- shadow virtual-ledger activity
- legacy-position exit events
- trader rotation events
- evaluation completion and config-comparison activity
- readiness warning / fail
- security review warning / fail
- system health issues

## Internal Control Panel

The project now includes a minimal internal control panel at:

- `GET /ui`

This UI is meant for one local/private operator. It is not a public product UI, and it does not add any new trading behavior.

Implementation constraints:

- FastAPI routes under `/ui/*`
- server-rendered HTML
- Jinja2 templates
- minimal CSS only
- no React / Vue / SPA state layer

Available pages:

- `/ui`
  Quick dashboard for runner state, virtual account summary, active trader count, legacy position count, latest evaluation, and recent alerts.
- `/ui/runner`
  Shows runner status and recent cycles, with buttons for run once / start / pause / resume.
- `/ui/account`
  Shows the virtual account, active-follow positions, legacy positions, recent ledger entries, and recent exit events.
- `/ui/traders`
  Shows trader selection grouped into active / watchlist / disabled / ignored, plus recent rotation events.
- `/ui/config`
  Lets you edit portfolio, risk, copytrade, selection-profile, and exit-policy config with simple JSON textareas.
- `/ui/evaluation`
  Shows replay runs, evaluation reports, config-comparison summaries, and simple forms for replay and config-comparison actions.

Notes:

- the UI reuses existing services and APIs instead of duplicating trading logic
- it is intended to replace ad-hoc `curl` for common local operations
- it remains strictly non-live and internal-only

## Demo Walkthrough

Start with:

- `GET /api/demo/overview`

Then explore:

- `GET /api/demo/scenarios/signal_to_simulation`
- `GET /api/demo/scenarios/approval_to_paper_execution`
- `GET /api/demo/scenarios/portfolio_diagnostics`
- `GET /api/demo/scenarios/execution_boundary_and_stub_lifecycle`
- `GET /api/demo/scenarios/readiness_and_guardrails`
- `GET /api/demo/scenarios/operational_safety_review`

These are read-only summaries over seeded data.

## Local Setup

1. Create an environment and install dependencies:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
```

2. Copy local defaults:

```bash
cp .env.example .env
```

3. Run migrations:

```bash
alembic upgrade head
```

4. Seed data:

```bash
python -m app.db.seed
```

Optional manual shadow sync stays non-live. After the API is running, you can trigger it with:

```bash
curl -X POST http://127.0.0.1:8000/api/shadow/sync/run
```

5. Start the API:

```bash
uvicorn app.main:app --reload
```

## Developer Ergonomics

Useful targets:

- `make migrate`
- `make seed`
- `make dev`
- `make test`
- `make lint`
- `make demo`
- `make telegram-bot`

Optional helper:

```bash
bash scripts/dev_check.sh
```

Runner note:

- the scheduled runner is controlled through the `/api/shadow/runner/*` endpoints
- it is intended for local self-use, not distributed production scheduling

## Telegram Monitoring

Telegram support in this phase is read-only and optional.

It is designed for a solo operator who wants quick mobile visibility without exposing raw JSON or config-like wording.

Normal usage is now button-first:

- `/start` opens the main menu
- inline buttons drive overview, alerts/recent, positions, signals, execution, and safety views
- list views can jump into detail views
- most screens include refresh and back-to-menu actions
- typed commands still work, but they are no longer required for normal mobile use

Available commands:

- `/start`
- `/help`
- `/overview`
- `/alerts`
- `/recent`
- `/positions`
- `/signals`
- `/signal <id>`
- `/execution`
- `/execution <id>`
- `/safety`

Main menu actions:

- `📍 目前狀態`
- `🔔 最近提醒`
- `📦 持倉`
- `📡 訊號`
- `⚙️ Execution`
- `🛡️ 安全狀態`

Configuration:

```bash
TELEGRAM_BOT_TOKEN=<your_bot_token>
TELEGRAM_ALLOWED_CHAT_IDS=123456789,987654321
TELEGRAM_POLL_TIMEOUT_SECONDS=20
```

Notes:

- if `TELEGRAM_BOT_TOKEN` is empty, the bot stays disabled
- if `TELEGRAM_ALLOWED_CHAT_IDS` is set, only those chats can query the bot
- the bot is monitoring-only in this phase
- it does not approve signals, change control state, or trigger any execution path
- button navigation is still strictly read-only
- `/overview` can include virtual-account state
- `/alerts` and `/recent` can include shadow-mode activity
- `/overview` can also summarize active/watchlist trader counts
- `/overview` may lightly mention legacy positions or recent force-close activity when that matters
- `/overview` may show the latest replay status when a replay has been run
- `/overview` may show the latest evaluation summary and recent config-comparison hint
- `/overview` may also show the current shadow runner status

## Telegram Proactive Alerts

The Telegram layer can also send proactive alerts for a small set of important events.

First-version alert coverage:

- system health not ok
- execution request rejected
- security review with critical findings
- connector health not ok
- emergency stop active

Anti-spam behavior:

- id-based events such as rejected execution requests are sent once
- state-based alerts such as system-health failure use a cooldown window
- different dedupe keys still notify independently
- the system intentionally does not notify on every signal, venue update, or paper-state change

Configuration:

```bash
TELEGRAM_ALERTS_ENABLED=false
TELEGRAM_ALERT_POLL_INTERVAL_SECONDS=60
TELEGRAM_ALLOWED_CHAT_IDS=123456789
```

Run the alert loop separately:

```bash
make telegram-alerts
```

Notes:

- alerts only send to configured `TELEGRAM_ALLOWED_CHAT_IDS`
- if Telegram config is absent, the alert loop stays inactive
- alerts remain monitoring-only and non-live
- Telegram overview and alerts now use the same self-monitoring aggregation layer as `/api/self/overview` and `/api/self/recent`

Run it separately from the API:

```bash
make telegram-bot
```

The Telegram bot uses existing internal services and existing non-live artifacts. It does not add any live trading capability.

## Testing

Preferred verification command on this machine:

```bash
.venv312/bin/python -m pytest -q
```

The default local `python` is Python 3.13 and its pytest startup was unstable earlier in development, so verification has been done with a local Python 3.12 environment.

## Documentation Map

- [Architecture](docs/architecture.md)
- [Demo Walkthrough](docs/demo_walkthrough.md)
- [API Overview](docs/api_overview.md)
- [Security Posture](docs/security_posture.md)
- [Project Story](docs/project_story.md)
- [Interview Talking Points](docs/interview_talking_points.md)
- [Defense Talking Points](docs/defense_talking_points.md)
- [System Overview Diagram](docs/diagrams/system_overview.md)
- [Phase Evolution Diagram](docs/diagrams/phase_evolution.md)
- [Request Lifecycle Diagram](docs/diagrams/request_lifecycle.md)

## Non-Goals

- real Polymarket integration
- wallet signing
- private key handling
- external venue calls
- autonomous live execution
- AI/LLM decision making
- frontend application
- Telegram mutation commands

## Security Posture Summary

This repository is structured around explicit safety boundaries:

- simulation is separate from paper execution
- paper execution is separate from execution boundaries
- execution boundaries are separate from venue stubs
- venue stubs are separate from readiness and safety review layers
- review artifacts do not enable execution

The project is useful as a prototype because it makes those boundaries explicit in code, APIs, tests, and documentation.

## Future Work

Any future work toward real execution would still require:

- a separately reviewed live connector
- a real signer design and secret-management plan
- stricter operator auth and approval controls
- deployment hardening and environment isolation
- rollback drills and incident-response validation
- explicit governance beyond the current non-live phases
