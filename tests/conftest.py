from datetime import UTC, datetime, timedelta
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.deps import get_db
from app.core.enums import (
    BoundaryExecutionMode,
    ConnectorProfileMode,
    SignalDirection,
    SignalWorkflowStatus,
    SignerProfileMode,
    VenueName,
)
from app.models.execution import SignerProfile
from app.models.readiness import ConnectorProfile, EnvironmentGuardrail
from app.db import imports  # noqa: F401
from app.db.base import Base
from app.main import create_app
from app.models.market import Market, MarketOutcome
from app.models.shadow import CopyTradeConfig, PortfolioConfig, RiskConfig, VirtualAccount
from app.models.strategy import StrategyConfig
from app.models.trade_signal import TradeSignal
from app.models.trader import Trader, TraderSnapshot, TraderTrade
from app.services.control_service import CONTROL_STATUS_KEY
from app.services.paper_execution_service import PaperExecutionService
from app.services.portfolio_analytics_service import PortfolioAnalyticsService
from app.services.shadow_trading_service import ShadowTradingService
from app.services.trader_selection_service import TraderSelectionService

TEST_DATABASE_URL = "sqlite:///./test_polycopy.db"

engine = create_engine(TEST_DATABASE_URL, connect_args={"check_same_thread": False}, future=True)
TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


@pytest.fixture(autouse=True)
def reset_db() -> Generator[None, None, None]:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def simulation_dataset(db_session: Session) -> dict[str, object]:
    now = datetime.now(UTC)
    trader = Trader(
        wallet_address="0xsim",
        display_name="Sim Trader",
        score=78.0,
        total_volume=1000.0,
        win_rate=0.6,
        last_trade_at=now - timedelta(hours=1),
    )
    market = Market(
        polymarket_market_id="pmkt-sim-001",
        slug="sim-market",
        question="Will the simulation market resolve yes?",
        category="test",
        status="active",
        end_time=now + timedelta(days=5),
    )
    db_session.add_all([trader, market])
    db_session.flush()

    outcome = MarketOutcome(
        market_id=market.id,
        outcome_name="Yes",
        price=0.61,
        probability=0.61,
    )
    db_session.add(outcome)
    db_session.flush()

    source_trade = TraderTrade(
        trader_id=trader.id,
        market_id=market.id,
        side="buy",
        outcome_name="Yes",
        quantity=100.0,
        price=0.56,
        notional_value=56.0,
        fee_amount=0.2,
        realized_pnl=2.0,
        external_trade_id="sim-trade-001",
        executed_at=now - timedelta(minutes=10),
        raw_payload='{"fixture":"simulation"}',
    )
    db_session.add(source_trade)
    db_session.flush()

    signal_time = source_trade.executed_at + timedelta(milliseconds=800)
    signal = TradeSignal(
        trader_id=trader.id,
        market_id=market.id,
        source_trade_id=source_trade.id,
        direction=SignalDirection.FOLLOW,
        confidence=0.82,
        rationale="Fixture signal for simulation testing.",
        status="active",
        execution_ready=False,
        source_trade_time=source_trade.executed_at,
        signal_generated_time=signal_time,
        delay_ms=800,
        generated_at=signal_time,
    )
    db_session.add(signal)
    db_session.commit()
    db_session.refresh(trader)
    db_session.refresh(market)
    db_session.refresh(outcome)
    db_session.refresh(source_trade)
    db_session.refresh(signal)
    return {
        "trader": trader,
        "market": market,
        "outcome": outcome,
        "source_trade": source_trade,
        "signal": signal,
    }


