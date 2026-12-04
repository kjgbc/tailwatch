# TailWatch — Listing verification (VERIFY.md)

Verified 2026-12-04 ~03:45 UTC by reading the live Superteam Earn listing
pages (text crawl) plus secondary coverage (Solana Compass, SolanaHub).
No accounts created, no forms submitted, no wallet used.

## Listings checked

- **Analytics, Data & Media (task's ask):**
  https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data/
- **AI Agents (project's chosen track):**
  https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/

Both listings carry identical submission requirements, eligibility, prizes
and deadlines. The only differences are the track description, the idea
prompts, and the judging lens.

## Submission requirements — CONFIRMED (identical on both listings)

- [ ] A link to your live app or demo. **If there's no UI (an agent or
      bot), link the repo.** (TailWatch qualifies: agent + static pages;
      repo link is acceptable.)
- [ ] A public GitHub repo.
- [ ] A demo video of up to 3 minutes (YouTube, Loom or X), viewable by
      anyone with the link.
- [ ] A README with setup steps and an `.env.example` (no real keys), a
      short "How CoinGecko API is used" section, a short "How Solana is
      used" section, **two to four screenshots or GIFs**, and (for an
      existing project) what was built from 1 Dec onwards.
- [ ] CoinGecko API data attributed wherever it's shown (attribution guide).
- [ ] Anything else (docs, deck) goes in the repo.

## Deadline — CONFIRMED

- **Submissions close 2026-12-15 23:59 UTC = 2026-12-16 07:59 CST.**
  The listing body text does not print the deadline inline; it comes from
  the listing metadata, corroborated by Solana Compass
  ("Submissions close … 15 December, 23:59 UTC") and SolanaHub
  ("deadline … 15 December 2026, 23:59:59 UTC … Results … 22 December
  2026, 12:00 UTC").
- **Results: 2026-12-22.**
- **Analyst access form deadline: 2026-12-12 23:59 UTC** (form:
  https://tally.so/r/4arjxO) — user step, do NOT submit from this session.

## Prizes — CONFIRMED (per track)

- 1st: $3,000 USDC + 1-year CoinGecko API Lite plan (stated value $5,988)
- 2nd: $2,000 USDC + 1-year CoinGecko API Lite plan
- 3rd: $1,250 USDC + 1-year CoinGecko API Lite plan
- 4th / 5th: 1-year CoinGecko API Analyst plan only (stated value $1,548)
  — **no USDC**.
- Total USDC across all four tracks: $25,000. The "$100,000+" headline
  includes the stated value of API plans, which is not cash.
- Plan prizes are applied to the winner's own CoinGecko account (winner
  sends the account email via a private form within 14 days of the
  22 Dec announcement; applied by 15 Jan 2027). Not transferable, not cash.

## Agent-built entries — ALLOWED (AGENT_ALLOWED = YES)

- The listings explicitly instruct builders to set up AI coding tools:
  "Add the CoinGecko MCP server, Docs MCP and Agent Skill so your coding
  agent knows the API. Setup guides for Claude Code, Cursor, Codex…"
- AI Agents track FAQ: "Does my agent have to trade? No. Research,
  monitoring and reporting agents are just as welcome." / "Can my agent
  move funds by itself? Yes. How much your agent does on its own is your
  call."
- No rule anywhere on either listing prohibits agent-built entries.
  Disqualifiers are: slides/mock-ups/concept video without a working
  build; mentioning CoinGecko without meaningfully using the API; a
  Builder-Kit recipe reskin; leaked API keys; fabricated results; one
  project entered in several tracks.

## KYC / prize claim — what the listing actually says

- **No KYC step is stated on either listing page.** USDC is "paid by
  Superteam through Earn" — i.e. the prize is claimed/paid via the
  winner's Superteam Earn account, which is a **user step** (needs the
  user's Superteam account and their payout wallet).
- Participation is "subject to Superteam Earn's terms and CoinGecko's
  regional eligibility requirements" (linked from the listing). The
  user's country of residence is collected on the Analyst access form.
- Nothing in the listing says an agent may claim the prize; the claim
  path runs through the user's own Earn profile. This session does not
  submit, does not log in, and does not touch the user's wallet.

## Track decision — FLAG (needs parent confirmation, not decided here)

- **This task asked to verify the Analytics track. The project was
  scoped (SESSION.md, 2026-12-03) for the AI Agents track.**
- Both tracks have identical requirements and prizes, so the choice is
  purely about the judging lens:
  - AI Agents lens: "does it act reliably on its own, and are its
    answers grounded in data?" — TailWatch is an autonomous agent; the
    Blink + daily scout fit the track's own idea prompts (due-diligence
    agent, "why did it move" agent, new-pool scout) almost verbatim.
  - Analytics lens: "is the insight original and accurate, and would
    people share it?" — the daily brief fits too, but the bar is
    originality/shareability of the insight.
- The listings' own FAQ: "If the main thing you built is the agent,
  enter AI Agents. … If people mainly read what it produces, enter
  Analytics."
- **One project, one track** — the same project cannot be entered in
  both. Recommendation (not a decision): stay with AI Agents, the track
  the build was designed for. If the parent wants Analytics instead,
  only the README track label + submission URL change; the build is
  the same.
