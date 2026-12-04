#!/usr/bin/env python3
"""TailWatch M1 data-layer test — one scored token end to end, free tier.

Runs the full data path on LIVE CoinGecko free-tier data (no key):
  watchlist prices -> trending pools -> new pools -> (gated) token info
  and top holders -> provisional Tail Score for one token.

The score here is PROVISIONAL (M2 builds the real scorer): it uses only
fields the free tier returns — liquidity, pool age, 24h volume and the
buys/sells ratio. Holder concentration and mint/freeze flags are
Analyst-gated (401 without a key) and are reported as unavailable, not
invented. That is the intended M1 behaviour.

Usage:  python3 tests/test_data_layer.py
Exit 0 when the free-tier path works end to end; exit 1 otherwise.
Data by CoinGecko API.
"""

from __future__ import annotations

import math
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.coingecko_client import make_client  # noqa: E402
from src.fetchers import (  # noqa: E402
    fetch_new_pools,
    fetch_token_info,
    fetch_top_holders,
    fetch_trending_pools,
    fetch_watchlist_prices,
)
from src.watchlist import MINT_BY_ID, WATCHLIST_IDS  # noqa: E402

# Provisional M1 weights (free-tier fields only; M2 finalises weights).
# Liquidity 40 / pool age 20 / 24h volume 20 / buys-vs-sells 20 = 100.
# Holder concentration + security flags are 0-weight here: unavailable
# without the Analyst key, and the score says so explicitly.


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def provisional_score(pool) -> tuple[float, dict[str, float]]:
    """Score one pool from free-tier fields only. Returns (total, parts)."""
    now = datetime.now(timezone.utc)

    # Liquidity: log scale, $1k -> ~0, $1M -> 100.
    liq = pool.liquidity_usd or 0.0
    liq_score = _clamp((math.log10(max(liq, 1.0)) - 3.0) / 3.0 * 100.0)

    # Pool age: older is safer; 0 days -> 0, 30+ days -> 100.
    age_days = 0.0
    if pool.pool_created_at:
        try:
            created = datetime.fromisoformat(
                pool.pool_created_at.replace("Z", "+00:00")
            )
            age_days = max(0.0, (now - created).total_seconds() / 86400.0)
        except ValueError:
            age_days = 0.0
    age_score = _clamp(age_days / 30.0 * 100.0)

    # 24h volume: log scale, $1k -> ~0, $1M -> 100.
    vol = pool.volume_usd_h24 or 0.0
    vol_score = _clamp((math.log10(max(vol, 1.0)) - 3.0) / 3.0 * 100.0)

    # Buys vs sells: buy share of h24 txns; 50% -> 50, 100% buys -> 100.
    buys, sells = pool.txns_h24_buys, pool.txns_h24_sells
    if buys is not None and sells is not None and (buys + sells) > 0:
        buy_share = buys / (buys + sells)
        flow_score = _clamp(buy_share * 100.0)
    else:
        buy_share = None
        flow_score = 50.0  # no txn data: neutral, flagged in the output

    total = (
        0.40 * liq_score
        + 0.20 * age_score
        + 0.20 * vol_score
        + 0.20 * flow_score
    )
    parts = {
        "liquidity": liq_score,
        "pool_age_days": age_days,
        "pool_age": age_score,
        "volume_24h": vol_score,
        "buy_share": buy_share,
        "buy_sell_flow": flow_score,
    }
    return round(total, 1), parts


