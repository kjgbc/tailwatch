#!/usr/bin/env python3
"""TailWatch — M3 daily-brief generator.

Takes M2 scorer output (ranked pools) + M1 watchlist prices and renders
one day's brief as Markdown + an X-thread draft + a static HTML page.

Deterministic by design: the render functions take an explicit
``BriefInput`` (fixed date, fixed generated-at timestamp, pre-scored
pools) and produce byte-identical output for the same input. No network,
no randomness, no ``datetime.now()`` inside the renderers — ``main()``
supplies the timestamp once. Sorting always has an explicit tie-break
(pool address), so equal scores/changes order the same way every run.

"Why it moved" notes are templated from the same fetched numbers as the
score (price change, 24h volume, liquidity, buy/sell counts). When the
fetched data contains no catalyst, the note says so instead of inventing
one — a price move with no observed catalyst is reported as exactly that.

Sections in the brief:
  1. Market snapshot — watchlist prices (SOL, JUP, RAY, BONK, POPCAT, WIF)
  2. Top movers — biggest 24h gainers / losers among trending pools
  3. Top scored — best Tail Scores among trending pools
  4. New pools to watch — best Tail Scores among new pools
  5. Signals — rule-based flags (strong picks, sell pressure, thin
     liquidity, brand-new pools, watchlist extremes)
  6. Methodology + sources — weights, caps, endpoints, degraded caveat

Usage:
    python3 -m src.brief [--sample] [--date YYYY-MM-DD] [--out-dir DIR]
    python3 src/brief.py --sample --out-dir briefs/2026-12-04

  --sample  build the brief from the fixed in-repo fixture (no network,
            byte-identical every run) — the verification path.
  (default) fetch live via the M1 fetchers, score via the M2 scorer,
            write brief.md + thread.txt + index.html to briefs/<date>/.

Data by CoinGecko API.
"""

from __future__ import annotations

import argparse
import html as html_lib
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.fetchers import Pool, TokenPrice, fetch_new_pools, fetch_trending_pools, fetch_watchlist_prices  # noqa: E402
from src.scorer import WEIGHTS, ScoreResult, rank_pools  # noqa: E402
from src.coingecko_client import make_client  # noqa: E402
from src.watchlist import WATCHLIST_IDS  # noqa: E402

TRENDING_ENDPOINT = "/onchain/networks/solana/trending_pools"
NEW_POOLS_ENDPOINT = "/onchain/networks/solana/new_pools"
PRICE_ENDPOINT = "/simple/price"

MAX_THREAD_POST_CHARS = 280
TOP_MOVERS_N = 5
TOP_SCORED_N = 5
TOP_NEW_N = 5

# Fixed "now" for the sample fixture — the sample brief must be
# byte-identical on every run, whenever it is generated.
SAMPLE_NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
SAMPLE_DATE = "2026-12-04"


@dataclass
class ScoredPool:
    """A pool paired with its M2 score."""

    pool: Pool
    score: ScoreResult


@dataclass
class BriefInput:
    """Everything the renderers need — no hidden inputs, no live calls."""

    date_str: str  # YYYY-MM-DD (UTC)
    generated_at: str  # ISO timestamp, supplied once by main()
    trending: list[ScoredPool] = field(default_factory=list)  # best-first by score
    new_pools: list[ScoredPool] = field(default_factory=list)  # best-first by score
    watchlist: list[TokenPrice] = field(default_factory=list)
    degraded: bool = True  # True while holder/security data is gated
    sources: list[str] = field(
        default_factory=lambda: [TRENDING_ENDPOINT, NEW_POOLS_ENDPOINT, PRICE_ENDPOINT]
    )
    fetch_notes: list[str] = field(default_factory=list)  # e.g. cache / failure notes


# -- formatting helpers -----------------------------------------------------

