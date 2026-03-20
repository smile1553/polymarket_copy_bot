# Interview Talking Points

## Project Framing

- Built a phased FastAPI and SQLAlchemy system for copy-trading intelligence with explicit non-live boundaries.
- Treated execution as a safety problem, not just an integration problem.

## Technical Decisions

- Used SQLAlchemy models and Alembic from the start so each phase could persist and expose artifacts cleanly.
- Kept simulation, paper trading, dry-run execution, and venue stub lifecycle as distinct layers.
- Added readiness, guardrails, and safety-review artifacts before any hypothetical real connector work.

## Good Discussion Topics

- why simulation and paper execution are separate
- why review artifacts should be persisted
- how to prevent accidental scope creep into live trading
- why deterministic stubs are useful for operational review
- how phased development reduces risk in systems with safety-sensitive boundaries
