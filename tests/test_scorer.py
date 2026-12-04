#!/usr/bin/env python3
"""TailWatch M2 scorer unit tests — synthetic fixtures, no network.

Covers: perfect pool, thin-liquidity cap, brand-new-pool cap, sell-heavy
pool, missing data (degraded, never invented), gated data present,
determinism, and ranking order.

Usage:  python3 tests/test_scorer.py
Exit 0 when all checks pass; exit 1 otherwise.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.fetchers import Pool  # noqa: E402
from src.scorer import rank_pools, score_pool  # noqa: E402

NOW = datetime(2026, 12, 4, 2, 0, tzinfo=timezone.utc)


def _pool(**overrides) -> Pool:
    base = {
        "pool_address": "pool1",
        "name": "AAA / SOL",
        "base_token_id": "solana_aaa",
        "base_token_price_usd": 0.5,
        "price_change_h24": 12.0,
        "volume_usd_h24": 500_000.0,
        "liquidity_usd": 800_000.0,
        "pool_created_at": (NOW - timedelta(days=45)).isoformat().replace(
            "+00:00", "Z"
        ),
        "txns_h24_buys": 900,
        "txns_h24_sells": 100,
        "fdv_usd": 5_000_000.0,
        "market_cap_usd": 4_000_000.0,
    }
    base.update(overrides)
    return Pool(**base)


CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))


def main() -> int:
    print("TailWatch M2 scorer unit tests — synthetic fixtures, no network")
    print()

    # 1) Perfect pool, all gated data present: strong score, not degraded.
    r = score_pool(
        _pool(),
        holder_top10_share=0.05,
        mint_authority=False,
        freeze_authority=False,
        now=NOW,
    )
    check("perfect pool scores >= 85", r.score >= 85, f"score={r.score}")
    check("perfect pool verdict Strong", r.verdict == "Strong", r.verdict)
    check("perfect pool not degraded", not r.degraded)
    check("perfect pool uses all 5 weights", len(r.weights_used) == 5)
    check(
        "perfect pool weights sum to 100",
        sum(r.weights_used.values()) == 100,
    )

    # 2) Thin liquidity: capped at 25 even though everything else is great.
    r = score_pool(
        _pool(liquidity_usd=500.0),
        holder_top10_share=0.05,
        mint_authority=False,
        freeze_authority=False,
        now=NOW,
    )
    check("thin liquidity capped at 25", r.score <= 25, f"score={r.score}")
    check("thin liquidity verdict Risky/Avoid", r.verdict in ("Risky", "Avoid"))
    check(
        "thin liquidity reason mentions cap",
        any("capped at 25" in x for x in r.reasons),
    )

    # 3) Brand-new pool (< 6h old): capped at 50.
    r = score_pool(
        _pool(pool_created_at=(NOW - timedelta(hours=2)).isoformat().replace("+00:00", "Z")),
        holder_top10_share=0.05,
        mint_authority=False,
        freeze_authority=False,
        now=NOW,
    )
    check("new pool capped at 50", r.score <= 50, f"score={r.score}")
    check(
        "new pool reason mentions cap",
        any("capped at 50" in x for x in r.reasons),
    )

    # 4) Sell-heavy pool: low sell-pressure part, lower total than the
    #    perfect pool, and the reason cites the buy share.
    r_sell = score_pool(
        _pool(txns_h24_buys=100, txns_h24_sells=900, price_change_h24=-30.0),
        holder_top10_share=0.05,
        mint_authority=False,
        freeze_authority=False,
        now=NOW,
    )
    r_good = score_pool(
        _pool(),
        holder_top10_share=0.05,
        mint_authority=False,
        freeze_authority=False,
        now=NOW,
    )
    check(
        "sell-heavy scores below buy-heavy",
        r_sell.score < r_good.score,
        f"sell={r_sell.score} good={r_good.score}",
    )
    check(
        "sell-pressure part is 10/100",
        r_sell.parts["sell_pressure"] == 10.0,
        f"part={r_sell.parts['sell_pressure']}",
    )

    # 5) Missing gated data: degraded, renormalised, never invented.
    r = score_pool(_pool(), now=NOW)  # no holder/security args at all
    check("no gated data -> degraded", r.degraded)
    check(
        "missing lists holder + security",
        set(r.missing) == {"holder_concentration", "security"},
        f"missing={r.missing}",
    )
    check(
        "weights renormalised to 60",
        sum(r.weights_used.values()) == 60,
        f"weights={r.weights_used}",
    )
    check(
        "memo flags security unavailable",
        "Security data unavailable" in r.memo(),
    )
    check(
        "memo contains no invented holder figure",
        "Top-10 holders hold" not in r.memo(),
    )

    # 6) Gated data present but bad: concentrated holders + live authorities.
    r = score_pool(
        _pool(),
        holder_top10_share=0.80,
        mint_authority=True,
        freeze_authority=True,
        now=NOW,
    )
    check("concentrated holders part is 0", r.parts["holder_concentration"] == 0.0)
    check("both authorities live -> security 0", r.parts["security"] == 0.0)
    check("bad gated data lowers score", r.score < 70, f"score={r.score}")

    # 7) No data at all: low score, degraded, honest about it.
    r = score_pool(
        _pool(
            liquidity_usd=None,
            pool_created_at=None,
            volume_usd_h24=None,
            price_change_h24=None,
            txns_h24_buys=None,
            txns_h24_sells=None,
        ),
        now=NOW,
    )
    check("no data scores below 25", r.score < 25, f"score={r.score}")
    check("no data is degraded", r.degraded)

    # 8) Determinism: same inputs, same score, twice.
    a = score_pool(_pool(), now=NOW)
    b = score_pool(_pool(), now=NOW)
    check("deterministic", a.score == b.score and a.reasons == b.reasons)

    # 9) Ranking: best first, ties broken deterministically.
    ranked = rank_pools(
        [
            _pool(pool_address="bad", liquidity_usd=500.0),
            _pool(pool_address="good"),
            _pool(pool_address="mid", txns_h24_buys=400, txns_h24_sells=600),
        ],
        now=NOW,
    )
    check(
        "ranking is best-first",
        [x.pool_address for x in ranked] == ["good", "mid", "bad"],
        f"order={[x.pool_address for x in ranked]}",
    )

    # 10) Memo is templated from real numbers only.
    memo = score_pool(_pool(), now=NOW).memo()
    check("memo has score line", "Tail Score:" in memo)
    check("memo cites pool link", "geckoterminal.com/solana/pools/pool1" in memo)
    check("memo cites CoinGecko", "Data by CoinGecko API." in memo)

    print()
    failed = [name for name, ok in CHECKS if not ok]
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(CHECKS) - len(failed)}/{len(CHECKS)} checks)")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