def _fmt_usd(value: float | None) -> str:
    """Compact USD: $2.1B / $12.3M / $45.6k / $123. ``None`` -> 'n/a'."""
    if value is None:
        return "n/a"
    if value >= 1_000_000_000:
        return f"${value / 1_000_000_000:.1f}B"
    if value >= 1_000_000:
        return f"${value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"${value / 1_000:.1f}k"
    return f"${value:,.0f}"


def _fmt_price(value: float | None) -> str:
    if value is None:
        return "n/a"
    if value >= 1:
        return f"${value:,.2f}"
    if value >= 0.01:
        return f"${value:.4f}"
    # Micro-cap prices (e.g. BONK $0.00001234): enough decimals to show
    # the first significant digits, trailing zeros stripped.
    return "$" + f"{value:.8f}".rstrip("0").rstrip(".")


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:+.1f}%"


def _pool_age_hours(pool: Pool, now: datetime) -> float | None:
    if not pool.pool_created_at:
        return None
    try:
        created = datetime.fromisoformat(pool.pool_created_at.replace("Z", "+00:00"))
    except ValueError:
        return None
    return max(0.0, (now - created).total_seconds() / 3600.0)


def _buy_share(pool: Pool) -> float | None:
    buys, sells = pool.txns_h24_buys, pool.txns_h24_sells
    if buys is not None and sells is not None and (buys + sells) > 0:
        return buys / (buys + sells)
    return None


def _gecko_link(pool: Pool) -> str:
    return f"https://www.geckoterminal.com/solana/pools/{pool.pool_address}"


def score_pools(
    pools: list[Pool], now: datetime | None = None
) -> list[ScoredPool]:
    """Score pools with the M2 scorer and pair each with its result,
    best-first. Thin wrapper so the brief never re-implements scoring."""
    ranked = rank_pools(pools, now=now)
    by_address = {p.pool_address: p for p in pools}
    return [ScoredPool(by_address[r.pool_address], r) for r in ranked]


# -- derived sections (pure functions over BriefInput) ----------------------

def _top_movers(
    trending: list[ScoredPool],
) -> tuple[list[ScoredPool], list[ScoredPool]]:
    """Biggest 24h gainers / losers. Sort key is explicit and deterministic:
    change desc (gainers) / change asc (losers), ties broken by address."""
    with_change = [sp for sp in trending if sp.pool.price_change_h24 is not None]
    gainers = sorted(
        [sp for sp in with_change if sp.pool.price_change_h24 > 0],
        key=lambda sp: (-sp.pool.price_change_h24, sp.pool.pool_address),
    )[:TOP_MOVERS_N]
    losers = sorted(
        [sp for sp in with_change if sp.pool.price_change_h24 < 0],
        key=lambda sp: (sp.pool.price_change_h24, sp.pool.pool_address),
    )[:TOP_MOVERS_N]
    return gainers, losers


def _why_it_moved(sp: ScoredPool) -> str:
    """Grounded 'why it moved' note: only numbers present in the fetched
    pool data. No catalyst in the data -> say so, never invent one."""
    p = sp.pool
    bits = [f"{_fmt_pct(p.price_change_h24)} in 24h"]
    if p.volume_usd_h24 is not None:
        bits.append(f"on {_fmt_usd(p.volume_usd_h24)} 24h volume")
    if p.liquidity_usd is not None:
        bits.append(f"liquidity {_fmt_usd(p.liquidity_usd)}")
    share = _buy_share(p)
    if share is not None and p.txns_h24_buys is not None:
        bits.append(
            f"{p.txns_h24_buys} buys vs {p.txns_h24_sells} sells "
            f"({share:.0%} buys)"
        )
    note = "; ".join(bits) + f". Tail Score {sp.score.score:.1f} ({sp.score.verdict})."
    note += (
        " No catalyst in the fetched CoinGecko data — price move only; "
        "no news or holder event observed."
    )
    return note


