from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DemoScenarioDefinition:
    name: str
    title: str
    summary: str


SCENARIOS: tuple[DemoScenarioDefinition, ...] = (
    DemoScenarioDefinition(
        name="signal_to_simulation",
        title="Signal To Simulation",
        summary="Shows how a seeded trader trade becomes a monitored signal and then a deterministic simulated trade result.",
    ),
    DemoScenarioDefinition(
        name="approval_to_paper_execution",
        title="Approval To Paper Execution",
        summary="Shows the review path from approved signal into paper order, fill, and paper position artifacts.",
    ),
    DemoScenarioDefinition(
        name="portfolio_diagnostics",
        title="Portfolio Diagnostics",
        summary="Shows how seeded paper activity rolls up into portfolio snapshots, diagnostics, and attribution outputs.",
    ),
    DemoScenarioDefinition(
        name="execution_boundary_and_stub_lifecycle",
        title="Execution Boundary And Stub Lifecycle",
        summary="Shows execution requests, venue-order lifecycle tracking, and the deterministic stub connector boundary.",
    ),
    DemoScenarioDefinition(
        name="readiness_and_guardrails",
        title="Readiness And Guardrails",
        summary="Shows connector profiles, environment guardrails, readiness reports, and config audit logs that keep the system non-live.",
    ),
    DemoScenarioDefinition(
        name="operational_safety_review",
        title="Operational Safety Review",
        summary="Shows threat-model entries, deployment checklists, runbooks, and security review reports for safety-oriented review.",
    ),
)
