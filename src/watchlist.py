"""TailWatch — verified watchlist of Solana token ids (M1).

Every id here was verified live against the CoinGecko API on 2026-12-03.
See SESSION.md for the PoC anomaly this resolves.

JUP anomaly, resolved:
- ``jupiter-exchange-token`` does NOT exist in CoinGecko's coin list and
  returns no data on /simple/price. It must never be used.
- ``jupiter`` is an unrelated micro-cap ("Jupiter Project", ~$0.00016,
  ~$158k market cap) — NOT the Jupiter aggregator token.
- ``jupiter-exchange-solana`` IS JUP: $0.221, ~$735M market cap,
  rank 78, Solana contract JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN.
"""

from __future__ import annotations

# CoinGecko id -> (symbol, Solana mint address or None)
WATCHLIST: dict[str, tuple[str, str | None]] = {
    "solana": ("SOL", "So11111111111111111111111111111111111111112"),
    "jupiter-exchange-solana": ("JUP", "JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN"),
    "raydium": ("RAY", "4k3Dyjzvzp8eMZWUXbBCjEvwSkfaJJjPuCDzUQgpGkE"),
    "bonk": ("BONK", "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPBw"),
    "popcat": ("POPCAT", "7GCihgDB8fe6KNjn2MYtkzZcRjQy3t9GHdC8uHYmW2hr"),
    "dogwifcoin": ("WIF", "EKpQGSJtjMFqKZ9KQanSqYXRcF8fBopzLHYxdM65ZCjm"),
}

#: CoinGecko ids in watchlist order.
WATCHLIST_IDS: list[str] = list(WATCHLIST)

#: Symbol lookup by CoinGecko id.
SYMBOL_BY_ID: dict[str, str] = {cid: sym for cid, (sym, _) in WATCHLIST.items()}

#: Solana mint lookup by CoinGecko id.
MINT_BY_ID: dict[str, str] = {
    cid: mint for cid, (_, mint) in WATCHLIST.items() if mint
}
