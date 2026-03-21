from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from app.api.deps import DbSession
from app.schemas.shadow import (
    CompareConfigsRequest,
    CopyTradeConfigUpdateRequest,
    ExitPolicyConfigUpdateRequest,
    PortfolioConfigUpdateRequest,
    ReplayRunCreateRequest,
    RiskConfigUpdateRequest,
    TraderSelectionProfileUpdateRequest,
)
from app.services.config_comparison_service import ConfigComparisonService
from app.services.evaluation_service import EvaluationService
from app.services.live_shadow_runner import LiveShadowRunnerService
from app.services.position_lifecycle_service import PositionLifecycleService
from app.services.replay_service import ReplayService
from app.services.self_monitor_service import SelfMonitorService
from app.services.shadow_scheduler import shadow_scheduler
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService

router = APIRouter(prefix="/ui", tags=["ui"], include_in_schema=False)

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[2] / "templates"))


def _render(request: Request, template_name: str, **context: Any) -> HTMLResponse:
    base_context = {
        "request": request,
        "page_title": context.get("page_title", "Control Panel"),
        "flash_message": request.query_params.get("message"),
        "flash_level": request.query_params.get("level", "info"),
    }
    base_context.update(context)
    return templates.TemplateResponse(name=template_name, request=request, context=base_context)


def _redirect(path: str, message: str, *, level: str = "info") -> RedirectResponse:
    query = urlencode({"message": message, "level": level})
    return RedirectResponse(url=f"{path}?{query}", status_code=303)


