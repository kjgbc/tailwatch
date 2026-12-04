#!/usr/bin/env python3
"""TailWatch M4 Blink tests — no network.

Covers: Action metadata shape (spec fields, {token} parameter),
mint validation (valid / bad base58 / wrong length), token check via a
fake client (found in trending pools -> scored memo; unknown mint ->
honest error, never a fabricated score; invalid mint -> error),
memo-transaction serialisation (decode the base64 back and verify
header, account keys, memo program, memo bytes and the 64 zero
signature bytes), and the POST response shape.

Usage:  python3 tests/test_blink.py
Exit 0 when all checks pass; exit 1 otherwise.
"""

from __future__ import annotations

import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.blink import (  # noqa: E402
    ACTION_PATH,
    MEMO_PROGRAM_ID,
    action_metadata,
    b58decode,
    build_memo_transaction,
    build_post_response,
    check_token,
    is_valid_mint,
)

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)
CHECKS: list[tuple[str, bool, str]] = []

# A real mainnet mint (BONK) and a real mainnet wallet-shaped address.
BONK_MINT = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"  # verified via /coins/bonk platforms.solana
ACCOUNT = "FRiTSkCfKNkw7e68dbfbetDcdFbqtg33PgMAehFh96kB"
# A valid-looking 32-byte blockhash (base58 of 32 zero bytes is 32 '1's).
BLOCKHASH = "1" * 32


def check(name: str, ok: bool, detail: str = "") -> None:
    CHECKS.append((name, bool(ok), detail))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail and not ok else ""))


class FakeClient:
    """Stands in for CoinGeckoClient: canned pool lists, gated price 401."""

    last_from_cache = True

    def get(self, path, ttl_s=None):
        if "trending_pools" in path:
            return {
                "data": [
                    {
                        "attributes": {
                            "address": "poolbonk",
                            "name": "BONK / SOL",
                            "base_token_price_usd": "0.00001234",
                            "price_change_percentage": {"h24": 6.5},
                            "volume_usd": {"h24": "120000000"},
                            "reserve_in_usd": "950000",
                            "pool_created_at": "2024-01-15T00:00:00Z",
                            "transactions": {"h24": {"buys": 9000, "sells": 1000}},
                            "fdv_usd": "950000000",
                            "market_cap_usd": "950000000",
                        },
                        "relationships": {
                            "base_token": {"data": {"id": f"solana_{BONK_MINT}"}}
                        },
                    }
                ]
            }
        if "new_pools" in path:
            return {"data": []}
        # token_price by address: gated -> raise like the real client.
        from src.coingecko_client import ApiKeyRequiredError

        raise ApiKeyRequiredError("401 Unauthorized")


def _read_shortvec(msg: bytes, pos: int) -> tuple[int, int]:
    """Decode a compact-u16 length prefix; returns (value, new_pos)."""
    value, shift = 0, 0
    while True:
        byte = msg[pos]
        pos += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return value, pos
        shift += 7


def _parse_tx(b64: str) -> dict:
    """Decode a base64 legacy transaction into its message parts."""
    raw = base64.b64decode(b64)
    assert raw[0] == 1, "one signature"
    assert raw[1:65] == b"\x00" * 64, "unsigned (zero signature)"
    msg = raw[65:]
    header = msg[0:3]
    assert header == bytes([1, 0, 1]), f"header {list(header)}"
    pos = 3
    n_keys, pos = _read_shortvec(msg, pos)
    assert n_keys == 2, "two account keys"
    payer = msg[pos:pos + 32]
    pos += 32
    memo_prog = msg[pos:pos + 32]
    pos += 32
    blockhash = msg[pos:pos + 32]
    pos += 32
    n_ix, pos = _read_shortvec(msg, pos)
    assert n_ix == 1, "one instruction"
    assert msg[pos] == 1, "program index 1 (memo program)"
    pos += 1
    n_acct, pos = _read_shortvec(msg, pos)
    assert n_acct == 0, "no instruction accounts"
    n, pos = _read_shortvec(msg, pos)
    memo = msg[pos:pos + n]
    pos += n
    assert pos == len(msg), "no trailing bytes"
    return {"payer": payer, "memo_prog": memo_prog, "blockhash": blockhash, "memo": memo}


