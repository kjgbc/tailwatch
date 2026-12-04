"""TailWatch — fetchers over the CoinGecko API (M1 data layer).

Each fetcher returns a small dataclass carrying the data AND its
provenance (endpoint + whether it came from cache), so the scorer and
the writer can cite the source of every figure.

Free-tier status (verified live 2026-12-03, no key):
- trending_pools  ......... 200 OK. NEVER pass ?include=base_token
  (PoC: 401). The base-token id is already in relationships.
- new_pools ............... 200 OK (20 pools per page).
- simple/price (watchlist)  200 OK.
- token info / top holders  401 without a key — Analyst-gated.
  These fetchers return ``available=False`` with the 401 reason instead
  of raising, so the scorer can degrade gracefully and the memo can say
  "security data unavailable — check before swapping".
- token_price by address .. 401 without a key — same graceful handling.

No key is ever read from anywhere except the COINGECKO_API_KEY env var
(via the client); nothing here fetches or submits the Analyst form.
Data by CoinGecko API.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .coingecko_client import (
    DEFAULT_TTL,
    ApiKeyRequiredError,
    CoinGeckoClient,
    CoinGeckoError,
)

SOLANA = "solana"


@dataclass
class FetchResult:
    """One fetch: data + provenance."""

    data: dict | list | None
    endpoint: str
    from_cache: bool = False
    available: bool = True
    note: str = ""

    def fetched_at(self) -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Pool:
    """One onchain pool, normalised from the GeckoTerminal-style payload."""

    pool_address: str
    name: str
    base_token_id: str  # e.g. "solana_<mint>" from relationships
    base_token_price_usd: float | None
    price_change_h24: float | None
    volume_usd_h24: float | None
    liquidity_usd: float | None
    pool_created_at: str | None
    txns_h24_buys: int | None = None
    txns_h24_sells: int | None = None
    fdv_usd: float | None = None
    market_cap_usd: float | None = None

    @classmethod
    def from_api(cls, item: dict) -> "Pool":
        attrs = item.get("attributes", {}) or {}
        rel = (item.get("relationships", {}) or {}).get("base_token", {}) or {}
        base_id = (rel.get("data", {}) or {}).get("id", "")
        price_change = attrs.get("price_change_percentage", {}) or {}
        volume = attrs.get("volume_usd", {}) or {}
        txns = attrs.get("transactions", {}) or {}
        h24_txns = txns.get("h24", {}) or {}

        def _f(value):
            try:
                return float(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        def _i(value):
            try:
                return int(value) if value is not None else None
            except (TypeError, ValueError):
                return None

        return cls(
            pool_address=attrs.get("address", ""),
            name=attrs.get("name", ""),
            base_token_id=base_id,
            base_token_price_usd=_f(attrs.get("base_token_price_usd")),
            price_change_h24=_f(price_change.get("h24")),
            volume_usd_h24=_f(volume.get("h24")),
            liquidity_usd=_f(attrs.get("reserve_in_usd")),
            pool_created_at=attrs.get("pool_created_at"),
            txns_h24_buys=_i(h24_txns.get("buys")),
            txns_h24_sells=_i(h24_txns.get("sells")),
            fdv_usd=_f(attrs.get("fdv_usd")),
            market_cap_usd=_f(attrs.get("market_cap_usd")),
        )


@dataclass
class TokenPrice:
    """One watchlist token's price snapshot from /simple/price."""

    coin_id: str
    symbol: str
    price_usd: float | None
    change_24h_pct: float | None = None
    volume_24h_usd: float | None = None
    market_cap_usd: float | None = None


# -- fetchers ---------------------------------------------------------------

def fetch_trending_pools(client: CoinGeckoClient, limit: int = 20) -> FetchResult:
    """Trending Solana pools. Free tier, no key.

    NOTE: do NOT add ?include=base_token — the PoC showed it returns 401.
    """
    path = f"/onchain/networks/{SOLANA}/trending_pools"
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["pools"])
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    pools = [Pool.from_api(item) for item in (raw.get("data") or [])[:limit]]
    return FetchResult(pools, path, from_cache=client.last_from_cache)


