# TailWatch — Demo video script / storyboard (≤ 3 min)

**Status: VIDEO FILE BUILT 2026-12-04 — `demo-video/tailwatch-demo.mp4` (2:30, 1280x720, 4.8 MB).** Program-generated from the real screenshots in `docs/screenshots/` (dashboard scroll, top-scores table, brief page, mobile dashboard) with caption narration; no voiceover. Frames spot-checked. The pages shown are labelled "Sample data" on-screen (deterministic fixture). **Still to do (user step): upload to YouTube / Loom / X as public / anyone-with-link and paste the link into README.md + the Superteam submission.** Recording and publishing need the user's YouTube / Loom / X account.
Target length: **2 min 30 s** (hard cap 3:00). Format: screen recording
with voiceover, 1080p. No API keys, no wallet secrets, no real funds on
screen at any point.

## Shot list

| # | Time | On screen | Voiceover (approx. words) |
|---|---|---|---|
| 0 | 0:00–0:10 | Dashboard hero (`dashboard/index.html`): "TailWatch — Solana Long-Tail Daily Scout" | "TailWatch is an autonomous agent that watches the long tail of Solana tokens and publishes a grounded daily brief — every number from the CoinGecko API." |
| 1 | 0:10–0:45 | Blink demo: terminal `python3 -m src.blink --check <STONK mint>` → memo prints; then the Action JSON (`message` + `transaction`) in a wallet/Blink preview | "First, the on-demand check. Paste any Solana token address into the Blink and you get a due-diligence memo — Tail Score 84.2 out of 100 for STONK, Strong — with the score carried in a Memo transaction. Read-only: no SOL moves." |
| 2 | 0:45–1:20 | Dashboard: Top Tail Scores table with score bars; click through to a GeckoTerminal pool link | "The agent runs daily: it screens trending and new Solana pools, scores each one on liquidity, pool age, holder concentration, security flags and sell pressure — and shows its working, not just a number." |
| 3 | 1:20–1:50 | Dashboard: Top movers + Signals sections; brief.md open beside it | "The daily brief adds the biggest movers with a grounded 'why it moved' note — only what the data shows — plus rule-based signals: strong picks, sell pressure, thin liquidity." |
| 4 | 1:50–2:15 | Terminal: `python3 -m src.brief --sample` → files written; `thread.txt` open | "Everything is reproducible from the README: one command regenerates the brief, the thread draft and the dashboard. Tests: 27 scorer checks, 48 brief checks, 38 Blink checks — all passing." |
| 5 | 2:15–2:30 | Dashboard footer + repo README (How CoinGecko API is used / How Solana is used) | "CoinGecko data drives the whole product; Solana onchain data and the Action/Blink are how it's used. Data by CoinGecko API." |

## Assets needed at record time

- `dashboard/index.html` (M4, done) and `briefs/2026-12-04/index.html` (M3, done)
- A live Blink check on a trending pool (STONK mint
  `6GmAFSYs4gk3FDao5FzzySQpPZaWsa4rUJHacpMpUNgx`, scored 84.2 live on
  2026-12-04) — re-run at record time so the numbers are current
- Screenshots in `docs/screenshots/` (M4) for the README; reuse frames

## Recording checklist (user step)

- [ ] Record screen + voiceover, ≤ 3:00, 1080p
- [ ] No keys/secrets visible (`.env` never on screen; terminal history clean)
- [ ] Upload to YouTube / Loom / X as **public / anyone-with-link**
- [ ] Paste the public link into README.md and the Superteam submission
