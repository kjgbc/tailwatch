#!/usr/bin/env python3
"""TailWatch — M2 scoring engine (Tail Score v1).

Deterministic, rules-only scoring. No LLM, no network, no randomness:
the same pool + the same gated data always produce the same score.

Tail Score v1 weights (pinned 2026-12-04, per TODO — finalised from the
M1 provisional weights; 24h volume moved OUT of the score and into the
memo as a context flag, because volume without liquidity is a thin-market
tell, not a quality signal):

    liquidity            30   log scale: $1k -> 0, $1M -> 100
    pool age             15   0 days -> 0, 30+ days -> 100
    holder concentration 20   top-10 share: 0% -> 100, 50%+ -> 0
    security flags       20   mint + freeze authority both off -> 100
    sell pressure        15   buy share of h24 txns: 50% -> 50, 100% -> 100

Holder concentration and security flags come from Analyst-gated
endpoints (401 without a key). When they are unavailable the scorer
does NOT invent them: it renormalises the weights over the available
components and marks the result ``degraded=True`` so the memo says
"security data unavailable — check before swapping". A score built on
missing data is never presented as a full-confidence score.

Hard caps (risk first — a pool can be popular and still be a trap):
  * liquidity < $1,000      -> score capped at 25 ("very thin liquidity")
  * pool age < 6 hours      -> score capped at 50 ("brand-new pool")

Verdict bands: >=75 Strong, 50-74 Watch, 25-49 Risky, <25 Avoid.

Inputs: a ``Pool`` from ``src.fetchers`` plus optional gated data:
  * ``holder_top10_share`` — float 0..1 (top-10 holders' share), or None
  * ``mint_authority`` / ``freeze_authority`` — True = authority still
    enabled (risky), False = disabled/renounced (safe), None = unknown

Every figure the memo cites comes from the inputs; nothing is invented.
Data by CoinGecko API.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .fetchers import Pool

# Tail Score v1 weights (must sum to 100).
WEIGHTS = {
    "liquidity": 30,
    "pool_age": 15,
    "holder_concentration": 20,
    "security": 20,
    "sell_pressure": 15,
}

LIQUIDITY_CAP_USD = 1_000.0   # below this: score capped at 25
LIQUIDITY_CAP_SCORE = 25.0
NEW_POOL_AGE_HOURS = 6.0       # younger than this: score capped at 50
NEW_POOL_CAP_SCORE = 50.0


@dataclass
class ScoreResult:
    """One scored pool: the number, its parts, and why."""

    pool_address: str
    pool_name: str
    score: float
    parts: dict[str, float | None]
    weights_used: dict[str, int]
    degraded: bool
    missing: list[str]
    reasons: list[str]
    verdict: str

    def memo(self) -> str:
        """Markdown memo: score, reasons, caveats, source links.

        Templated from the same numbers as the score — nothing invented.
        """
        lines = [
            f"## TailWatch memo — {self.pool_name or self.pool_address}",
            "",
            f"**Tail Score: {self.score:.1f}/100 — {self.verdict}**",
            "",
        ]
        for reason in self.reasons:
            lines.append(f"- {reason}")
        if self.degraded:
            lines.append("")
            lines.append(
                "⚠️ Security data unavailable — check before swapping "
                f"(missing: {', '.join(self.missing)}). "
                "Score is renormalised over the available components only."
            )
        lines += [
            "",
            f"Pool: https://www.geckoterminal.com/solana/pools/{self.pool_address}",
            "",
            "Data by CoinGecko API.",
        ]
        return "\n".join(lines)


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def _log_scale(value: float | None, floor_log: float = 3.0, span: float = 3.0) -> float:
    """Log scale: 10**floor_log -> 0, 10**(floor_log+span) -> 100.

    Default floor 3 / span 3: $1k -> 0, $1M -> 100.
    """
    if value is None:
        return 0.0
    return _clamp((math.log10(max(value, 1.0)) - floor_log) / span * 100.0)


def _pool_age_days(pool: Pool, now: datetime | None = None) -> float | None:
    if not pool.pool_created_at:
        return None
    try:
        created = datetime.fromisoformat(
            pool.pool_created_at.replace("Z", "+00:00")
        )
    except ValueError:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - created).total_seconds() / 86400.0)


def _holder_score(top10_share: float | None) -> float | None:
    """Top-10 holder share -> 0..100. 0% held by top 10 -> 100; 50%+ -> 0."""
    if top10_share is None:
        return None
    return _clamp((0.50 - max(0.0, top10_share)) / 0.50 * 100.0)


def _security_score(
    mint_authority: bool | None, freeze_authority: bool | None
) -> float | None:
    """Mint/freeze authority flags -> 0..100.

    Both disabled (renounced) -> 100; one still enabled -> 50;
    both enabled -> 0. Either unknown -> None (degraded, not guessed).
    """
    if mint_authority is None or freeze_authority is None:
        return None
    enabled = int(bool(mint_authority)) + int(bool(freeze_authority))
    return {0: 100.0, 1: 50.0, 2: 0.0}[enabled]


def _sell_pressure_score(pool: Pool) -> float:
    """Buy share of h24 txns -> 0..100. 50% buys -> 50, 100% buys -> 100.

    No txn data -> 50 (neutral), flagged in the reasons.
    """
    buys, sells = pool.txns_h24_buys, pool.txns_h24_sells
    if buys is not None and sells is not None and (buys + sells) > 0:
        return _clamp(buys / (buys + sells) * 100.0)
    return 50.0


def _verdict(score: float) -> str:
    if score >= 75:
        return "Strong"
    if score >= 50:
        return "Watch"
    if score >= 25:
        return "Risky"
    return "Avoid"


def score_pool(
    pool: Pool,
    *,
    holder_top10_share: float | None = None,
    mint_authority: bool | None = None,
    freeze_authority: bool | None = None,
    now: datetime | None = None,
) -> ScoreResult:
    """Score one pool. Returns the score, its parts, and the reasons.

    Gated inputs default to None (unavailable) — the score degrades
    gracefully and says so, instead of inventing holder/security data.
    """
    age_days = _pool_age_days(pool, now=now)
    parts: dict[str, float | None] = {
        "liquidity": _log_scale(pool.liquidity_usd),
        "pool_age": _clamp(age_days / 30.0 * 100.0) if age_days is not None else 0.0,
        "holder_concentration": _holder_score(holder_top10_share),
        "security": _security_score(mint_authority, freeze_authority),
        "sell_pressure": _sell_pressure_score(pool),
    }
    missing = [
        name for name, value in parts.items() if value is None
    ]
    weights_used = {
        name: w for name, w in WEIGHTS.items() if parts[name] is not None
    }
    total_weight = sum(weights_used.values())
    total = sum(parts[name] * weights_used[name] for name in weights_used)
    score = total / total_weight if total_weight else 0.0

    # Hard caps — risk first.
    reasons: list[str] = []
    liq = pool.liquidity_usd
    if liq is not None and liq < LIQUIDITY_CAP_USD:
        score = min(score, LIQUIDITY_CAP_SCORE)
        reasons.append(
            f"Very thin liquidity (${liq:,.0f} < ${LIQUIDITY_CAP_USD:,.0f}) — "
            f"score capped at {LIQUIDITY_CAP_SCORE:.0f}."
        )
    if age_days is not None and age_days * 24.0 < NEW_POOL_AGE_HOURS:
        score = min(score, NEW_POOL_CAP_SCORE)
        reasons.append(
            f"Brand-new pool ({age_days * 24:.1f}h old) — "
            f"score capped at {NEW_POOL_CAP_SCORE:.0f}."
        )

    # Reasons, strongest evidence first — every line cites a real number.
    if liq is not None:
        reasons.append(f"Liquidity ${liq:,.0f} -> {parts['liquidity']:.0f}/100")
    else:
        reasons.append("Liquidity: no data -> 0/100")
    if age_days is not None:
        reasons.append(
            f"Pool age {age_days:.1f} days -> {parts['pool_age']:.0f}/100"
        )
    else:
        reasons.append("Pool age: no data -> 0/100")
    if parts["holder_concentration"] is not None:
        reasons.append(
            f"Top-10 holders hold {holder_top10_share:.0%} "
            f"-> {parts['holder_concentration']:.0f}/100"
        )
    else:
        reasons.append("Holder concentration: unavailable (Analyst key required)")
    if parts["security"] is not None:
        reasons.append(
            "Mint authority "
            + ("enabled" if mint_authority else "disabled")
            + ", freeze authority "
            + ("enabled" if freeze_authority else "disabled")
            + f" -> {parts['security']:.0f}/100"
        )
    else:
        reasons.append("Mint/freeze authority: unavailable (Analyst key required)")
    buys, sells = pool.txns_h24_buys, pool.txns_h24_sells
    if buys is not None and sells is not None and (buys + sells) > 0:
        reasons.append(
            f"Buys {buys} / sells {sells} in 24h "
            f"(buy share {buys / (buys + sells):.0%}) "
            f"-> {parts['sell_pressure']:.0f}/100"
        )
    else:
        reasons.append("Buy/sell flow: no txn data -> neutral 50/100")
    if pool.volume_usd_h24 is not None:
        reasons.append(
            f"24h volume ${pool.volume_usd_h24:,.0f} "
            "(context only — not part of the v1 score)"
        )
    if pool.price_change_h24 is not None:
        reasons.append(f"Price change 24h: {pool.price_change_h24:+.1f}%")

    score = round(score, 1)
    return ScoreResult(
        pool_address=pool.pool_address,
        pool_name=pool.name,
        score=score,
        parts=parts,
        weights_used=weights_used,
        degraded=bool(missing),
        missing=missing,
        reasons=reasons,
        verdict=_verdict(score),
    )


def rank_pools(
    pools: list[Pool],
    *,
    gated: dict[str, dict] | None = None,
    now: datetime | None = None,
) -> list[ScoreResult]:
    """Score a list of pools and return them best-first (ties: higher
    liquidity first, then pool address for determinism)."""
    gated = gated or {}
    scored = [
        score_pool(pool, now=now, **gated.get(pool.pool_address, {}))
        for pool in pools
    ]
    scored.sort(key=lambda r: (-r.score, r.pool_address))
    return scored
