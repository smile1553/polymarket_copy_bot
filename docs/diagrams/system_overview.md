# System Overview

```mermaid
flowchart TD
    traders[Trader Tracking] --> signals[Trade Signals]
    signals --> sim[Simulation Engine]
    signals --> approvals[Approval Workflow]
    approvals --> paper[Paper Orders / Fills / Positions]
    paper --> analytics[Portfolio Analytics / Diagnostics]

    approvals --> exec[Execution Boundary]
    exec --> venue[Venue Stub Lifecycle]
    exec --> readiness[Readiness / Guardrails]
    readiness --> safety[Threat Model / Checklists / Security Reviews]

    demo[Demo Layer] --> api[FastAPI API]
    analytics --> api
    sim --> api
    paper --> api
    exec --> api
    readiness --> api
    safety --> api
```