def main() -> int:
    print("TailWatch M1 data-layer test — live free tier, no key")
    print(f"Run: {datetime.now(timezone.utc).isoformat(timespec='seconds')} UTC")
    print("Source: CoinGecko API. Data by CoinGecko API.")
    print()

    client = make_client()
    print(f"API key present: {client.has_key} (expected False on free tier)")
    print(f"API reachable (ping): {client.ping()}")
    print()

    ok = True

    # 1) Watchlist prices — verifies the JUP id fix end to end.
    prices = fetch_watchlist_prices(client, WATCHLIST_IDS)
    if not prices.available:
        print(f"FAIL watchlist prices: {prices.note}")
        return 1
    print("== Watchlist prices (GET /simple/price) ==")
    for token in prices.data:
        if token.price_usd is None:
            print(f"  FAIL {token.symbol}: no data for id {token.coin_id}")
            ok = False
            continue
        print(
            f"  {token.symbol:6s} ${token.price_usd:<14g} "
            f"24h {token.change_24h_pct:+.2f}%  "
            f"vol ${token.volume_24h_usd:,.0f}  "
            f"mcap ${token.market_cap_usd:,.0f}"
        )
    print()

    # 2) Trending pools — the scout's core feed.
    trending = fetch_trending_pools(client, limit=5)
    if not trending.available or not trending.data:
        print(f"FAIL trending pools: {trending.note}")
        return 1
    print("== Top 5 trending Solana pools (GET /onchain/.../trending_pools) ==")
    for pool in trending.data:
        print(
            f"  {pool.name:<26s} ${pool.base_token_price_usd or 0:<12g} "
            f"h24 {pool.price_change_h24 or 0:+.1f}%  "
            f"vol ${pool.volume_usd_h24 or 0:,.0f}  "
            f"liq ${pool.liquidity_usd or 0:,.0f}  "
            f"buys {pool.txns_h24_buys} / sells {pool.txns_h24_sells}"
        )
    print()

    # 3) New pools — the other scout feed.
    new_pools = fetch_new_pools(client, limit=3)
    if not new_pools.available or not new_pools.data:
        print(f"FAIL new pools: {new_pools.note}")
        return 1
    print("== Newest Solana pools (GET /onchain/.../new_pools) ==")
    for pool in new_pools.data:
        print(
            f"  {pool.name:<26s} created {pool.pool_created_at}  "
            f"liq ${pool.liquidity_usd or 0:,.0f}"
        )
    print()

    # 4) Gated endpoints — must degrade gracefully, not crash.
    jup_mint = MINT_BY_ID["jupiter-exchange-solana"]
    info = fetch_token_info(client, jup_mint)
    holders = fetch_top_holders(client, jup_mint)
    print("== Analyst-gated endpoints (expected 401 without a key) ==")
    print(f"  token info:  available={info.available}  note={info.note[:120]}")
    print(f"  top holders: available={holders.available}  note={holders.note[:120]}")
    if info.available or holders.available:
        print("  NOTE: a key seems present — gated endpoints unexpectedly open.")
    print()

    # 5) One scored token, end to end: the top trending pool.
    pool = trending.data[0]
    score, parts = provisional_score(pool)
    print("== One scored token, end to end (provisional M1 score) ==")
    print(f"  Pool:        {pool.name} ({pool.pool_address})")
    print(f"  Base token:  {pool.base_token_id}")
    print(f"  Price:       ${pool.base_token_price_usd}  (h24 {pool.price_change_h24}%)")
    print(f"  Liquidity:   ${pool.liquidity_usd:,.0f}  -> {parts['liquidity']:.0f}/100")
    print(
        f"  Pool age:    {parts['pool_age_days']:.1f} days  "
        f"-> {parts['pool_age']:.0f}/100"
    )
    print(f"  Volume 24h:  ${pool.volume_usd_h24:,.0f}  -> {parts['volume_24h']:.0f}/100")
    buy_share = parts["buy_share"]
    buy_txt = f"{buy_share:.0%}" if buy_share is not None else "n/a (neutral 50)"
    print(
        f"  Buys/sells:  {pool.txns_h24_buys} buys / {pool.txns_h24_sells} sells "
        f"(buy share {buy_txt})  -> {parts['buy_sell_flow']:.0f}/100"
    )
    print("  Holder concentration: UNAVAILABLE (Analyst key required, 401)")
    print("  Mint/freeze authority: UNAVAILABLE (Analyst key required, 401)")
    print()
    print(f"  TAIL SCORE (provisional, free-tier fields only): {score}/100")
    print()
    print("Sources: /simple/price, /onchain/networks/solana/trending_pools,")
    print("/onchain/networks/solana/new_pools. Data by CoinGecko API.")
    print()
    print("RESULT:", "PASS" if ok else "FAIL — see above")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
