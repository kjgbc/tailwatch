#!/usr/bin/env python3
"""TailWatch — M4 Solana Action / Blink for the on-demand token check.

A wallet pastes any Solana token mint address; the Action runs the same
M2 scorer on it and returns a due-diligence memo. Read-only: no funds
move, no signing of anything valuable. The POST response is a
spec-compliant Solana Action transaction — a 0-lamport Memo instruction
from the requester's own account (the memo carries the Tail Score), plus
the full memo text in the response ``message`` field, which the wallet
shows to the user. The transaction moves no SOL and touches no program
other than the Memo program.

Solana Actions spec (GET metadata / POST transaction) implemented with
the standard library only — no solana-py, no web framework:

  GET  /api/actions/check          -> Action metadata (title, label,
                                       links.actions with a {token}
                                       parameter)
  POST /api/actions/check?token=<mint>   body {"account": "<pubkey>"}
                                   -> {"transaction": "<base64 legacy tx>",
                                       "message": "<full memo text>"}

Token lookup on the free tier: the mint is matched against today's
trending + new Solana pools (``base_token_id == "solana_<mint>"``). A
mint with no pool in either list cannot be scored from free-tier data,
and the Action says so honestly instead of inventing a score. (Per-address
price/token-info endpoints are Analyst-gated; see ARCHITECTURE.md.)

Usage:
    python3 -m src.blink --serve [--port 8080]   # serve the Action
    python3 -m src.blink --check <MINT>          # print the memo (live fetch)
    python3 -m src.blink --check <MINT> --account <PUBKEY>
                        # also print the base64 POST-response transaction

Data by CoinGecko API.
"""

from __future__ import annotations

import argparse
import base64
import json
import sys
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.coingecko_client import make_client  # noqa: E402
from src.fetchers import (  # noqa: E402
    fetch_new_pools,
    fetch_token_price_by_address,
    fetch_trending_pools,
)
from src.scorer import ScoreResult, score_pool  # noqa: E402

ACTION_PATH = "/api/actions/check"
MEMO_PROGRAM_ID = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr"
SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"
# Icon served from the public repo once it exists (see docs/icon.png).
ICON_URL = "https://raw.githubusercontent.com/kjgbc/tailwatch/main/docs/icon.png"
# Memo bytes cap: a legacy transaction must stay under 1232 bytes.
MAX_MEMO_BYTES = 600

_B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
_B58_INDEX = {c: i for i, c in enumerate(_B58_ALPHABET)}


# -- base58 / shortvec (stdlib implementations) -----------------------------

def b58decode(text: str) -> bytes | None:
    """Decode a base58 string to bytes. Returns None on invalid input."""
    if not text or any(c not in _B58_INDEX for c in text):
        return None
    num = 0
    for c in text:
        num = num * 58 + _B58_INDEX[c]
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + raw


def is_valid_mint(address: str) -> bool:
    """A Solana mint address is base58 decoding to exactly 32 bytes."""
    decoded = b58decode(address or "")
    return decoded is not None and len(decoded) == 32


def _shortvec(value: int) -> bytes:
    """Compact-u16 (shortvec) length prefix used by Solana serialisation."""
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


# -- token check (pure over the fetchers; no HTTP here) ----------------------

@dataclass
class CheckResult:
    """Outcome of an on-demand token check."""

    mint: str
    ok: bool
    memo: str  # full memo text (goes in the Action POST "message" field)
    score: ScoreResult | None = None
    pool_name: str | None = None
    error: str | None = None


def _tx_memo_text(result: CheckResult) -> str:
    """Short memo for the on-chain Memo instruction (size-capped)."""
    if result.score is not None:
        text = (
            f"TailWatch: {result.pool_name} Tail Score "
            f"{result.score.score:.1f}/100 ({result.score.verdict}). "
            + (result.score.reasons[0] if result.score.reasons else "")
        )
    else:
        text = f"TailWatch: {result.memo}"
    encoded = text.encode("utf-8")
    if len(encoded) > MAX_MEMO_BYTES:
        encoded = encoded[:MAX_MEMO_BYTES].rsplit(b" ", 1)[0]
        text = encoded.decode("utf-8", errors="ignore")
    return text


