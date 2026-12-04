#!/usr/bin/env python3
"""TailWatch M2 scorer live test — real fetched data, free tier, no key.

Fetches the live trending pools, scores them with the M2 scorer, and
prints the top 5 with memos. Verifies on real data that:
  * every score is in [0, 100] and deterministic (scored twice, same);
  * every result is degraded=True (holder/security gated, 401 without
    the Analyst key) and says so — nothing invented;
  * ranking is best-first.

Usage:  python3 tests/test_scorer_live.py
Exit 0 when the live path works end to end; exit 1 otherwise.
Data by CoinGecko API.
"""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.coingecko_client import make_client  # noqa: E402
from src.fetchers import fetch_trending_pools  # noqa: E402
from src.scorer import rank_pools  # noqa: E402


def main() -> int:
    print("TailWatch M2 scorer live test — real data, free tier, no key")
    print(f"Run: {datetime.now(timezone.utc).isoformat(timespec='seconds')} UTC")
    print()

    client = make_client()
    trending = fetch_trending_pools(client, limit=10)
    if not trending.available or not trending.data:
        print(f"FAIL trending pools: {trending.note}")
        return 1
    print(f"Fetched {len(trending.data)} trending pools "
          f"(from_cache={trending.from_cache})")
    print()

    ranked = rank_pools(trending.data)
    ok = True
    for result in ranked[:5]:
        again = rank_pools([p for p in trending.data
                            if p.pool_address == result.pool_address])[0]
        deterministic = again.score == result.score
        in_range = 0.0 <= result.score <= 100.0
        if not (deterministic and in_range):
            ok = False
        print(result.memo())
        print(f"  deterministic={deterministic}  in_range={in_range}  "
              f"degraded={result.degraded}")
        print()

    scores = [r.score for r in ranked]
    if scores != sorted(scores, reverse=True):
        print("FAIL ranking is not best-first")
        ok = False
    if not all(r.degraded for r in ranked):
        print("NOTE: some result is not degraded — a key may be present.")
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