def fetch_new_pools(client: CoinGeckoClient, limit: int = 20) -> FetchResult:
    """Newest Solana pools. Free tier, no key (20 per page)."""
    path = f"/onchain/networks/{SOLANA}/new_pools"
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["pools"])
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    pools = [Pool.from_api(item) for item in (raw.get("data") or [])[:limit]]
    return FetchResult(pools, path, from_cache=client.last_from_cache)


def fetch_watchlist_prices(
    client: CoinGeckoClient, coin_ids: list[str]
) -> FetchResult:
    """Watchlist prices + 24h change/volume/market cap. Free tier, no key."""
    ids = ",".join(coin_ids)
    path = (
        "/simple/price?ids=" + ids
        + "&vs_currencies=usd&include_24hr_change=true"
        + "&include_24hr_vol=true&include_market_cap=true"
    )
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["price"])
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    from .watchlist import SYMBOL_BY_ID

    prices = []
    for cid in coin_ids:
        entry = (raw or {}).get(cid)
        if not entry:
            prices.append(TokenPrice(cid, SYMBOL_BY_ID.get(cid, cid), None))
            continue
        prices.append(
            TokenPrice(
                coin_id=cid,
                symbol=SYMBOL_BY_ID.get(cid, cid),
                price_usd=entry.get("usd"),
                change_24h_pct=entry.get("usd_24h_change"),
                volume_24h_usd=entry.get("usd_24h_vol"),
                market_cap_usd=entry.get("usd_market_cap"),
            )
        )
    return FetchResult(prices, path, from_cache=client.last_from_cache)


def fetch_token_info(client: CoinGeckoClient, mint_address: str) -> FetchResult:
    """Token info (incl. mint/freeze authority when the key allows it).

    Analyst-gated: 401 without a key. Returns available=False on 401 so
    the scorer degrades instead of crashing.
    """
    path = f"/onchain/networks/{SOLANA}/tokens/{mint_address}/info"
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["metadata"])
    except ApiKeyRequiredError as exc:
        return FetchResult(
            None, path, available=False,
            note="Analyst key required (401): " + str(exc),
        )
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    return FetchResult(raw.get("data"), path, from_cache=client.last_from_cache)


def fetch_top_holders(client: CoinGeckoClient, mint_address: str) -> FetchResult:
    """Top holders for holder-concentration scoring. Analyst-gated (401
    without a key) — same graceful degradation as fetch_token_info."""
    path = f"/onchain/networks/{SOLANA}/tokens/{mint_address}/top_holders"
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["metadata"])
    except ApiKeyRequiredError as exc:
        return FetchResult(
            None, path, available=False,
            note="Analyst key required (401): " + str(exc),
        )
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    return FetchResult(raw.get("data"), path, from_cache=client.last_from_cache)


def fetch_token_price_by_address(
    client: CoinGeckoClient, mint_address: str
) -> FetchResult:
    """Per-address price for the Blink on-demand check. Analyst-gated
    (401 without a key) — same graceful degradation."""
    path = f"/onchain/simple/networks/{SOLANA}/token_price/{mint_address}"
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["price"])
    except ApiKeyRequiredError as exc:
        return FetchResult(
            None, path, available=False,
            note="Analyst key required (401): " + str(exc),
        )
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    return FetchResult(raw, path, from_cache=client.last_from_cache)


def fetch_coin_detail(client: CoinGeckoClient, coin_id: str) -> FetchResult:
    """Full /coins/{id} detail (market data, platforms). Free tier, no key,
    but rate-limited — use sparingly (24 h cache)."""
    path = (
        f"/coins/{coin_id}?localization=false&tickers=false"
        "&market_data=true&community_data=false&developer_data=false"
    )
    try:
        raw = client.get(path, ttl_s=DEFAULT_TTL["metadata"])
    except CoinGeckoError as exc:
        return FetchResult(None, path, available=False, note=str(exc))
    return FetchResult(raw, path, from_cache=client.last_from_cache)