def check_token(client, mint: str, now: datetime | None = None) -> CheckResult:
    """Score one mint address via the free-tier pool lists.

    Returns ok=False with an honest error when the mint is invalid, has
    no pool in today's trending/new lists, or no data at all — never a
    fabricated score.
    """
    if not is_valid_mint(mint):
        return CheckResult(
            mint=mint,
            ok=False,
            memo="Invalid Solana token address.",
            error="Invalid Solana token address: must be base58, 32 bytes.",
        )
    trending = fetch_trending_pools(client, limit=20)
    new = fetch_new_pools(client, limit=20)
    pools = []
    for res in (trending, new):
        if res.available and res.data:
            pools.extend(res.data)
    wanted = f"solana_{mint}"
    pool = next((p for p in pools if p.base_token_id == wanted), None)
    if pool is not None:
        scored = score_pool(pool, now=now)
        return CheckResult(
            mint=mint,
            ok=True,
            memo=scored.memo(),
            score=scored,
            pool_name=pool.name,
        )
    # No pool found: can we at least price it? (Analyst-gated; 401 on the
    # free tier — fetch_token_price_by_address degrades gracefully.)
    price = fetch_token_price_by_address(client, mint)
    if price.available and price.data:
        entry = price.data.get(mint) or {}
        usd = entry.get("usd")
        price_txt = f"${usd}" if usd is not None else "price unavailable"
        memo = (
            f"TailWatch memo — {mint}\n\n"
            f"Price: {price_txt} (CoinGecko onchain token price).\n"
            "No pool for this token in today's trending/new Solana pools, "
            "so no Tail Score can be computed from free-tier data — "
            "liquidity, pool age and buy/sell flow are pool data.\n\n"
            "Data by CoinGecko API."
        )
        return CheckResult(mint=mint, ok=True, memo=memo)
    return CheckResult(
        mint=mint,
        ok=False,
        memo=(
            "Token not found in today's trending/new Solana pools, and "
            "per-address lookup needs the Analyst key. No score — "
            "check back when the pool trends, or retry after the "
            "Analyst key is active."
        ),
        error=(
            "Token not found in today's trending/new Solana pools; "
            "per-address data unavailable without the Analyst key."
        ),
    )


# -- Solana Action transaction (legacy, memo-only) --------------------------

def build_memo_transaction(account_b58: str, blockhash_b58: str, memo: str) -> str:
    """Build an unsigned legacy transaction: fee payer signs a Memo
    instruction carrying ``memo``. No SOL moves; the only program
    invoked is the Memo program. Returns base64.

    Message layout: header [1 required sig, 0 readonly signed,
    1 readonly unsigned], account keys [payer, Memo program],
    recent blockhash, one instruction (program index 1, no accounts,
    memo bytes as data).
    """
    payer = b58decode(account_b58)
    blockhash = b58decode(blockhash_b58)
    memo_program = b58decode(MEMO_PROGRAM_ID)
    if payer is None or len(payer) != 32:
        raise ValueError("invalid account address")
    if blockhash is None or len(blockhash) != 32:
        raise ValueError("invalid blockhash")
    if memo_program is None or len(memo_program) != 32:
        raise ValueError("invalid memo program id")
    memo_bytes = memo.encode("utf-8")
    if len(memo_bytes) > MAX_MEMO_BYTES:
        # Never emit an oversize transaction: truncate on a space
        # boundary when there is one, else hard-cut at the cap.
        cut = memo_bytes[:MAX_MEMO_BYTES].rsplit(b" ", 1)
        memo_bytes = cut[0] if len(cut) > 1 else memo_bytes[:MAX_MEMO_BYTES]
    message = b"".join(
        [
            bytes([1, 0, 1]),  # header
            _shortvec(2),
            payer,
            memo_program,
            blockhash,
            _shortvec(1),  # one instruction
            bytes([1]),  # program id index (memo program)
            _shortvec(0),  # no accounts
            _shortvec(len(memo_bytes)),
            memo_bytes,
        ]
    )
    tx = _shortvec(1) + b"\x00" * 64 + message
    return base64.b64encode(tx).decode("ascii")


