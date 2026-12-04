# TailWatch — TODO / next steps

## Immediate (Dec 4)
- [ ] Create public GitHub repo `kjgbc/tailwatch` (or similar name) and push this skeleton.
- [x] Decide the final watchlist of Solana token ids; verify the correct CoinGecko id for JUP — RESOLVED 2026-12-03 (M1): correct id is `jupiter-exchange-solana` ($0.221, ~$735M mcap, rank 78, mint JUPyiwrYJFskUPiHa7hkeR8VUtAeFoSYbKedZNsDvCN). `jupiter-exchange-token` does not exist in CoinGecko's coin list; `jupiter` is an unrelated micro-cap. All 6 watchlist ids verified live in `src/watchlist.py`.
- [x] Pin the Tail Score v1 weights — PINNED 2026-12-04 (M2): liquidity 30 / pool age 15 / holder concentration 20 / security flags 20 / sell pressure 15. 24h volume moved OUT of the score into the memo as context (volume without liquidity is a thin-market tell, not quality). Gated fields degrade gracefully with weight renormalisation, never invented.

## Dec 4–5 — M1 Data layer — DONE 2026-12-03
- [x] `src/coingecko_client.py`: key-aware client, JSON cache, 429 backoff.
- [x] Fetchers: trending pools, new pools, watchlist prices, token info, top holders (`src/fetchers.py`; token info / top holders / per-address price return `available=False` on 401 without a key — verified live).
- [x] Test script that prints one scored token end to end on the free tier (`tests/test_data_layer.py` — PASS, exit 0, 2026-12-03 14:28 UTC: STONK/SOL provisional Tail Score 86.4/100). Also added `src/watchlist.py` (verified ids), `.env.example`, `.gitignore`.

## Dec 6–7 — M2 Scoring engine — DONE 2026-12-04
- [x] `src/scorer.py` + unit tests on real fetched data — DONE 2026-12-04 02:13 UTC: `src/scorer.py` (Tail Score v1, deterministic rules-only, hard caps: liquidity <$1k -> max 25, age <6h -> max 50; verdict bands Strong/Watch/Risky/Avoid; memo template citing real numbers + GeckoTerminal link + "Data by CoinGecko API"). `tests/test_scorer.py`: 27/27 checks PASS (no network). `tests/test_scorer_live.py`: PASS on live free-tier data — top 5 trending pools scored (STONK/SOL 83.6 Strong, CLAUDIA/SOL 82.4, SI/NVDAx 80.1, JOB/SOL 77.7, QI/SOL 75.0), all degraded=True (holder/security gated, 401), deterministic, in range, best-first.
- [ ] Memo template: score, reasons, source links, "Data by CoinGecko API" — DONE as `ScoreResult.memo()` in scorer.py (see live-test output above); the standalone `src/brief.py` writer (M3) still to build.

## Dec 8–9 — M3 Daily brief generator — DONE 2026-12-04
- [x] `src/brief.py`: brief.md + thread.txt + index.html from one run — DONE 2026-12-04 02:16 UTC: deterministic renderers (pure functions over BriefInput; no clock/network inside) — market snapshot/watchlist, top 5 gainers/losers with grounded "why it moved" notes (no invented catalyst), top 5 Tail Scores, top 5 new pools, rule-based signals (strong picks, sell pressure <40% buys, thin liquidity <$10k, brand-new pools <24h, watchlist extremes), methodology + endpoint sources, "Data by CoinGecko API" throughout. Thread draft packs into numbered posts, every post ≤280 chars (asserted). HTML page is self-contained, escapes pool names. CLI: `python3 -m src.brief [--sample] [--date] [--out-dir]`; `--sample` uses a fixed in-repo fixture, byte-identical on rerun.
- [x] Tests `tests/test_brief.py` — 48/48 PASS (no network): sections, figures, determinism, thread length/numbering, mover order, all signal branches, degraded caveat, empty input, HTML escaping, CLI --sample end-to-end byte-identical.
- [x] Sample brief committed at `briefs/2026-12-04/` (brief.md + thread.txt + index.html). Live end-to-end run also verified 2026-12-04 02:16 UTC: 20 trending + 20 new pools scored, 6 watchlist prices, all three files written (served from M1 cache; full fetch → score → render path exercised).

