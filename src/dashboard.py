#!/usr/bin/env python3
"""TailWatch — M4 dashboard generator.

Polished static landing page for the project: what TailWatch is, the
latest daily brief at a glance (score bars, movers, watchlist, signals),
how the Blink on-demand check works (with a real sample memo), and the
methodology. Self-contained HTML (inline CSS, no external assets, no
JavaScript) so it renders anywhere, including from a plain file open.

The page is generated from a real brief input — by default the same
deterministic sample fixture M3 uses (``--sample``), so the numbers on
the page are real outputs of the scorer, labelled as sample data. Use
``--live`` to build it from a live fetch, or ``--brief-dir`` to render
an already-generated brief directory.

Usage:
    python3 -m src.dashboard [--sample | --live | --brief-dir DIR]
                             [--date YYYY-MM-DD] [--out FILE]

Data by CoinGecko API.
"""

from __future__ import annotations

import argparse
import html as html_lib
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.brief import (  # noqa: E402
    BriefInput,
    build_live_input,
    sample_brief_input,
    _fmt_pct,
    _fmt_price,
    _fmt_usd,
    _gecko_link,
    _signals,
    _top_movers,
)
from src.scorer import WEIGHTS  # noqa: E402

DASHBOARD_CSS = """
body { font-family: system-ui, -apple-system, sans-serif; max-width: 920px;
  margin: 0 auto; padding: 0 1rem 3rem; color: #1a1a1a; line-height: 1.5; }
header.hero { background: #0f172a; color: #fff; border-radius: 12px;
  padding: 1.5rem 1.75rem; margin-top: 1rem; }
header.hero h1 { margin: 0 0 .25rem; font-size: 1.9rem; }
header.hero p { margin: .35rem 0; color: #cbd5e1; }
header.hero .tag { display: inline-block; background: #14b8a6; color: #042f2e;
  font-weight: 700; font-size: .8rem; border-radius: 999px; padding: .15rem .6rem; }
h2 { border-bottom: 2px solid #e2e8f0; padding-bottom: .3rem; margin-top: 2rem; }
table { border-collapse: collapse; width: 100%; margin: .5rem 0 1rem; }
th, td { border: 1px solid #ddd; padding: .45rem .6rem; text-align: left; }
th { background: #f1f5f9; }
.bar { height: 10px; background: #e2e8f0; border-radius: 5px; overflow: hidden; min-width: 120px; }
.bar > span { display: block; height: 100%; background: #14b8a6; }
.bar.strong > span { background: #059669; }
.bar.watch > span { background: #d97706; }
.bar.risky > span { background: #dc2626; }
.verdict { font-weight: 700; }
.verdict.strong { color: #059669; } .verdict.watch { color: #b45309; }
.verdict.risky { color: #dc2626; } .verdict.avoid { color: #7f1d1d; }
.warn { background: #fff8e1; border: 1px solid #e6c200; padding: .7rem .9rem; border-radius: 8px; }
pre { background: #0f172a; color: #e2e8f0; padding: .9rem 1rem; border-radius: 8px;
  overflow-x: auto; font-size: .85rem; }
code { background: #f1f5f9; padding: .1rem .3rem; border-radius: 4px; }
pre code { background: none; padding: 0; }
footer { color: #666; font-size: .9rem; margin-top: 2rem; }
a { color: #0e7490; }
"""


def _verdict_class(verdict: str) -> str:
    return {"Strong": "strong", "Watch": "watch"}.get(verdict, "risky")


def _score_cell(score: float, verdict: str) -> str:
    cls = _verdict_class(verdict)
    return (
        f"<div class='bar {cls}'><span style='width:{score:.0f}%'></span></div>"
        f"<span class='verdict {cls}'>{score:.1f} — {html_lib.escape(verdict)}</span>"
    )


def render_dashboard(inp: BriefInput, now: datetime, brief_links: list[tuple[str, str]]) -> str:
    """Render the dashboard page. Pure function over a BriefInput."""
    esc = html_lib.escape
    gainers, losers = _top_movers(inp.trending)
    signals = _signals(inp, now)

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
    scored_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td><a href=\"{}\">pool</a></td></tr>".format(
            esc(sp.pool.name),
            _score_cell(sp.score.score, sp.score.verdict),
            _fmt_usd(sp.pool.liquidity_usd),
            esc(_gecko_link(sp.pool), quote=True),
        )
        for sp in inp.trending[:5]
    )
    mover_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            esc(sp.pool.name),
            _fmt_pct(sp.pool.price_change_h24),
            _fmt_usd(sp.pool.volume_usd_h24),
            _score_cell(sp.score.score, sp.score.verdict),
        )
        for sp in gainers + losers
    )
    new_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td><a href=\"{}\">pool</a></td></tr>".format(
            esc(sp.pool.name),
            _score_cell(sp.score.score, sp.score.verdict),
            _fmt_usd(sp.pool.liquidity_usd),
            esc(_gecko_link(sp.pool), quote=True),
        )
        for sp in inp.new_pools[:5]
    )
    brief_items = "".join(
        f"<li><a href=\"{esc(href, quote=True)}\">{esc(label)}</a></li>"
        for label, href in brief_links
    ) or "<li>No briefs generated yet — run <code>python3 -m src.brief</code>.</li>"

    sample_note = ""
    if inp.fetch_notes and "Sample data" in inp.fetch_notes[0]:
        sample_note = (
            "<p class='warn'>Sample data — deterministic fixture for the demo "
            "(no live fetch). Run <code>python3 -m src.brief</code> for a live brief.</p>"
        )
    degraded_note = (
        "<p class='warn'>Scores are provisional — holder-concentration and "
        "mint/freeze-authority data need the CoinGecko Analyst key "
        "(form by 12 Dec). Scores are renormalised over liquidity, age and "
        "sell pressure only.</p>" if inp.degraded else ""
    )
    weights = esc(", ".join(f"{k} {v}" for k, v in WEIGHTS.items()))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TailWatch — Solana Long-Tail Daily Scout</title>