def main() -> int:
    print("TailWatch M4 Blink tests (no network)")

    # 1) Action metadata shape.
    meta = action_metadata("https://example.com")
    check("metadata type is action", meta.get("type") == "action")
    check("metadata has title/description/label",
          all(meta.get(k) for k in ("title", "description", "label")))
    check("metadata has icon url", meta.get("icon", "").startswith("https://"))
    actions = meta.get("links", {}).get("actions", [])
    check("metadata has one linked action", len(actions) == 1)
    href = actions[0].get("href", "") if actions else ""
    check("href points at the action path and has {token} param",
          href == f"https://example.com{ACTION_PATH}?token={{token}}", href)
    params = actions[0].get("parameters", []) if actions else []
    check("token parameter required",
          len(params) == 1 and params[0].get("name") == "token"
          and params[0].get("required") is True)

    # 2) Mint validation.
    check("valid mint accepted", is_valid_mint(BONK_MINT))
    check("valid account accepted", is_valid_mint(ACCOUNT))
    check("garbage rejected", not is_valid_mint("not a mint!!"))
    check("short string rejected", not is_valid_mint("abc"))
    check("empty rejected", not is_valid_mint(""))
    check("32 zero bytes ('1'*32) accepted as an address",
          is_valid_mint("1" * 32))
    check("b58decode round-trips a mint",
          b58decode(BONK_MINT) is not None
          and len(b58decode(BONK_MINT)) == 32)
    check("b58decode rejects bad chars", b58decode("0OIl") is None)

    # 3) Token check via the fake client.
    client = FakeClient()
    found = check_token(client, BONK_MINT, now=NOW)
    check("known mint scores ok", found.ok, found.error or "")
    check("known mint memo has Tail Score", "Tail Score:" in found.memo)
    check("known mint memo cites CoinGecko", "Data by CoinGecko API." in found.memo)
    check("known mint memo cites pool link",
          "geckoterminal.com/solana/pools/poolbonk" in found.memo)
    check("known mint score is in range",
          found.score is not None and 0 <= found.score.score <= 100)
    check("known mint is degraded without the key",
          found.score is not None and found.score.degraded)

    unknown_mint = "So11111111111111111111111111111111111111112"  # wrapped SOL
    unknown = check_token(client, unknown_mint, now=NOW)
    check("unknown mint is not scored", not unknown.ok)
    check("unknown mint error is honest (no fake score)",
          "not found" in (unknown.error or "").lower()
          or "unavailable" in (unknown.error or "").lower(),
          unknown.error or "")
    check("unknown mint memo never claims a score",
          "Tail Score:" not in unknown.memo)

    bad = check_token(client, "xyz", now=NOW)
    check("invalid mint errors", not bad.ok and "Invalid" in (bad.error or ""))

    # 4) Memo transaction serialisation round-trip.
    tx_b64 = build_memo_transaction(ACCOUNT, BLOCKHASH, "TailWatch test memo")
    check("tx is base64 text", isinstance(tx_b64, str) and len(tx_b64) > 0)
    parsed = _parse_tx(tx_b64)
    check("tx payer is the account",
          parsed["payer"] == b58decode(ACCOUNT))
    check("tx memo program is the Memo program",
          parsed["memo_prog"] == b58decode(MEMO_PROGRAM_ID))
    check("tx blockhash round-trips",
          parsed["blockhash"] == b58decode(BLOCKHASH))
    check("tx memo round-trips",
          parsed["memo"] == b"TailWatch test memo")
    check("tx is under the 1232-byte limit",
          len(base64.b64decode(tx_b64)) < 1232,
          f"{len(base64.b64decode(tx_b64))} bytes")

    # Long memo is capped, never blows the size limit.
    long_memo = "x" * 5000
    tx_long = build_memo_transaction(ACCOUNT, BLOCKHASH, long_memo)
    parsed_long = _parse_tx(tx_long)
    check("long memo is truncated to the cap",
          len(parsed_long["memo"]) <= 600, f"{len(parsed_long['memo'])} bytes")
    check("long tx still under the limit",
          len(base64.b64decode(tx_long)) < 1232)

    # Invalid inputs raise instead of producing a bad transaction.
    try:
        build_memo_transaction("nope", BLOCKHASH, "m")
        check("bad account raises", False)
    except ValueError:
        check("bad account raises", True)
    try:
        build_memo_transaction(ACCOUNT, "nope", "m")
        check("bad blockhash raises", False)
    except ValueError:
        check("bad blockhash raises", True)

    # 5) POST response shape.
    resp = build_post_response(ACCOUNT, found, BLOCKHASH)
    check("POST response has transaction + message",
          set(resp.keys()) == {"transaction", "message"})
    check("POST response message is the full memo",
          resp["message"] == found.memo)
    check("POST response transaction decodes",
          _parse_tx(resp["transaction"])["memo"].startswith(b"TailWatch:"))
    check("POST response memo mentions the score",
          b"Tail Score" in _parse_tx(resp["transaction"])["memo"])

    print()
    failed = [name for name, ok, _ in CHECKS if not ok]
    print(f"RESULT: {'PASS' if not failed else 'FAIL'} "
          f"({len(CHECKS) - len(failed)}/{len(CHECKS)} checks)")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