def fetch_blockhash(rpc_url: str = SOLANA_RPC_URL) -> str:
    """Latest blockhash from a public Solana RPC (no key, no account)."""
    payload = json.dumps(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "getLatestBlockhash",
            "params": [{"commitment": "finalized"}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        rpc_url, data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["result"]["value"]["blockhash"]


def build_post_response(account: str, result: CheckResult, blockhash: str) -> dict:
    """Solana Action POST response: base64 transaction + memo message."""
    return {
        "transaction": build_memo_transaction(
            account, blockhash, _tx_memo_text(result)
        ),
        "message": result.memo,
    }


# -- Action metadata (GET response) -----------------------------------------

def action_metadata(base_url: str) -> dict:
    """GET /api/actions/check response per the Solana Actions spec."""
    base = base_url.rstrip("/")
    return {
        "type": "action",
        "icon": ICON_URL,
        "title": "TailWatch — check a Solana token",
        "description": (
            "Paste a Solana token mint address and get a TailWatch "
            "due-diligence memo: Tail Score 0–100 from liquidity, pool "
            "age, holder concentration, security flags and sell "
            "pressure, with every figure from the CoinGecko API. "
            "Read-only — no SOL moves, no signing of anything valuable."
        ),
        "label": "Check token",
        "disabled": False,
        "links": {
            "actions": [
                {
                    "type": "action",
                    "href": f"{base}{ACTION_PATH}?token={{token}}",
                    "label": "Check token",
                    "parameters": [
                        {
                            "name": "token",
                            "label": "Solana token mint address",
                            "required": True,
                        }
                    ],
                }
            ]
        },
    }


# -- HTTP server --------------------------------------------------------------

class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep stdout clean
        pass

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        # Solana Actions CORS headers (wallets/dial.to fetch cross-origin).
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def _base_url(self) -> str:
        host = self.headers.get("Host", "localhost:8080")
        return f"http://{host}"

    def do_GET(self):  # noqa: N802
        from urllib.parse import urlparse

        if urlparse(self.path).path == ACTION_PATH:
            self._send_json(200, action_metadata(self._base_url()))
        else:
            self._send_json(404, {"error": "Not found."})

    def do_POST(self):  # noqa: N802
        from urllib.parse import parse_qs, urlparse

        parsed = urlparse(self.path)
        if parsed.path != ACTION_PATH:
            self._send_json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, OSError):
            self._send_json(400, {"error": "Invalid JSON body."})
            return
        account = body.get("account") or ""
        token = (
            parse_qs(parsed.query).get("token", [None])[0]
            or (body.get("data") or {}).get("token")
            or ""
        )
        if not is_valid_mint(account):
            self._send_json(
                400, {"error": "Invalid account: must be a Solana address."}
            )
            return
        if not token:
            self._send_json(
                400, {"error": "Missing token: pass ?token=<mint address>."}
            )
            return
        client = make_client()
        result = check_token(client, token)
        if not result.ok:
            self._send_json(400, {"error": result.error or result.memo})
            return
        try:
            blockhash = fetch_blockhash()
        except Exception as exc:  # noqa: BLE001 — RPC failure is an error, not a fake tx
            self._send_json(
                502, {"error": f"Could not fetch a recent blockhash: {exc}"}
            )
            return
        self._send_json(200, build_post_response(account, result, blockhash))

    def do_OPTIONS(self):  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Content-Length", "0")
        self.end_headers()


def serve(port: int = 8080) -> int:
    server = ThreadingHTTPServer(("0.0.0.0", port), _Handler)
    print(f"TailWatch Blink serving on http://0.0.0.0:{port}{ACTION_PATH}")
    print("GET  -> Action metadata; POST -> memo transaction + message.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


# -- CLI ----------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="TailWatch Solana Action / Blink (M4)"
    )
    parser.add_argument("--serve", action="store_true",
                        help="Serve the Action endpoint.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--check", metavar="MINT",
                        help="Print the memo for one mint address.")
    parser.add_argument("--account", metavar="PUBKEY",
                        help="With --check: also print the base64 POST-response transaction.")
    args = parser.parse_args(argv)
    if args.serve:
        return serve(args.port)
    if args.check:
        client = make_client()
        result = check_token(client, args.check)
        print(result.memo)
        print()
        if result.ok and args.account:
            if not is_valid_mint(args.account):
                print("ERROR: --account is not a valid Solana address.")
                return 2
            try:
                blockhash = fetch_blockhash()
            except Exception as exc:  # noqa: BLE001
                print(f"ERROR: could not fetch a recent blockhash: {exc}")
                return 1
            resp = build_post_response(args.account, result, blockhash)
            print("POST response transaction (base64):")
            print(resp["transaction"])
        if not result.ok:
            return 1
        return 0
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