<style>{DASHBOARD_CSS}</style>
</head>
<body>
<header class="hero">
<span class="tag">LONG TAIL HACKATHON &middot; AI AGENTS TRACK</span>
<h1>TailWatch</h1>
<p><strong>Solana long-tail daily scout.</strong> An autonomous agent that
screens new and trending Solana pools, scores each one 0&ndash;100 on
liquidity, pool age, holder concentration, security flags and sell
pressure, and publishes a grounded daily brief &mdash; every figure from
the CoinGecko API, nothing invented.</p>
<p>Latest brief: <strong>{esc(inp.date_str)}</strong> &middot; generated
{esc(inp.generated_at)} (UTC)</p>
</header>
{sample_note}
{degraded_note}

<h2>Top Tail Scores</h2>
<table><tr><th>Pool</th><th>Tail Score</th><th>Liquidity</th><th>Link</th></tr>
{scored_rows or "<tr><td colspan='4'>No trending pools scored.</td></tr>"}
</table>

<h2>Top movers (24h)</h2>
<table><tr><th>Pool</th><th>24h change</th><th>24h volume</th><th>Tail Score</th></tr>
{mover_rows or "<tr><td colspan='4'>No movers this run.</td></tr>"}
</table>

<h2>Market snapshot — watchlist</h2>
<table><tr><th>Token</th><th>Price</th><th>24h change</th><th>24h volume</th><th>Market cap</th></tr>
{watch_rows or "<tr><td colspan='5'>No watchlist prices fetched.</td></tr>"}
</table>

<h2>New pools to watch</h2>
<table><tr><th>Pool</th><th>Tail Score</th><th>Liquidity</th><th>Link</th></tr>
{new_rows or "<tr><td colspan='4'>No new pools scored.</td></tr>"}
</table>

<h2>Signals</h2>
<ul>
{''.join(f"<li>{esc(s)}</li>" for s in signals)}
</ul>

<h2>Check any token — Solana Action / Blink</h2>
<p>Paste a Solana token mint address into the Blink and get the same
due-diligence memo on demand. Read-only: the Action returns a Memo
transaction carrying the Tail Score — no SOL moves.</p>
<pre><code>GET  /api/actions/check
POST /api/actions/check?token=&lt;mint&gt;   {{"account": "&lt;your wallet&gt;"}}
# -&gt; {{"transaction": "&lt;base64 memo tx&gt;", "message": "&lt;full memo&gt;"}}</code></pre>
<p>Run it locally:</p>
<pre><code>python3 -m src.blink --serve --port 8080
python3 -m src.blink --check &lt;MINT&gt;</code></pre>

<h2>Daily briefs</h2>
<ul>
{brief_items}
</ul>

<h2>How it works</h2>
<p><strong>CoinGecko API:</strong> trending pools, new pools and watchlist
prices drive the score and the brief; token info, top holders and
per-address price (Analyst key) add the holder-concentration and
security components. <strong>Solana:</strong> onchain pool/token data for
network <code>solana</code> is the product's core input, plus the
Action/Blink above.</p>
<p>Tail Score v1 weights: {weights}. 24h volume is context only, not part
of the score. Hard caps: liquidity &lt; $1,000 caps the score at 25; pool
age &lt; 6h caps it at 50. Verdicts: &ge;75 Strong, 50&ndash;74 Watch,
25&ndash;49 Risky, &lt;25 Avoid.</p>

<footer>
<p>Not financial advice. Scores are a screening aid, not a recommendation
&mdash; always check the pool yourself before swapping.</p>
<p>Data by CoinGecko API. TailWatch — built 1&ndash;15 Dec 2026 for the
CoinGecko Long Tail hackathon (Superteam Earn).</p>
</footer>
</body>
</html>
"""


def _brief_links() -> list[tuple[str, str]]:
    """(label, relative href) for each generated brief directory."""
    out = []
    briefs_dir = ROOT / "briefs"
    if briefs_dir.is_dir():
        for d in sorted(briefs_dir.iterdir(), reverse=True):
            if (d / "index.html").exists():
                out.append((f"Daily brief — {d.name}", f"../briefs/{d.name}/index.html"))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TailWatch dashboard generator (M4)")
    parser.add_argument("--date", default=None,
                        help="Brief date YYYY-MM-DD (UTC). Default: today.")
    parser.add_argument("--out", default=None,
                        help="Output file. Default: dashboard/index.html")
    parser.add_argument("--sample", action="store_true",
                        help="Use the deterministic fixture (no network). Default.")
    parser.add_argument("--live", action="store_true",
                        help="Fetch live via the M1 fetchers.")
    parser.add_argument("--brief-dir", default=None,
                        help="Render from an existing briefs/<date>/ directory (not implemented: use --sample/--live).")
    args = parser.parse_args(argv)
    date_str = args.date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if args.live:
        built = build_live_input(date_str)
        if built is None:
            print("FAIL: no data fetched. Dashboard not written.")
            return 1
        inp, now = built
        mode = "live"
    else:
        inp, now = sample_brief_input(date_str)
        mode = "sample"
    out_path = Path(args.out) if args.out else ROOT / "dashboard" / "index.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render_dashboard(inp, now, _brief_links()), encoding="utf-8")
    print(f"TailWatch dashboard ({mode}) — {date_str}")
    print(f"  wrote {out_path} ({out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
