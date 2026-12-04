# TailWatch — Solana Long-Tail Daily Scout

**Hackathon:** CoinGecko "Long Tail" × Superteam Earn (build window 1–15 Dec 2026)
**Track:** AI Agents — "Long Tail: AI Agents with Coingecko Data"
**Prize (this track):** 1st $3,000 / 2nd $2,000 / 3rd $1,250 USDC (+ 1-year CoinGecko API Lite plan, non-cash) · 4th/5th win an Analyst plan only, no USDC
**Submission deadline:** 2026-12-15 23:59 UTC · **Results:** 2026-12-22
**Submission page:** https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/
**Payout wallet (only wallet for this operation):** `FRiTSkCfKNkw7e68dbfbetDcdFbqtg33PgMAehFh96kB` (Solana, USDC via Superteam Earn). Recorded here only — never connected, never signed with, never used to create keys in this repo.

## What it is

An autonomous agent that watches the long tail of Solana tokens and publishes a
grounded daily brief:

1. **Scout** — screens new and trending Solana pools via the CoinGecko onchain API.
2. **Score** — rates each token on liquidity, pool age, holder concentration, security flags (mint/freeze authority) and recent sell pressure, producing a 0–100 "Tail Score" with every figure linked to its source data.
3. **Explain** — writes a short "why it moved" note for the day's biggest movers, grounded in CoinGecko data (top gainers/losers, category moves, new pools, Coin Insights where available).
4. **Publish** — outputs a static daily dashboard page + an X-thread draft (text files, ready to post).
5. **Check on demand** — a Solana Action/Blink: paste any Solana token address, get the same due-diligence memo in plain language before you swap.

No trading, no funds moved, no wallet signing by the agent. Read-only data + publishing.

## How CoinGecko API is used

CoinGecko data drives the whole product — every number in the brief and every
score input comes from the CoinGecko API:

- **Onchain pools** (GeckoTerminal / onchain API): trending and new Solana pools
  feed the daily scout and the Tail Score inputs.
- **Prices**: simple price + onchain token price power the watchlist and the
  top gainers/losers in the daily brief.
- **Token info + top holders**: holder concentration and security flags
  (mint/freeze authority) feed the Tail Score; gated fields degrade gracefully
  and are never invented.
- **Attribution**: "Data by CoinGecko API" appears wherever data is shown.
- No key is committed to the repo. `.env.example` documents the optional
  `COINGECKO_API_KEY` — the free tier works out of the box; the complimentary
  Analyst key (claimed via the hackathon access form by 12 Dec) unlocks
  higher limits and exclusive endpoints such as onchain megafilter.

## How Solana is used

- All screened pools are on Solana (`network=solana`); every token checked is
  identified by its Solana mint address.
- **Solana Action / Blink** (`src/blink.py`): the on-demand check. GET returns
  Action metadata; POST returns a spec-compliant transaction that invokes
  only the Memo program, carrying the full due-diligence memo onchain —
  0 SOL moves, read-only.