def _signals(inp: BriefInput, now: datetime) -> list[str]:
    """Rule-based signals. Every signal names the pool/token and the
    number that triggered it; nothing here is a prediction."""
    out: list[str] = []
    for sp in inp.trending[:TOP_SCORED_N]:
        if sp.score.verdict == "Strong":
            out.append(
                f"Strong pick: {sp.pool.name} — Tail Score "
                f"{sp.score.score:.1f}/100, liquidity "
                f"{_fmt_usd(sp.pool.liquidity_usd)}."
            )
    for sp in inp.trending:
        share = _buy_share(sp.pool)
        if share is not None and share < 0.40:
            out.append(
                f"Sell pressure: {sp.pool.name} — only {share:.0%} buys "
                f"in 24h ({sp.pool.txns_h24_buys} buys vs "
                f"{sp.pool.txns_h24_sells} sells)."
            )
        if sp.pool.liquidity_usd is not None and sp.pool.liquidity_usd < 10_000:
            out.append(
                f"Thin liquidity: {sp.pool.name} — "
                f"{_fmt_usd(sp.pool.liquidity_usd)} in the pool; "
                "easy to move, hard to exit."
            )
    for sp in inp.new_pools[:TOP_NEW_N]:
        age_h = _pool_age_hours(sp.pool, now)
        if age_h is not None and age_h < 24:
            out.append(
                f"Brand-new pool: {sp.pool.name} — {age_h:.1f}h old, "
                f"Tail Score {sp.score.score:.1f} "
                f"(new-pool cap applies under 6h)."
            )
    priced = [t for t in inp.watchlist if t.change_24h_pct is not None]
    if priced:
        best = max(priced, key=lambda t: (t.change_24h_pct, t.symbol))
        worst = min(priced, key=lambda t: (t.change_24h_pct, t.symbol))
        if best.change_24h_pct >= 5:
            out.append(
                f"Watchlist gainer: {best.symbol} "
                f"{_fmt_pct(best.change_24h_pct)} in 24h."
            )
        if worst.change_24h_pct <= -10:
            out.append(
                f"Watchlist sell-off: {worst.symbol} "
                f"{_fmt_pct(worst.change_24h_pct)} in 24h."
            )
    if inp.degraded:
        out.append(
            "Scores are provisional: holder-concentration and mint/freeze "
            "data are unavailable without the Analyst key, so Tail Scores "
            "are renormalised over liquidity, age and sell pressure only — "
            "check before swapping."
        )
    if not out:
        out.append("No strong signals today — nothing in the top pools or "
                  "watchlist crossed a signal threshold.")
    return out


# -- renderers (pure: same BriefInput -> same output, byte for byte) --------