def _pretty_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _loads_dict(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


@router.get("", response_class=HTMLResponse)
def dashboard(request: Request, db: DbSession) -> HTMLResponse:
    self_monitor = SelfMonitorService(db)
    runner = LiveShadowRunnerService(db).get_state()
    evaluation_latest = EvaluationService(db).latest()
    recent_alerts = [
        item
        for item in self_monitor.get_recent_activity(limit=8).items
        if item.severity in {"warning", "critical"}
    ][:5]
    return _render(
        request,
        "dashboard.html",
        page_title="Dashboard",
        overview=self_monitor.get_overview(),
        runner=runner,
        evaluation_latest=evaluation_latest,
        recent_alerts=recent_alerts,
    )


@router.get("/runner", response_class=HTMLResponse)
def runner_page(request: Request, db: DbSession) -> HTMLResponse:
    service = LiveShadowRunnerService(db)
    return _render(
        request,
        "runner.html",
        page_title="Runner Control",
        runner=service.get_state(),
        cycles=service.list_cycles(),
        events=service.list_events()[:8],
    )


@router.post("/runner/action/{action}")
def runner_action(action: str, db: DbSession) -> RedirectResponse:
    try:
        if action == "run-once":
            state = shadow_scheduler.run_once()
            message = f"已手動跑完一輪，runner 現在是 {state.state.status}。"
        elif action == "start":
            state = shadow_scheduler.start()
            message = f"runner 已啟動，目前狀態 {state.state.status}。"
        elif action == "pause":
            state = shadow_scheduler.pause()
            message = f"runner 已暫停，目前狀態 {state.status}。"
        elif action == "resume":
            state = shadow_scheduler.resume()
            message = f"runner 已恢復，目前狀態 {state.status}。"
        else:
            return _redirect("/ui/runner", "不認得這個 runner 動作。", level="error")
    except Exception as exc:  # noqa: BLE001
        return _redirect("/ui/runner", f"runner 動作失敗：{exc}", level="error")
    return _redirect("/ui/runner", message, level="success")


@router.get("/account", response_class=HTMLResponse)
def account_page(request: Request, db: DbSession) -> HTMLResponse:
    shadow = ShadowTradingService(db)
    lifecycle = PositionLifecycleService(db)
    lifecycle_rows = lifecycle.list_states()
    open_positions = [row for row in lifecycle_rows if row.position.get("status") == "open" and row.lifecycle_state == "active_follow"]
    legacy_positions = [row for row in lifecycle_rows if row.lifecycle_state == "legacy"]
    return _render(
        request,
        "account.html",
        page_title="Shadow Account",
        account=shadow.get_account(),
        open_positions=open_positions,
        legacy_positions=legacy_positions,
        ledger=shadow.list_ledger()[:20],
        exit_events=lifecycle.list_exit_events()[:12],
    )


@router.get("/traders", response_class=HTMLResponse)
def traders_page(request: Request, db: DbSession) -> HTMLResponse:
    service = TraderSelectionService(db)
    grouped = {
        "active": service.list_states(state="active"),
        "watchlist": service.list_states(state="watchlist"),
        "disabled": service.list_states(state="disabled"),
        "ignored": service.list_states(state="ignored"),
    }
    return _render(
        request,
        "traders.html",
        page_title="Trader Selection",
        profile=service.get_profile(),
        grouped_states=grouped,
        rotation_events=service.list_events()[:20],
    )


@router.post("/traders/evaluate")
def traders_evaluate(db: DbSession) -> RedirectResponse:
    try:
        result = TraderSelectionService(db).evaluate_all()
    except Exception as exc:  # noqa: BLE001
        return _redirect("/ui/traders", f"重新評估 trader 失敗：{exc}", level="error")
    return _redirect(
        "/ui/traders",
        f"評估完成，active {result.active_count} / watchlist {result.watchlist_count}。",
        level="success",
    )


@router.get("/config", response_class=HTMLResponse)
def config_page(request: Request, db: DbSession) -> HTMLResponse:
    shadow = ShadowTradingService(db)
    selection = TraderSelectionService(db)
    lifecycle = PositionLifecycleService(db)
    bundle = shadow.get_config_bundle()
    return _render(
        request,
        "config.html",
        page_title="Config",
        portfolio=bundle.portfolio,
        risk=bundle.risk,
        copytrade=bundle.copytrade,
        selection_profile=selection.get_profile(),
        exit_policy=lifecycle.get_exit_policy(),
        portfolio_json=_pretty_json(bundle.portfolio.model_dump(exclude={"id", "created_at", "updated_at"})),
        risk_json=_pretty_json(bundle.risk.model_dump(exclude={"id", "created_at", "updated_at"})),
        copytrade_json=_pretty_json(bundle.copytrade.model_dump(exclude={"id", "created_at", "updated_at"})),
        selection_json=_pretty_json(selection.get_profile().model_dump(exclude={"id", "created_at", "updated_at"})),
        exit_policy_json=_pretty_json(lifecycle.get_exit_policy().model_dump(exclude={"id", "created_at", "updated_at"})),
    )


@router.post("/config/{section}")
def config_update(section: str, db: DbSession, payload: str = Form(...)) -> RedirectResponse:
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("payload 必須是 JSON object。")
        shadow = ShadowTradingService(db)
        if section == "portfolio":
            shadow.update_portfolio_config(PortfolioConfigUpdateRequest(**data))
        elif section == "risk":
            shadow.update_risk_config(RiskConfigUpdateRequest(**data))
        elif section == "copytrade":
            shadow.update_copytrade_config(CopyTradeConfigUpdateRequest(**data))
        elif section == "selection":
            TraderSelectionService(db).update_profile(TraderSelectionProfileUpdateRequest(**data))
        elif section == "exit-policy":
            PositionLifecycleService(db).update_exit_policy(ExitPolicyConfigUpdateRequest(**data))
        else:
            return _redirect("/ui/config", "不認得這個設定區塊。", level="error")
    except Exception as exc:  # noqa: BLE001
        return _redirect("/ui/config", f"設定更新失敗：{exc}", level="error")
    return _redirect("/ui/config", f"{section} 設定已更新。", level="success")


@router.get("/evaluation", response_class=HTMLResponse)
def evaluation_page(request: Request, db: DbSession) -> HTMLResponse:
    evaluation = EvaluationService(db)
    comparison = ConfigComparisonService(db)
    replays = ReplayService(db).list_runs()
    reports = evaluation.list_reports()
    latest = evaluation.latest()
    replay_rows = []
    for run in replays:
        replay_rows.append(
            {
                "run": run,
                "summary": _loads_dict(run.result_summary_json),
            }
        )
    return _render(
        request,
        "evaluation.html",
        page_title="Replay & Evaluation",
        replay_runs=replay_rows,
        reports=reports,
        latest=latest,
        comparison_runs=comparison.list_runs()[:10],
        default_from=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
        default_to=datetime.now(UTC).isoformat(),
    )


@router.post("/evaluation/replay")
def evaluation_run_replay(
    db: DbSession,
    from_time: str = Form(...),
    to_time: str = Form(...),
    run_name: str = Form(""),
    starting_capital_override: str = Form(""),
    reset_virtual_account_before_run: str | None = Form(None),
) -> RedirectResponse:
    try:
        payload = ReplayRunCreateRequest(
            from_time=datetime.fromisoformat(from_time),
            to_time=datetime.fromisoformat(to_time),
            run_name=run_name or None,
            starting_capital_override=float(starting_capital_override) if starting_capital_override.strip() else None,
            reset_virtual_account_before_run=reset_virtual_account_before_run == "on",
        )
        run = ReplayService(db).create_and_run(payload)
    except Exception as exc:  # noqa: BLE001
        return _redirect("/ui/evaluation", f"Replay 失敗：{exc}", level="error")
    return _redirect("/ui/evaluation", f"Replay #{run.id} 已完成。", level="success")


@router.post("/evaluation/compare-configs")
def evaluation_compare_configs(
    db: DbSession,
    baseline_config: str = Form(...),
    candidate_config: str = Form(...),
    baseline_run_ids: str = Form(""),
    candidate_run_ids: str = Form(""),
    name: str = Form(""),
) -> RedirectResponse:
    try:
        payload = CompareConfigsRequest(
            baseline_config=json.loads(baseline_config),
            candidate_config=json.loads(candidate_config),
            baseline_run_ids=[int(item.strip()) for item in baseline_run_ids.split(",") if item.strip()],
            candidate_run_ids=[int(item.strip()) for item in candidate_run_ids.split(",") if item.strip()],
            name=name or None,
        )
        ConfigComparisonService(db).compare(payload)
    except Exception as exc:  # noqa: BLE001
        return _redirect("/ui/evaluation", f"Config comparison 失敗：{exc}", level="error")
    return _redirect("/ui/evaluation", "Config comparison 已建立。", level="success")