- Prizes are paid in USDC on Solana via Superteam Earn (payout wallet in the
  header above; the claim runs through the entrant's Superteam Earn account).

## Why this track

All four tracks pay the same USDC ($3,000/$2,000/$1,250 for 1st–3rd), so the pick
is about fit, not prize size. The AI Agents lens is *"does it act reliably on
its own, and are its answers grounded in data?"* — exactly what an agent-built
autonomous agent is good at, and the track explicitly welcomes research /
monitoring / reporting agents (no trading required) and accepts a repo-only
submission when there is no UI. Analytics demands original, shareable insight
(a higher bar for a generated report); Consumer demands a newcomer-usable UX
(polish-heavy); Trading demands numerically exact risk handling ("are the
numbers right, and is the risk handled?"). The agent track lets the product's
core value — autonomous, grounded, repeatable research — be the demo itself,
and it is the most buildable by cloud sub-agents in the remaining ~12 days.
See SESSION.md for the full four-track comparison.

## Why this idea

- CoinGecko data is the core, not a garnish: every number in the brief and every
  score input comes from the CoinGecko API (onchain pools, prices, holders,
  token security).
- Solana is used meaningfully: onchain pool/token data (network `solana`),
  read-only wallet lookups, and a Solana Action/Blink for the on-demand check.
- It is buildable by agents: data fetch → scoring rules → templated writing →
  static site. No auth, no payments, no fragile UI.
- It demos in 3 minutes: run the agent on one token address, show the memo,
  show today's brief page, show the thread draft.
- It is differentiated from the listing's own prompts: it combines the scout,
  the due-diligence memo and the "why it moved" explainer into one daily
  product with a scored watchlist, rather than copying any single suggested
  idea or the Builder Kit's 24/7 market-agent recipe (a reskin of a recipe is
  explicitly not considered for prizes).

## Judging criteria (from the listing)

- **Usefulness** — a real problem for a specific user; would someone use it next week?
- **CoinGecko data at work** — the data drives the product, used well.
- **Execution** — works end to end; a judge can run it from the README.
- **Solana integration** — meaningful use of Solana (onchain data, wallets, payments, programs, Actions/Blinks).
- **Design and demo** — clear UX and a clear 3-minute story.
- Track lens: acts reliably on its own; answers grounded in data.

## Submission checklist (from the listing)

- [ ] Public GitHub repo (this skeleton → `kjgbc/tailwatch` or similar)
- [ ] Demo video ≤ 3 min (YouTube / Loom / X), public link
- [ ] README with setup steps, `.env.example` (no real keys), "How CoinGecko API is used", "How Solana is used", 2–4 screenshots/GIFs
- [ ] "Data by CoinGecko API" attribution wherever data is shown
- [ ] Live demo link, or repo link if no UI (agent → repo link is acceptable)
- [ ] Submitted on Superteam Earn before 2026-12-15 23:59 UTC

## Build plan (milestones, 4–15 Dec 2026)

| Dates | Milestone | Done when |
|---|---|---|
| Dec 3 | **M0 — Scope + skeleton** (this session) | README/ARCHITECTURE/TODO/SESSION + working free-tier PoC |
| Dec 4–5 | **M1 — Data layer** | CoinGecko client (free tier + Analyst key path), caching, rate-limit handling; pool/token/holder fetchers tested |
| Dec 6–7 | **M2 — Scoring engine** | Tail Score v1 (liquidity, age, holders, security, sell pressure) with unit tests on real data; memo template |
| Dec 8–9 | **M3 — Daily brief generator** | End-to-end run: fetch → score → write brief (Markdown + HTML page) + thread draft; sample output committed |
| Dec 10–11 | **M4 — Blink + dashboard** | Solana Action/Blink for on-demand token check; static dashboard site; screenshots |
| Dec 12 | **M5 — Analyst key + hardening** | Analyst key claimed (form by 23:59 UTC — see TODO.md), megafilter/new-pool endpoints wired in if useful; README finished |
| Dec 13–14 | **M6 — Demo + polish** | Demo video script recorded (≤3 min), README screenshots/GIFs, judge run-through from a clean checkout |
| Dec 15 | **M7 — Submit** | Repo public, video public, submitted on Superteam Earn before 23:59 UTC |

## Quickstart (PoC)

```bash
python3 poc/market_note.py   # free tier, no key needed
```

## Run the agent

```bash
python3 -m src.brief --sample        # deterministic sample brief (no network)
python3 -m src.brief                 # live: fetch -> score -> briefs/<today>/
python3 -m src.dashboard --sample    # regenerate dashboard/index.html
python3 -m src.blink --serve         # Solana Action on http://localhost:8080/api/actions/check
python3 -m src.blink --check <MINT>  # one on-demand memo (live fetch)
```

## Screenshots

![Dashboard](docs/screenshots/dashboard-desktop.png)
![Top Tail Scores](docs/screenshots/top-scores.png)
![Daily brief page](docs/screenshots/brief-desktop.png)
![Dashboard on mobile](docs/screenshots/dashboard-mobile.png)

Dashboard (`dashboard/index.html`) and daily brief (`briefs/2026-12-04/index.html`)
rendered in headless Chromium; the numbers shown are the deterministic
sample fixture (labelled "Sample data" on the page). The Blink check was
verified live against the Action server: STONK/SOL scored 84.2/100
(Strong), memo transaction 250 bytes, full memo in the response message.

## Status

- 2026-12-03: skeleton + PoC done. Free-tier CoinGecko calls verified working
  (see `poc/market_note_20261203.txt`). No accounts created, no forms submitted,
  no wallet used.
- 2026-12-04: M1 data layer, M2 scoring engine and M3 daily-brief generator
  done and tested (see TODO.md / SESSION.md). `python3 -m src.brief --sample`
  regenerates the committed sample brief in `briefs/2026-12-04/`; plain
  `python3 -m src.brief` runs the live fetch → score → brief path.
- 2026-12-04: M4 done — Solana Action/Blink (`src/blink.py`, 38/38 tests,
  verified live: STONK/SOL 84.2 Strong, memo tx 250 bytes) + polished
  dashboard (`src/dashboard.py`, `dashboard/index.html`) + 4 real
  screenshots in `docs/screenshots/`. Listing verified in VERIFY.md.
  GitHub repo NOT yet pushed: `gh` is not authenticated in this session
  (see SESSION.md) — local git commit `6b6e8ee` only. NOT submitted.
