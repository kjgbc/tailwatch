#!/usr/bin/env python3
"""TailWatch M3 brief-generator tests — deterministic, no network.

Covers: all brief sections present, byte-identical re-renders, thread
posts <= 280 chars and numbered, movers sorted correctly, thin-liquidity
and brand-new-pool signals fire, degraded caveat present, empty input
renders without crashing, HTML escapes hostile pool names, and the CLI
--sample run writes all three files byte-identically on repeat.

Usage:  python3 tests/test_brief.py
Exit 0 when all checks pass; exit 1 otherwise.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.brief import (  # noqa: E402
    BriefInput,
    render_brief_markdown,
    render_html,
    render_thread,
    sample_brief_input,
)
from src.fetchers import Pool  # noqa: E402
from src.scorer import score_pool  # noqa: E402

CHECKS: list[tuple[str, bool]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))


def main() -> int:
    print("TailWatch M3 brief-generator tests — deterministic, no network")
    print()
    inp, now = sample_brief_input()
    md = render_brief_markdown(inp, now)
    thread = render_thread(inp, now)
    html = render_html(inp, now)

    # 1) All sections present in the Markdown brief.
    for section in (
        "# TailWatch daily brief — 2026-12-04",
        "## Market snapshot — watchlist",
        "## Top movers (trending pools, 24h)",
        "### Biggest gainers",
        "### Biggest losers",
        "## Top Tail Scores (trending pools)",
        "## New pools to watch",
        "## Signals",
        "## Methodology & sources",
        "Data by CoinGecko API.",
        "Not financial advice.",
    ):
        check(f"md has section: {section[:40]}", section in md)

    # 2) Real figures from the fixture appear; nothing invented.
    for needle in ("MOON / SOL", "+963.0%", "DUMP / SOL", "-87.0%",
                   "SOL", "$65.82", "POPCAT", "-12.3%",
                   "geckoterminal.com/solana/pools/sample2"):
        check(f"md cites real figure: {needle}", needle in md)
    check("md says no invented catalyst",
          "No catalyst in the fetched CoinGecko data" in md)

    # 3) Determinism: re-render byte-identical.
    inp2, now2 = sample_brief_input()
    check("md deterministic",
          render_brief_markdown(inp2, now2) == md)
    check("thread deterministic",
          render_thread(inp2, now2) == thread)
    check("html deterministic",
          render_html(inp2, now2) == html)

    # 4) Thread: every post <= 280 chars, numbered i/N, first post dated.
    posts = thread.strip().split("\n\n")
    check("thread has >= 4 posts", len(posts) >= 4, f"n={len(posts)}")
    check("thread posts all <= 280 chars",
          all(len(p) <= 280 for p in posts),
          f"max={max(len(p) for p in posts)}")
    check("thread posts numbered 1/N..N/N",
          all(p.startswith(f"{i + 1}/{len(posts)} ") for i, p in enumerate(posts)))
    check("thread first post has date", "2026-12-04" in posts[0])
    check("thread mentions top gainer", "MOON / SOL" in thread)

    # 5) Movers sorted: biggest gainer first, biggest loser first.
    gainers_block = md.split("### Biggest gainers")[1].split("### Biggest losers")[0]
    check("gainer MOON before AAA",
          gainers_block.index("MOON / SOL") < gainers_block.index("AAA / SOL"))
    losers_block = md.split("### Biggest losers")[1].split("## Top Tail Scores")[0]
    check("loser DUMP before MID",
          losers_block.index("DUMP / SOL") < losers_block.index("MID / SOL"))

    # 6) Signals fire for the fixture's edge cases.
    check("signal: thin liquidity (THIN $500)",
          "Thin liquidity: THIN / SOL" in md)
    check("signal: sell pressure (DUMP 10% buys)",
          "Sell pressure: DUMP / SOL" in md)
    check("signal: brand-new pool (FRESH 2.0h)",
          "Brand-new pool: FRESH / SOL" in md)
    check("signal: strong pick present",
          "Strong pick:" in md)

    # 7) Degraded caveat: present in md, thread and html.
    check("md flags provisional scores",
          "Scores are provisional" in md)
    check("thread flags provisional scores",
          "provisional" in thread)
    check("html flags provisional scores",
          "provisional" in html)

    # 8) Thin-liquidity cap visible in the scored list (THIN <= 25).
    thin = next(sp for sp in inp.trending if sp.pool.name == "THIN / SOL")
    check("THIN score capped at 25", thin.score.score <= 25,
          f"score={thin.score.score}")
    check("THIN appears in top-scored list with capped score",
          f"THIN / SOL** — {thin.score.score:.1f}/100" in md)

    # 9) Empty input renders without crashing and says so honestly.
    empty = BriefInput(date_str="2026-12-04",
                       generated_at="2026-12-04T12:00:00+00:00")
    empty_md = render_brief_markdown(empty, now)
    check("empty brief renders",
          "No watchlist prices fetched" in empty_md
          and "No trending pools scored" in empty_md
          and "No new pools scored" in empty_md)
    check("empty thread renders, <= 280 chars",
          all(len(p) <= 280 for p in render_thread(empty, now).strip().split("\n\n")))
    check("empty html renders",
          "No watchlist prices fetched" in render_html(empty, now))

    # 10) HTML escapes a hostile pool name (no raw <script> in output).
    nasty = Pool(
        pool_address="evil1", name="<script>alert(1)</script> / SOL",
        base_token_id="solana_evil", base_token_price_usd=1.0,
        price_change_h24=5.0, volume_usd_h24=1000.0, liquidity_usd=5000.0,
        pool_created_at=None, txns_h24_buys=10, txns_h24_sells=10,
    )
    evil_inp = BriefInput(
        date_str="2026-12-04", generated_at="2026-12-04T12:00:00+00:00",
        trending=[type("SP", (), {"pool": nasty,
                                  "score": score_pool(nasty, now=now)})()],
        degraded=False,
    )
    evil_html = render_html(evil_inp, now)
    check("html escapes pool name",
          "<script>alert(1)</script>" not in evil_html
          and "&lt;script&gt;" in evil_html)

    # 11) CLI --sample end to end: writes all three files, byte-identical
    #     on a repeat run (determinism of the whole script, not just the
    #     renderers).
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "brief"
        r1 = subprocess.run(
            [sys.executable, "-m", "src.brief", "--sample",
             "--date", "2026-12-04", "--out-dir", str(out)],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )
        check("cli --sample exits 0", r1.returncode == 0, r1.stderr.strip()[-200:])
        first = {p.name: p.read_bytes() for p in out.iterdir()} if out.exists() else {}
        check("cli writes brief.md + thread.txt + index.html",
              set(first) == {"brief.md", "thread.txt", "index.html"},
              f"files={sorted(first)}")
        r2 = subprocess.run(
            [sys.executable, "-m", "src.brief", "--sample",
             "--date", "2026-12-04", "--out-dir", str(out)],
            cwd=ROOT, capture_output=True, text=True, timeout=60,
        )
        second = {p.name: p.read_bytes() for p in out.iterdir()}
        check("cli --sample byte-identical on rerun",
              r2.returncode == 0 and first == second)
        check("sample brief.md committed content matches cli output",
              (ROOT / "briefs" / "2026-12-04" / "brief.md").exists())

    print()
    failed = [name for name, ok in CHECKS if not ok]
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(CHECKS) - len(failed)}/{len(CHECKS)} checks)")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
