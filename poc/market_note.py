#!/usr/bin/env python3
"""TailWatch PoC — free-tier CoinGecko only, no API key.

Pulls live data for a few long-tail Solana tokens plus trending Solana
pools and prints a short market note. Stdlib only.
Endpoints used (all verified working WITHOUT a key on 2026-12-03):
  - GET /api/v3/simple/price
  - GET /api/v3/onchain/networks/solana/trending_pools
NOT free without a key (verified 401):
  - GET /api/v3/onchain/simple/networks/solana/token_price/{address}
"""
import json
import urllib.request
from datetime import datetime, timezone

BASE = "https://api.coingecko.com/api/v3"
HEADERS = {"Accept": "application/json", "User-Agent": "TailWatch-PoC/0.1"}

TOKENS = {
    "solana": "SOL",
    "jupiter-exchange-token": "JUP",
    "raydium": "RAY",
    "bonk": "BONK",
    "popcat": "POPCAT",
    "dogwifcoin": "WIF",
}


def get(path):
    req = urllib.request.Request(BASE + path, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main():
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    print(f"TailWatch PoC market note — {now} (UTC)")
    print("Source: CoinGecko API, free tier, no key. Data by CoinGecko API.")
    print()

    prices = get(
        "/simple/price?ids=" + ",".join(TOKENS)
        + "&vs_currencies=usd&include_24hr_change=true&include_24hr_vol=true"
    )
    print("== Long-tail Solana watchlist (24h) ==")
    for cid, sym in TOKENS.items():
        d = prices.get(cid)
        if not d:
            print(f"  {sym}: no data")
            continue
        print(
            f"  {sym:8s} ${d['usd']:<14g} 24h {d['usd_24h_change']:+.2f}%  "
            f"vol ${d['usd_24h_vol']:,.0f}"
        )
    print()

    pools = get("/onchain/networks/solana/trending_pools")
    print("== Top 5 trending Solana pools ==")
    for p in pools["data"][:5]:
        a = p["attributes"]
        base = p["relationships"]["base_token"]["data"]["id"].replace("solana_", "")
        print(
            f"  {a['name']:<28s} ${float(a['base_token_price_usd']):<12g} "
            f"h24 {a['price_change_percentage']['h24']}%  "
            f"vol24h ${float(a['volume_usd']['h24']):,.0f}  "
            f"liq ${float(a['reserve_in_usd']):,.0f}  created {a['pool_created_at'][:10]}"
        )
    print()
    print("Note: free tier works for price + trending pools. Per-address")
    print("token_price needs an API key (401 without one) — see ARCHITECTURE.md.")


if __name__ == "__main__":
    main()
