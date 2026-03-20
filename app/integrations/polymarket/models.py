from __future__ import annotations

from pydantic import BaseModel, Field


class GammaOutcomePayload(BaseModel):
    token_id: str | None = None
    outcome: str | None = None
    price: float | None = None
    probability: float | None = None


class GammaMarketPayload(BaseModel):
    id: str | int | None = None
    condition_id: str | None = Field(default=None, alias="conditionId")
    slug: str
    question: str
    category: str | None = None
    active: bool | None = None
    closed: bool | None = None
    end_date_iso: str | None = Field(default=None, alias="endDate")
    tokens: list[GammaOutcomePayload] = Field(default_factory=list)


class WalletPositionPayload(BaseModel):
    condition_id: str | None = Field(default=None, alias="conditionId")
    token_id: str | None = Field(default=None, alias="tokenId")
    market_slug: str | None = Field(default=None, alias="marketSlug")
    outcome: str | None = None
    size: float | None = None
    avg_price: float | None = Field(default=None, alias="avgPrice")
    current_price: float | None = Field(default=None, alias="currentPrice")


class WalletActivityPayload(BaseModel):
    trade_id: str | None = Field(default=None, alias="tradeId")
    transaction_hash: str | None = Field(default=None, alias="transactionHash")
    wallet_address: str | None = Field(default=None, alias="walletAddress")
    condition_id: str | None = Field(default=None, alias="conditionId")
    market_slug: str | None = Field(default=None, alias="marketSlug")
    outcome: str | None = None
    side: str
    size: float | None = None
    price: float | None = None
    fee: float | None = None
    timestamp: str | None = None


class PriceHistoryPointPayload(BaseModel):
    timestamp: str
    price: float


class OrderBookLevelPayload(BaseModel):
    price: float
    size: float


class OrderBookPayload(BaseModel):
    market: str | None = None
    asset_id: str | None = Field(default=None, alias="asset_id")
    bids: list[OrderBookLevelPayload] = Field(default_factory=list)
    asks: list[OrderBookLevelPayload] = Field(default_factory=list)
