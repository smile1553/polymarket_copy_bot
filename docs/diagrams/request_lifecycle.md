# Request Lifecycle

```mermaid
flowchart TD
    trade[Trader Trade] --> signal[Signal]
    signal --> sim[Simulation Result]
    signal --> approve[Approval Decision]
    approve --> paper[Paper Execution]
    paper --> portfolio[Portfolio Analytics]

    approve --> execReq[Execution Request]
    execReq --> preflight[Preflight Validation]
    preflight --> dryrun[Dry Run]
    preflight --> stub[Venue Stub Submission]
    stub --> venueOrder[Venue Order + Events]

    venueOrder --> readiness[Readiness / Guardrails]
    readiness --> threat[Threat Model]
    readiness --> checklist[Deployment Checklist]
    readiness --> review[Security Review]
```
