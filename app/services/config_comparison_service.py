from __future__ import annotations

import json
from statistics import fmean
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.evaluation import ConfigComparisonRun
from app.schemas.shadow import CompareConfigsRequest, ConfigComparisonRunResponse
from app.services.evaluation_service import EvaluationService


class ConfigComparisonService:
    """Explainable baseline-vs-candidate comparison over replay-backed summaries."""

    def __init__(self, db: Session):
        self.db = db
        self.evaluation = EvaluationService(db)

    def compare(self, payload: CompareConfigsRequest) -> ConfigComparisonRunResponse:
        baseline = self._aggregate_runs("baseline", payload.baseline_run_ids)
        candidate = self._aggregate_runs("candidate", payload.candidate_run_ids)
        winners = {
            "better_pnl": self._winner("higher", baseline["metrics"]["pnl_pct"], candidate["metrics"]["pnl_pct"]),
            "lower_drawdown": self._winner(
                "lower",
                baseline["metrics"]["max_drawdown_pct"],
                candidate["metrics"]["max_drawdown_pct"],
            ),
            "lower_risk_rejections": self._winner(
                "lower",
                baseline["metrics"]["total_risk_rejections"],
                candidate["metrics"]["total_risk_rejections"],
            ),
            "more_stable": self._winner(
                "lower",
                baseline["metrics"]["active_trader_churn"] + baseline["metrics"]["max_drawdown_pct"],
                candidate["metrics"]["active_trader_churn"] + candidate["metrics"]["max_drawdown_pct"],
            ),
        }
        comparison_summary = {
            "baseline": baseline,
            "candidate": candidate,
            "winners": winners,
            "recommendation_hint": self._hint(winners),
        }
        row = ConfigComparisonRun(
            name=payload.name or "Config Comparison",
            baseline_config_json=json.dumps(payload.baseline_config),
            candidate_config_json=json.dumps(payload.candidate_config),
            replay_run_ids_json=json.dumps(
                {
                    "baseline": payload.baseline_run_ids,
                    "candidate": payload.candidate_run_ids,
                }
            ),
            comparison_summary_json=json.dumps(comparison_summary),
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        return self._to_response(row)

    def list_runs(self) -> list[ConfigComparisonRunResponse]:
        rows = list(
            self.db.scalars(select(ConfigComparisonRun).order_by(ConfigComparisonRun.created_at.desc(), ConfigComparisonRun.id.desc())).all()
        )
        return [self._to_response(item) for item in rows]

    def latest(self) -> ConfigComparisonRunResponse | None:
        row = self.db.scalar(select(ConfigComparisonRun).order_by(ConfigComparisonRun.created_at.desc(), ConfigComparisonRun.id.desc()))
        if row is None:
            return None
        return self._to_response(row)

    def _aggregate_runs(self, label: str, run_ids: list[int]) -> dict[str, Any]:
        subjects = [self.evaluation.compute_replay_summary(run_id) for run_id in run_ids]
        if not subjects:
            return {
                "label": label,
                "run_ids": [],
                "metrics": self._empty_metrics(),
                "top_contributing_traders": [],
                "worst_contributing_traders": [],
            }
        aggregated_metrics: dict[str, float] = {}
        metric_names = list(subjects[0]["metrics"].keys())
        for metric_name in metric_names:
            aggregated_metrics[metric_name] = round(fmean(float(item["metrics"][metric_name]) for item in subjects), 6)
        return {
            "label": label,
            "run_ids": run_ids,
            "metrics": aggregated_metrics,
            "top_contributing_traders": subjects[0]["top_contributing_traders"],
            "worst_contributing_traders": subjects[0]["worst_contributing_traders"],
        }

    def _winner(self, direction: str, baseline_value: float, candidate_value: float) -> str:
        if baseline_value == candidate_value:
            return "tie"
        if direction == "higher":
            return "candidate" if candidate_value > baseline_value else "baseline"
        return "candidate" if candidate_value < baseline_value else "baseline"

    def _hint(self, winners: dict[str, str]) -> str:
        if winners["better_pnl"] == "candidate" and winners["lower_drawdown"] in {"candidate", "tie"}:
            return "candidate 這組看起來比較有機會，至少報酬和回撤沒有一起變醜。"
        if winners["better_pnl"] == "baseline" and winners["more_stable"] == "baseline":
            return "baseline 目前還比較穩，candidate 沒有明顯贏過它。"
        return "兩組各有取捨，別只看單一指標就下結論。"

    def _empty_metrics(self) -> dict[str, float]:
        return {
            "final_equity": 0.0,
            "realized_pnl": 0.0,
            "unrealized_pnl": 0.0,
            "pnl_pct": 0.0,
            "max_drawdown_pct": 0.0,
            "win_rate": 0.0,
            "total_followed_trades": 0.0,
            "total_skipped_trades": 0.0,
            "total_risk_rejections": 0.0,
            "total_rotation_events": 0.0,
            "average_position_size": 0.0,
            "average_exposure": 0.0,
            "halt_triggered_count": 0.0,
            "active_trader_churn": 0.0,
        }

    def _to_response(self, row: ConfigComparisonRun) -> ConfigComparisonRunResponse:
        return ConfigComparisonRunResponse(
            id=row.id,
            name=row.name,
            baseline_config=self._loads(row.baseline_config_json),
            candidate_config=self._loads(row.candidate_config_json),
            replay_run_ids=self._loads(row.replay_run_ids_json),
            comparison_summary=self._loads(row.comparison_summary_json),
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def _loads(self, value: str | None) -> dict[str, Any]:
        if not value:
            return {}
        return json.loads(value)
