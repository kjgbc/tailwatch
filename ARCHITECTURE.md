# TailWatch — Architecture

## Components

```
┌──────────────┐   ┌──────────────────┐   ┌─────────────────┐
│ CoinGecko    │   │  TailWatch agent │   │  Outputs        │
│ API          │──▶│  (Python, cron/  │──▶│  - brief.md     │
│ (REST, free  │   │   scheduled run) │   │  - index.html   │
│  tier now;   │   │                  │   │    (dashboard)  │
│  Analyst key │   │  1. fetch        │   │  - thread.txt   │
│  from Dec 12)│   │  2. score        │   │  - memo (Blink) │
└──────────────┘   │  3. write        │   └─────────────────┘
                   │  4. publish      │
                   └──────────────────┘
                          │
                   ┌──────┴───────┐
                   │ Solana       │
                   │ Action/Blink │
                   │ (on-demand   │
                   │  token check)│
                   └──────────────┘
```

### 1. Fetcher (`src/coingecko_client.py` — to build)
- Thin wrapper over CoinGecko REST, with local JSON cache (24h TTL for
  historical data, 5 min for prices) and exponential backoff on 429.
- Reads `COINGECKO_API_KEY` from env when present; works without a key on
  the free tier for the endpoints marked "free" below. Never commits a key.

### 2. Scorer (`src/scorer.py` — to build)
- Inputs per token/pool: liquidity USD, pool age, 24h volume, holder count /
  top-10 concentration, mint & freeze authority flags, buys/sells ratio.
- Output: Tail Score 0–100 + a one-line reason + links to the source data.
- Deterministic rules first (no LLM needed for the score); the written
  explanation is templated from the same numbers, so nothing is invented.

### 3. Writer (`src/brief.py` — to build)
- Daily brief: top 5 movers, top 5 new pools by Tail Score, "why it moved"
  notes. Every figure cites its endpoint.
- Thread draft: same content split into short posts.
- Static dashboard: one HTML page per day + an index, no backend.

### 4. Blink (`src/blink/` — to build)
- Solana Action endpoint: `GET /api/actions/check?token=<address>` returns
  the memo; `POST` runs the same scorer on demand. Read-only; no signing,
  no transaction.

## Data flow

1. Scheduled run (daily, plus on-demand via Blink) fetches trending pools,
   new pools, and the watchlist prices.
2. Scorer ranks and explains; writer renders brief + thread + dashboard.
3. Outputs are committed/published as static files; the demo video walks
   through one Blink check + one daily brief.

## CoinGecko endpoints needed

Base: `https://api.coingecko.com/api/v3` (free/Demo) or
`https://pro-api.coingecko.com/api/v3` (Analyst key). Network id: `solana`.

### Works on the free tier WITHOUT a key (verified 2026-12-03, see `poc/`)
| Endpoint | Used for | Notes |
|---|---|---|
| `GET /simple/price?ids=...&include_24hr_change=true&include_24hr_vol=true` | Watchlist prices, 24h change/volume | 200 OK. Free-tier rate limits apply (~10–30 calls/min Demo). |
| `GET /onchain/networks/solana/trending_pools` | Trending pools: price, h24 change, volume, liquidity, pool age | 200 OK. **Do NOT add `?include=base_token`** — that variant returned 401 in the PoC (see SESSION.md). Base-token id is already in `relationships`. |
| `GET /ping` | Health check | 200 OK. |

### Needs the complimentary Analyst key (form by Dec 12, 23:59 UTC)
| Endpoint | Used for | Notes |
|---|---|---|
| `GET /onchain/simple/networks/solana/token_price/{address}` | Per-address price for the Blink check | **401 without a key** (verified). |
| `GET /onchain/networks/solana/tokens/{address}` (+ `/info`) | Token info / security: mint & freeze authority, holder data | Pro/Analyst-gated for full fields. |
| `GET /onchain/networks/solana/tokens/{address}/top_holders` | Holder concentration for Tail Score | Pro/Analyst-gated. |
| `GET /onchain/networks/solana/pools/megafilter` | New-pool screening by rules (the scout's core) | Exclusive Analyst endpoint per the listing. |
| `GET /onchain/networks/solana/new_pools` | New pools feed | Higher limits with Analyst. |
| `GET /coins/{id}/market_chart` (deeper history) | Price history for "why it moved" | Free tier is limited; Analyst gives deeper history. |
| WebSocket streaming | Live updates (optional stretch) | Analyst only; not required for v1. |
| `GET /coins/{id}` / Coin Insights | AI Coin Insights for "why it moved" | Insights endpoint is Analyst-gated; fall back to category + pool data if unavailable. |

### Fallbacks if the Analyst key is not available in time
- Score without holder/security fields (liquidity + age + volume + tx
  buys/sells from trending/new pools, all free-tier) and mark the memo
  "security data unavailable — check before swapping".
- The Blink check degrades to trending-pool lookup by symbol instead of
  per-address price.

## Solana usage (meaningful, per eligibility)
- Onchain pool/token data for network `solana` is the product's core input.
- Read-only wallet lookups (public RPC, no keys) for the wallet-digest stretch goal.
- Solana Action/Blink for the on-demand token check (no signing, no funds).
- Payout (if we win) is USDC on Solana via Superteam Earn to the single
  wallet in the README. No keypair is created or used by this project.

## Secrets & safety
- API key (when issued) lives in `.env` only, loaded from the environment;
  `.env.example` documents the variable names with no real values.
- Never commit `.env`, never print the key, never put it in the repo or video.
- No wallet private keys / seed phrases anywhere in this project, ever.
