from pydantic import BaseModel


class DemoScenarioSummary(BaseModel):
    name: str
    title: str
    summary: str


class DemoScenarioResponse(DemoScenarioSummary):
    details: dict[str, object]


class DemoOverviewResponse(BaseModel):
    title: str
    summary: str
    scenarios: list[DemoScenarioSummary]
    counts: dict[str, int]