@pytest.fixture
def paper_dataset(db_session: Session) -> dict[str, object]:
    now = datetime.now(UTC)
    trader = Trader(
        wallet_address="0xpaper",
        display_name="Paper Trader",
        score=84.0,
        total_volume=2200.0,
        win_rate=0.7,
        last_trade_at=now - timedelta(minutes=30),
    )
    market = Market(
        polymarket_market_id="pmkt-paper-001",
        slug="paper-market",
        question="Will the paper market resolve yes?",
        category="test",
        status="active",
        end_time=now + timedelta(days=7),
    )
    db_session.add_all([trader, market])
    db_session.flush()

    outcome = MarketOutcome(
        market_id=market.id,
        outcome_name="Yes",
        price=0.63,
        probability=0.63,
    )
    db_session.add(outcome)
    db_session.flush()

    source_trade = TraderTrade(
        trader_id=trader.id,
        market_id=market.id,
        side="buy",
        outcome_name="Yes",
        quantity=60.0,
        price=0.58,
        notional_value=34.8,
        fee_amount=0.1,
        realized_pnl=1.2,
        external_trade_id="paper-trade-001",
        executed_at=now - timedelta(minutes=20),
        raw_payload='{"fixture":"paper"}',
    )
    db_session.add(source_trade)
    db_session.flush()

    signal_time = source_trade.executed_at + timedelta(milliseconds=900)
    signal = TradeSignal(
        trader_id=trader.id,
        market_id=market.id,
        source_trade_id=source_trade.id,
        direction=SignalDirection.FOLLOW,
        confidence=0.86,
        rationale="Fixture signal for paper execution tests.",
        status=SignalWorkflowStatus.PENDING,
        execution_ready=False,
        source_trade_time=source_trade.executed_at,
        signal_generated_time=signal_time,
        delay_ms=900,
        generated_at=signal_time,
    )
    db_session.add(signal)
    db_session.add_all(
        [
            StrategyConfig(config_key=CONTROL_STATUS_KEY, config_value="running"),
            StrategyConfig(config_key="paper_max_order_size", config_value="100"),
            StrategyConfig(config_key="paper_daily_trading_limit", config_value="1000"),
            StrategyConfig(config_key="paper_trader_whitelist", config_value="*"),
            StrategyConfig(config_key="paper_market_whitelist", config_value="*"),
            StrategyConfig(config_key="paper_max_slippage_bps", config_value="200"),
        ]
    )
    db_session.commit()
    db_session.refresh(trader)
    db_session.refresh(market)
    db_session.refresh(outcome)
    db_session.refresh(source_trade)
    db_session.refresh(signal)
    return {
        "trader": trader,
        "market": market,
        "outcome": outcome,
        "source_trade": source_trade,
        "signal": signal,
    }


@pytest.fixture
def analytics_dataset(db_session: Session, paper_dataset: dict[str, object]) -> dict[str, object]:
    signal = paper_dataset["signal"]
    PaperExecutionService(db_session).execute_approved_signal(signal, actor="analytics-fixture")
    analytics = PortfolioAnalyticsService(db_session)
    analytics.create_snapshot(snapshot_time=datetime.now(UTC) - timedelta(minutes=5))
    analytics.create_snapshot(snapshot_time=datetime.now(UTC))
    analytics.compute_and_store_attributions(attribution_time=datetime.now(UTC))
    analytics.compute_and_store_diagnostics(diagnostic_time=datetime.now(UTC))
    return paper_dataset


@pytest.fixture
def execution_dataset(db_session: Session, paper_dataset: dict[str, object]) -> dict[str, object]:
    signal = paper_dataset["signal"]
    signal.status = SignalWorkflowStatus.APPROVED
    db_session.add(signal)
    db_session.add_all(
        [
            SignerProfile(
                name="mock-signer",
                mode=SignerProfileMode.MOCK,
                is_active=True,
                description="Execution fixture mock signer",
            ),
            SignerProfile(
                name="inactive-disabled-signer",
                mode=SignerProfileMode.DISABLED,
                is_active=False,
                description="Execution fixture disabled signer",
            ),
            StrategyConfig(config_key="execution_allowed_modes", config_value="dry_run,connector_stub"),
            EnvironmentGuardrail(
                environment_name="local",
                allow_stub_execution=True,
                allow_future_live_mode=False,
                require_explicit_live_opt_in=True,
                require_dual_confirmation=True,
                require_readiness_pass=True,
                emergency_stop_default_on=True,
                metadata_json='{"fixture":"execution"}',
            ),
            ConnectorProfile(
                name="fixture-polymarket-stub",
                venue_name=VenueName.POLYMARKET_STUB,
                mode=ConnectorProfileMode.STUB,
                is_enabled=True,
                is_default=True,
                capabilities_json='{"place_order":true,"cancel_order":true,"get_order_status":true,"close_position":true,"health_check":true}',
                config_schema_json='{"type":"object"}',
                notes="Execution fixture stub profile",
            ),
        ]
    )
    db_session.commit()
    db_session.refresh(signal)
    return paper_dataset