## Dec 10–11 — M4 Blink + dashboard — DONE 2026-12-04
- [x] Solana Action/Blink endpoint for on-demand token check. — DONE 2026-12-04 ~03:50 UTC: `src/blink.py` (stdlib only): GET metadata with `{token}` parameter, POST returns a spec-compliant memo transaction (0 SOL moves; only the Memo program is invoked) + full memo in `message`. Token lookup matches the mint against live trending/new pools; unknown mints return an honest error, never a fabricated score. `tests/test_blink.py`: 38/38 PASS (no network). Live end-to-end verified on the real server: STONK/SOL 84.2/100 Strong, memo tx 250 bytes; BONK (not in today's trending/new lists) correctly returns the honest not-found error. BONK mint verified via /coins/bonk: `DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263`.
- [x] Static dashboard polish; 2–4 screenshots/GIFs for the README. — DONE 2026-12-04: `src/dashboard.py` renders `dashboard/index.html` (hero, score bars, movers, watchlist, new pools, signals, Blink docs, brief links) from a real BriefInput; 4 real screenshots in `docs/screenshots/` taken with headless Chromium (dashboard desktop + mobile, brief page, top-scores table), embedded in README.md. Dashboard shows the sample fixture, labelled "Sample data" on the page. `docs/icon.png` (512px, Pillow-drawn) serves as the Blink icon via the future public-repo raw URL.
- [x] Listing verification — DONE 2026-12-04: `VERIFY.md`. Analytics + AI Agents listings both read live. Requirements confirmed (live app/demo or repo link, public GitHub repo, ≤3-min video, README with setup + .env.example + How CoinGecko API is used + How Solana is used + 2–4 screenshots/GIFs, CoinGecko attribution). Deadline 2026-12-15 23:59 UTC = 2026-12-16 07:59 CST, results 2026-12-22. AGENT_ALLOWED = YES (listings explicitly instruct AI-coding-tool setup; AI Agents FAQ welcomes research/monitoring/reporting agents). No KYC step stated on the listings; USDC is paid by Superteam through Earn — prize claim is a user step via their Superteam Earn account. **TRACK FLAG: this task asked to verify the Analytics track, but the build was scoped for AI Agents (SESSION.md decision). Both tracks have identical requirements/prizes; recommendation is to stay with AI Agents — parent to confirm. One project, one track.**
- [ ] **GitHub repo `kjgbc/tailwatch` — BLOCKED, not pushed.** Local git repo initialised and committed (`6b6e8ee`, main branch) but `gh` is not authenticated in this session (`gh auth status`: "You are not logged into any GitHub hosts"; `gh repo create` fails with "please run: gh auth login"). No token is available to this session and none was requested. **User step:** run `gh auth login` (or provide a token to an authorised session) then `gh repo create kjgbc/tailwatch --public --source=. --push` from this directory. Until then the repo exists only locally — NOT public, NOT submitted.

## Dec 12 — M5 Analyst key (HARD DEADLINE 23:59 UTC)
- [ ] **CoinGecko Analyst access form — MUST be filled by the user (or by an agent the user authorises) by 2026-12-12 23:59 UTC.** Do NOT submit it from this cloud session without the user explicitly asking.
- [ ] Form URL: https://tally.so/r/4arjxO (linked from every track listing as "access form").
- [ ] What the form asks (as read 2026-12-03; the text crawl showed 6 fields — confirm on the live form before submitting, as Tally may render further fields):
  1. **Email address** — "We'll send your hackathon API access here." → put: the user's hackathon/contact email (the one tied to the Superteam Earn profile; the key is emailed here).
  2. **Name** → put: the entrant's name as on the Superteam Earn profile.
  3. **X (Twitter) handle or profile link** (optional) → put: the user's X handle/profile URL if available, else leave blank.
  4. **Link to your Superteam Earn profile** → put: the full URL of the user's Superteam Earn profile (used to match registration to hackathon participation).
  5. **GitHub profile URL** (optional) → put: https://github.com/kjgbc
  6. **Country of current residence** → put: the user's country of residence (required for eligibility; note the listing points to CoinGecko regional eligibility requirements).
- [ ] After submitting, watch the email from step 1 for the API key (Analyst plan, 500k calls, 500 RPM, free until 2026-12-31). Put the key in `.env` only — never in the repo.
- [ ] If the form shows extra fields not listed above (e.g. track or project name), fill them with: track "AI Agents", project "TailWatch — Solana Long-Tail Daily Scout".
- [ ] If the key has not arrived by Dec 13, email support@coingecko.com — do not request a second key (against access terms).

## Dec 13–14 — M6 Demo + polish
- [ ] Demo video script (≤ 3 min): 1) Blink check on one token, 2) today's brief page, 3) thread draft, 4) how CoinGecko + Solana are used. — SCRIPT DONE 2026-12-03; VIDEO FILE BUILT 2026-12-04: `demo-video/tailwatch-demo.mp4` (2:30, from real screenshots, captioned, no voiceover).
- [ ] Record + publish the video (YouTube / Loom / X, public link). — STILL OPEN (user step): upload the built mp4 and paste the public link into README.md + submission.
- [ ] Judge run-through from a clean checkout following only the README.

## Dec 15 — M7 Submit (HARD DEADLINE 23:59 UTC)
- [ ] Repo public, video public, README complete with screenshots.
- [ ] Submit on Superteam Earn: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/ — requires the user's Superteam account; the final submit click is a user step (or an explicitly authorised agent step), not something this cloud session does silently.
- [ ] Submission needs: project name, public GitHub repo link, demo video link, "How CoinGecko API is used", "How Solana is used", team X handles.

## Blockers / user-only steps (nothing here can be done by the cloud session alone)
1. **Analyst access form** (by Dec 12, 23:59 UTC) — needs the user's email, name, Superteam profile link, country. See above.
2. **Superteam Earn submission** (by Dec 15, 23:59 UTC) — needs the user's Superteam account.
3. **Demo video** — needs recording/publishing (voice/screen); a cloud agent can draft the script and assemble assets but cannot publish to the user's YouTube/X.
4. **"Build in public" posts** — the listing suggests posting progress on X tagging @coingecko_api and @superteam; optional, user account needed.