def render_brief_markdown(inp: BriefInput, now: datetime) -> str:
    gainers, losers = _top_movers(inp.trending)
    signals = _signals(inp, now)
    lines = [
        f"# TailWatch daily brief — {inp.date_str}",
        "",
        "Solana long-tail scout: top movers, top Tail Scores, new pools, "
        "and signals. Every figure comes from the CoinGecko API; nothing "
        "here is a prediction or financial advice.",
        "",
        f"Generated: {inp.generated_at} (UTC) · Data by CoinGecko API.",
        "",
    ]
    if inp.fetch_notes:
        for note in inp.fetch_notes:
            lines.append(f"> Note: {note}")
        lines.append("")
    if inp.degraded:
        lines.append(
            "> ⚠️ Scores are provisional — holder and security data "
            "unavailable (Analyst key required). See Methodology."
        )
        lines.append("")

    # 1. Market snapshot / watchlist
    lines += ["## Market snapshot — watchlist", ""]
    if inp.watchlist:
        lines.append("| Token | Price | 24h change | 24h volume | Market cap |")
        lines.append("|---|---|---|---|---|")
        for t in inp.watchlist:
            lines.append(
                f"| {t.symbol} | {_fmt_price(t.price_usd)} | "
                f"{_fmt_pct(t.change_24h_pct)} | "
                f"{_fmt_usd(t.volume_24h_usd)} | "
                f"{_fmt_usd(t.market_cap_usd)} |"
            )
        lines.append("")
    else:
        lines.append("No watchlist prices fetched for this run.")
        lines.append("")

    # 2. Top movers
    lines += ["## Top movers (trending pools, 24h)", ""]
    if gainers:
        lines.append("### Biggest gainers")
        lines.append("")
        for sp in gainers:
            lines.append(
                f"- **{sp.pool.name}** ({_fmt_pct(sp.pool.price_change_h24)}) — "
                f"{_why_it_moved(sp)} "
                f"[pool]({_gecko_link(sp.pool)})"
            )
        lines.append("")
    if losers:
        lines.append("### Biggest losers")
        lines.append("")
        for sp in losers:
            lines.append(
                f"- **{sp.pool.name}** ({_fmt_pct(sp.pool.price_change_h24)}) — "
                f"{_why_it_moved(sp)} "
                f"[pool]({_gecko_link(sp.pool)})"
            )
        lines.append("")
    if not gainers and not losers:
        lines.append("No trending pools with 24h price-change data this run.")
        lines.append("")

    # 3. Top scored
    lines += ["## Top Tail Scores (trending pools)", ""]
    if inp.trending:
        for i, sp in enumerate(inp.trending[:TOP_SCORED_N], 1):
            first_reason = sp.score.reasons[0] if sp.score.reasons else ""
            lines.append(
                f"{i}. **{sp.pool.name}** — {sp.score.score:.1f}/100 "
                f"({sp.score.verdict}) — {first_reason} "
                f"[pool]({_gecko_link(sp.pool)})"
            )
        lines.append("")
    else:
        lines.append("No trending pools scored this run.")
        lines.append("")

    # 4. New pools
    lines += ["## New pools to watch", ""]
    if inp.new_pools:
        for i, sp in enumerate(inp.new_pools[:TOP_NEW_N], 1):
            age_h = _pool_age_hours(sp.pool, now)
            age = f"{age_h:.1f}h old" if age_h is not None else "age unknown"
            lines.append(
                f"{i}. **{sp.pool.name}** — {sp.score.score:.1f}/100 "
                f"({sp.score.verdict}), {age}, liquidity "
                f"{_fmt_usd(sp.pool.liquidity_usd)} "
                f"[pool]({_gecko_link(sp.pool)})"
            )
        lines.append("")
    else:
        lines.append("No new pools scored this run.")
        lines.append("")

    # 5. Signals
    lines += ["## Signals", ""]
    for s in signals:
        lines.append(f"- {s}")
    lines.append("")

    # 6. Methodology + sources
    weights = ", ".join(f"{k} {v}" for k, v in WEIGHTS.items())
    lines += [
        "## Methodology & sources",
        "",
        f"Tail Score v1 weights: {weights}. 24h volume is context only, "
        "not part of the score. Hard caps: liquidity < $1,000 caps the "
        "score at 25; pool age < 6h caps it at 50. Verdicts: ≥75 Strong, "
        "50–74 Watch, 25–49 Risky, <25 Avoid.",
        "",
        "Sources (CoinGecko API):",
        "",
    ]
    for src in inp.sources:
        lines.append(f"- `{src}`")
    lines += [
        "",
        "Not financial advice. Scores are a screening aid, not a "
        "recommendation — always check the pool yourself before swapping.",
        "",
        "Data by CoinGecko API.",
        "",
    ]
    return "\n".join(lines)