@pytest.fixture
def shadow_dataset(db_session: Session) -> dict[str, object]:
    now = datetime.now(UTC)
    trader = Trader(
        wallet_address="0xshadow",
        display_name="Shadow Trader",
        score=88.0,
        total_volume=1200.0,
        win_rate=0.62,
        tracking_enabled=True,
        last_trade_at=now - timedelta(minutes=5),
    )
    market = Market(
        polymarket_market_id="pmkt-shadow-001",
        slug="shadow-market",
        question="Will shadow mode market resolve yes?",
        category="shadow",
        status="active",
        end_time=now + timedelta(days=10),
    )
    db_session.add_all([trader, market])
    db_session.flush()
    outcome = MarketOutcome(
        market_id=market.id,
        outcome_name="Yes",
        price=0.6,
        probability=0.6,
    )
    db_session.add(outcome)
    db_session.flush()
    trade = TraderTrade(
        trader_id=trader.id,
        market_id=market.id,
        side="buy",
        outcome_name="Yes",
        quantity=100.0,
        price=0.5,
        notional_value=50.0,
        fee_amount=0.1,
        realized_pnl=0.0,
        external_trade_id="shadow-trade-001",
        executed_at=now - timedelta(minutes=4),
        raw_payload='{"fixture":"shadow"}',
    )
    db_session.add(trade)
    db_session.add(
        TraderSnapshot(
            trader_id=trader.id,
            realized_pnl=12.0,
            unrealized_pnl=1.5,
            win_rate=0.62,
            average_position_size=50.0,
            open_positions=1,
            score=88.0,
            roi_7d=0.09,
            roi_30d=0.14,
            win_rate_7d=0.7,
            win_rate_30d=0.62,
            recent_trade_count=8,
            score_decay_factor=0.98,
            last_trade_at=trade.executed_at,
        )
    )
    db_session.add_all(
        [
            PortfolioConfig(
                name="shadow-portfolio",
                is_active=True,
                starting_capital=1000.0,
                max_total_exposure=600.0,
                max_open_positions=5,
                max_exposure_per_market=300.0,
                max_exposure_per_trader=400.0,
            ),
            RiskConfig(
                name="shadow-risk",
                is_active=True,
                daily_loss_limit=200.0,
                max_drawdown_limit=0.4,
                max_consecutive_losses=3,
                halt_on_security_warning=False,
                halt_on_readiness_fail=False,
                halt_on_connector_health_fail=False,
                auto_stop_on_limit_breach=True,
            ),
            CopyTradeConfig(
                name="shadow-copytrade",
                is_active=True,
                sizing_mode="fixed_amount",
                fixed_order_amount=50.0,
                portfolio_pct_per_trade=0.05,
                source_position_pct=0.2,
                max_order_amount=100.0,
                min_order_amount=10.0,
                slippage_buffer_pct=0.01,
                follow_delay_ms=1000,
            ),
        ]
    )
    db_session.commit()
    service = ShadowTradingService(db_session)
    account = db_session.query(VirtualAccount).first() or service._default_account()
    TraderSelectionService(db_session).evaluate_all()
    db_session.refresh(trader)
    db_session.refresh(market)
    db_session.refresh(outcome)
    db_session.refresh(trade)
    db_session.refresh(account)
    return {
        "trader": trader,
        "market": market,
        "outcome": outcome,
        "trade": trade,
        "account": account,
        "service": service,
    }