def render_thread(inp: BriefInput, now: datetime) -> str:
    """X-thread draft: short posts, each <= 280 chars, numbered i/N.

    Built by packing content lines into posts greedily, reserving room
    for the 'i/N ' prefix; the count is fixed in a second pass so the
    numbering itself can never push a post over the limit.
    """
    gainers, losers = _top_movers(inp.trending)
    chunks: list[str] = [
        f"TailWatch {inp.date_str} — Solana long-tail daily brief. "
        "Top movers, top Tail Scores, new pools. Data by CoinGecko API.",
    ]
    if inp.watchlist:
        priced = [t for t in inp.watchlist if t.change_24h_pct is not None]
        if priced:
            best = max(priced, key=lambda t: (t.change_24h_pct, t.symbol))
            worst = min(priced, key=lambda t: (t.change_24h_pct, t.symbol))
            chunks.append(
                f"Watchlist: SOL {_fmt_pct(next((t.change_24h_pct for t in inp.watchlist if t.symbol == 'SOL'), None))} "
                f"24h. Best: {best.symbol} {_fmt_pct(best.change_24h_pct)}. "
                f"Worst: {worst.symbol} {_fmt_pct(worst.change_24h_pct)}."
            )
    if gainers:
        top = gainers[0]
        chunks.append(
            f"Top gainer: {top.pool.name} {_fmt_pct(top.pool.price_change_h24)} "
            f"24h, {_fmt_usd(top.pool.volume_usd_h24)} volume, "
            f"Tail Score {top.score.score:.1f}."
        )
    if losers:
        top = losers[0]
        chunks.append(
            f"Top loser: {top.pool.name} {_fmt_pct(top.pool.price_change_h24)} "
            f"24h, Tail Score {top.score.score:.1f}."
        )
    for sp in inp.trending[:TOP_SCORED_N]:
        chunks.append(
            f"Tail Score {sp.score.score:.1f} ({sp.score.verdict}): "
            f"{sp.pool.name}, liquidity {_fmt_usd(sp.pool.liquidity_usd)}."
        )
    for sp in inp.new_pools[:2]:
        chunks.append(
            f"New pool: {sp.pool.name} — {sp.score.score:.1f}/100 "
            f"({sp.score.verdict}), liquidity "
            f"{_fmt_usd(sp.pool.liquidity_usd)}."
        )
    for s in _signals(inp, now)[:2]:
        chunks.append(s)
    if inp.degraded:
        chunks.append(
            "Scores are provisional: holder/security data needs the "
            "Analyst key. Not financial advice. Full brief in the repo."
        )
    else:
        chunks.append("Not financial advice. Full brief in the repo.")

    # Greedy pack with room reserved for the "i/N " prefix (max "99/99 ").
    reserve = 6
    posts: list[str] = []
    current = ""
    for chunk in chunks:
        for piece in _split_chunk(chunk, MAX_THREAD_POST_CHARS - reserve):
            if not current:
                current = piece
            elif len(current) + 1 + len(piece) <= MAX_THREAD_POST_CHARS - reserve:
                current += " " + piece
            else:
                posts.append(current)
                current = piece
    if current:
        posts.append(current)
    total = len(posts)
    numbered = [f"{i + 1}/{total} {p}" for i, p in enumerate(posts)]
    assert all(len(p) <= MAX_THREAD_POST_CHARS for p in numbered), (
        "thread post over 280 chars — packing bug"
    )
    return "\n\n".join(numbered) + "\n"


def _split_chunk(text: str, limit: int) -> list[str]:
    """Split one chunk into <= limit pieces on word boundaries."""
    if len(text) <= limit:
        return [text]
    words, out, current = text.split(), [], ""
    for word in words:
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= limit:
            current += " " + word
        else:
            out.append(current)
            current = word
    if current:
        out.append(current)
    return out


def render_html(inp: BriefInput, now: datetime) -> str:
    """Static dashboard page for the day: same content as the Markdown
    brief, self-contained (inline CSS, no external assets)."""
    gainers, losers = _top_movers(inp.trending)
    signals = _signals(inp, now)
    esc = html_lib.escape

    def rows(items, kind: str) -> str:
        out = []
        for sp in items:
            if kind == "mover":
                out.append(
                    "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td>"
                    "<td>{:.1f} ({})</td><td><a href=\"{}\">pool</a></td></tr>".format(
                        esc(sp.pool.name),
                        _fmt_pct(sp.pool.price_change_h24),
                        _fmt_usd(sp.pool.volume_usd_h24),
                        _fmt_usd(sp.pool.liquidity_usd),
                        sp.score.score,
                        esc(sp.score.verdict),
                        esc(_gecko_link(sp.pool), quote=True),
                    )
                )
            else:
                age_h = _pool_age_hours(sp.pool, now)
                age = f"{age_h:.1f}h" if age_h is not None else "n/a"
                out.append(
                    "<tr><td>{}</td><td>{:.1f} ({})</td><td>{}</td>"
                    "<td>{}</td><td><a href=\"{}\">pool</a></td></tr>".format(
                        esc(sp.pool.name),
                        sp.score.score,
                        esc(sp.score.verdict),
                        age,
                        _fmt_usd(sp.pool.liquidity_usd),
                        esc(_gecko_link(sp.pool), quote=True),
                    )
                )
        return "\n".join(out)

    watch_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            esc(t.symbol),
            _fmt_price(t.price_usd),
            _fmt_pct(t.change_24h_pct),
            _fmt_usd(t.volume_24h_usd),
            _fmt_usd(t.market_cap_usd),
        )
        for t in inp.watchlist
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>TailWatch daily brief — {esc(inp.date_str)}</title>
<style>
body {{ font-family: system-ui, sans-serif; max-width: 860px; margin: 2rem auto; padding: 0 1rem; color: #1a1a1a; }}
table {{ border-collapse: collapse; width: 100%; margin: 0.5rem 0 1rem; }}
th, td {{ border: 1px solid #ccc; padding: 0.4rem 0.6rem; text-align: left; }}
th {{ background: #f0f0f0; }}
.warn {{ background: #fff8e1; border: 1px solid #e6c200; padding: 0.6rem; }}
footer {{ color: #666; font-size: 0.9rem; margin-top: 2rem; }}
</style>
</head>
<body>
<h1>TailWatch daily brief — {esc(inp.date_str)}</h1>
<p>Generated: {esc(inp.generated_at)} (UTC) &middot; Data by CoinGecko API.</p>
{"<p class='warn'>Scores are provisional &mdash; holder and security data unavailable (Analyst key required).</p>" if inp.degraded else ""}
<h2>Market snapshot — watchlist</h2>
<table><tr><th>Token</th><th>Price</th><th>24h change</th><th>24h volume</th><th>Market cap</th></tr>
{watch_rows or "<tr><td colspan='5'>No watchlist prices fetched for this run.</td></tr>"}
</table>
<h2>Top movers (trending pools, 24h)</h2>
<table><tr><th>Pool</th><th>24h change</th><th>24h volume</th><th>Liquidity</th><th>Tail Score</th><th>Link</th></tr>
{rows(gainers + losers, "mover") or "<tr><td colspan='6'>No trending pools with 24h price-change data this run.</td></tr>"}
</table>
<h2>Top Tail Scores (trending pools)</h2>
<table><tr><th>Pool</th><th>Tail Score</th><th>Pool age</th><th>Liquidity</th><th>Link</th></tr>
{rows(inp.trending[:TOP_SCORED_N], "scored") or "<tr><td colspan='5'>No trending pools scored this run.</td></tr>"}
</table>
<h2>New pools to watch</h2>
<table><tr><th>Pool</th><th>Tail Score</th><th>Pool age</th><th>Liquidity</th><th>Link</th></tr>
{rows(inp.new_pools[:TOP_NEW_N], "scored") or "<tr><td colspan='5'>No new pools scored this run.</td></tr>"}
</table>
<h2>Signals</h2>
<ul>
{''.join(f"<li>{esc(s)}</li>" for s in signals)}
</ul>
<footer>
<p>Tail Score v1 weights: {esc(", ".join(f"{k} {v}" for k, v in WEIGHTS.items()))}. 24h volume is context only, not part of the score. Hard caps: liquidity &lt; $1,000 caps the score at 25; pool age &lt; 6h caps it at 50.</p>
<p>Sources (CoinGecko API): {esc(", ".join(inp.sources))}</p>
<p>Not financial advice. Data by CoinGecko API.</p>
</footer>
</body>
</html>
"""


# -- sample fixture (deterministic, no network) -----------------------------

def _sample_pool(**overrides) -> Pool:
    base = {
        "pool_address": "sample1",
        "name": "AAA / SOL",
        "base_token_id": "solana_aaa",
        "base_token_price_usd": 0.5,
        "price_change_h24": 12.0,
        "volume_usd_h24": 500_000.0,
        "liquidity_usd": 800_000.0,
        "pool_created_at": (SAMPLE_NOW - timedelta(days=45)).isoformat().replace("+00:00", "Z"),
        "txns_h24_buys": 900,
        "txns_h24_sells": 100,
        "fdv_usd": 5_000_000.0,
        "market_cap_usd": 4_000_000.0,
    }
    base.update(overrides)
    return Pool(**base)


def sample_brief_input(date_str: str = SAMPLE_DATE) -> tuple[BriefInput, datetime]:
    """Fixed fixture covering every branch the brief renders: a big
    gainer, a big loser, a thin-liquidity capped pool, a sell-heavy pool,
    a brand-new pool, and a strong scorer. No network, no clock."""
    now = SAMPLE_NOW
    trending = [
        _sample_pool(),  # AAA/SOL: strong, +12%
        _sample_pool(
            pool_address="sample2", name="MOON / SOL",
            price_change_h24=963.0, volume_usd_h24=2_400_000.0,
            liquidity_usd=120_000.0, txns_h24_buys=5200, txns_h24_sells=800,
            pool_created_at=(now - timedelta(days=3)).isoformat().replace("+00:00", "Z"),
        ),
        _sample_pool(
            pool_address="sample3", name="DUMP / SOL",
            price_change_h24=-87.0, volume_usd_h24=900_000.0,
            liquidity_usd=60_000.0, txns_h24_buys=100, txns_h24_sells=900,
            pool_created_at=(now - timedelta(days=10)).isoformat().replace("+00:00", "Z"),
        ),
        _sample_pool(
            pool_address="sample4", name="THIN / SOL",
            price_change_h24=45.0, volume_usd_h24=80_000.0,
            liquidity_usd=500.0, txns_h24_buys=300, txns_h24_sells=50,
            pool_created_at=(now - timedelta(days=2)).isoformat().replace("+00:00", "Z"),
        ),
        _sample_pool(
            pool_address="sample5", name="MID / SOL",
            price_change_h24=-4.0, volume_usd_h24=150_000.0,
            liquidity_usd=250_000.0, txns_h24_buys=400, txns_h24_sells=600,
            pool_created_at=(now - timedelta(days=20)).isoformat().replace("+00:00", "Z"),
        ),
    ]
    new = [
        _sample_pool(
            pool_address="sample6", name="FRESH / SOL",
            price_change_h24=30.0, volume_usd_h24=40_000.0,
            liquidity_usd=25_000.0, txns_h24_buys=200, txns_h24_sells=40,
            pool_created_at=(now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
        ),
        _sample_pool(
            pool_address="sample7", name="SPROUT / SOL",
            price_change_h24=8.0, volume_usd_h24=120_000.0,
            liquidity_usd=400_000.0, txns_h24_buys=700, txns_h24_sells=300,
            pool_created_at=(now - timedelta(days=1)).isoformat().replace("+00:00", "Z"),
        ),
    ]
    watchlist = [
        TokenPrice("solana", "SOL", 65.82, -8.47, 2_100_000_000.0, 33_000_000_000.0),
        TokenPrice("jupiter-exchange-solana", "JUP", 0.221, -8.06, 45_000_000.0, 735_000_000.0),
        TokenPrice("raydium", "RAY", 1.30, -5.2, 30_000_000.0, 380_000_000.0),
        TokenPrice("bonk", "BONK", 0.00001234, 6.5, 120_000_000.0, 950_000_000.0),
        TokenPrice("popcat", "POPCAT", 0.45, -12.3, 25_000_000.0, 440_000_000.0),
        TokenPrice("dogwifcoin", "WIF", 0.62, -9.1, 60_000_000.0, 620_000_000.0),
    ]
    inp = BriefInput(
        date_str=date_str,
        generated_at=now.isoformat(timespec="seconds"),
        trending=score_pools(trending, now=now),
        new_pools=score_pools(new, now=now),
        watchlist=watchlist,
        degraded=True,
        fetch_notes=["Sample data — deterministic fixture, no live fetch."],
    )
    return inp, now


# -- live run (M1 fetchers -> M2 scorer -> renderers) -----------------------

def build_live_input(date_str: str) -> tuple[BriefInput, datetime] | None:
    """Fetch live via M1, score via M2. Returns None only when nothing
    usable was fetched at all (caller exits 1)."""
    now = datetime.now(timezone.utc)
    client = make_client()
    notes: list[str] = []
    trending = fetch_trending_pools(client, limit=20)
    new = fetch_new_pools(client, limit=20)
    prices = fetch_watchlist_prices(client, WATCHLIST_IDS)
    if not trending.available:
        notes.append(f"Trending pools unavailable: {trending.note}")
    elif trending.from_cache:
        notes.append("Trending pools served from local cache.")
    if not new.available:
        notes.append(f"New pools unavailable: {new.note}")
    elif new.from_cache:
        notes.append("New pools served from local cache.")
    if not prices.available:
        notes.append(f"Watchlist prices unavailable: {prices.note}")
    elif prices.from_cache:
        notes.append("Watchlist prices served from local cache.")
    trending_pools = trending.data or []
    new_pools = new.data or []
    if not trending_pools and not new_pools and not (prices.data or []):
        return None
    return BriefInput(
        date_str=date_str,
        generated_at=now.isoformat(timespec="seconds"),
        trending=score_pools(trending_pools, now=now),
        new_pools=score_pools(new_pools, now=now),
        watchlist=prices.data or [],
        degraded=True,  # holder/security gated until the Analyst key arrives
        fetch_notes=notes,
    ), now


def write_brief(inp: BriefInput, now: datetime, out_dir: Path) -> dict[str, Path]:
    """Render all three outputs into out_dir. Returns the paths written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "brief.md": render_brief_markdown(inp, now),
        "thread.txt": render_thread(inp, now),
        "index.html": render_html(inp, now),
    }
    paths = {}
    for name, content in files.items():
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        paths[name] = path
    return paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TailWatch daily-brief generator (M3)")
    parser.add_argument("--date", default=None,
                        help="Brief date YYYY-MM-DD (UTC). Default: today.")
    parser.add_argument("--out-dir", default=None,
                        help="Output directory. Default: briefs/<date>/")
    parser.add_argument("--sample", action="store_true",
                        help="Use the deterministic in-repo fixture (no network).")
    args = parser.parse_args(argv)
    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if args.sample:
        inp, now = sample_brief_input(date_str)
        mode = "sample"
    else:
        built = build_live_input(date_str)
        if built is None:
            print("FAIL: no data fetched (trending, new pools and watchlist "
                  "all unavailable). Brief not written.")
            return 1
        inp, now = built
        mode = "live"
    out_dir = Path(args.out_dir) if args.out_dir else ROOT / "briefs" / date_str
    paths = write_brief(inp, now, out_dir)
    print(f"TailWatch daily brief ({mode}) — {date_str}")
    for name, path in paths.items():
        print(f"  wrote {path} ({path.stat().st_size} bytes)")
    print(f"  trending scored: {len(inp.trending)}, "
          f"new pools scored: {len(inp.new_pools)}, "
          f"watchlist: {len(inp.watchlist)}, degraded={inp.degraded}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
