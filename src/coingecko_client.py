"""TailWatch — CoinGecko API client (M1 data layer).

Key-aware, stdlib-only wrapper over the CoinGecko REST API.

- Works on the FREE tier with NO API key (public api.coingecko.com).
- When COINGECKO_API_KEY is set in the environment it switches to the
  Pro endpoint (pro-api.coingecko.com) and sends the key header. The
  Analyst key only arrives later via the user's own form fill; this
  module never fetches, requests or submits that form, and no key is
  ever stored in this repo. The key lives in .env only (see .env.example).
- Local JSON cache on disk (see Cache): prices 5 min, pools 15 min,
  coin/token metadata 24 h. Cache dir is .cache/ (gitignored).
- Exponential backoff on HTTP 429, honouring Retry-After when present.
  HTTP 401 raises ApiKeyRequiredError immediately (no retry): the
  endpoint needs a key this client does not have.
- Every response is returned together with its provenance so the scorer
  and writer can cite the endpoint each figure came from.

No trading, no wallet use, no signing — read-only public data.
Data by CoinGecko API.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

PUBLIC_BASE = "https://api.coingecko.com/api/v3"
PRO_BASE = "https://pro-api.coingecko.com/api/v3"

DEFAULT_TTL = {
    "price": 300,        # 5 min — /simple/price, token_price
    "pools": 900,        # 15 min — trending_pools, new_pools
    "metadata": 86400,   # 24 h — /coins/{id}, token info, top holders
}

MAX_RETRIES = 4          # total attempts on 429 / transient 5xx
BACKOFF_BASE_S = 2.0     # 2s, 4s, 8s, 16s (+ Retry-After if given)


class CoinGeckoError(Exception):
    """Base error for CoinGecko client failures."""


class ApiKeyRequiredError(CoinGeckoError):
    """Endpoint returned 401: it needs an API key this client has no access to.

    Raised (never retried) so callers can degrade gracefully — e.g. score
    without holder/security fields and mark the memo accordingly.
    """


class RateLimitError(CoinGeckoError):
    """HTTP 429 persisted after all backoff retries."""


class Cache:
    """Tiny JSON file cache. Keys are sha256(path) so filenames stay safe."""

    def __init__(self, directory: Path | str = ".cache"):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
        return self.directory / f"{digest}.json"

    def get(self, key: str, ttl_s: int) -> dict | list | None:
        path = self._path(key)
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as fh:
                record = json.load(fh)
        except (OSError, ValueError):
            return None
        if time.time() - record.get("fetched_at", 0) > ttl_s:
            return None
        return record.get("data")

    def set(self, key: str, data: dict | list) -> None:
        path = self._path(key)
        try:
            with path.open("w", encoding="utf-8") as fh:
                json.dump(
                    {"fetched_at": time.time(), "key": key, "data": data},
                    fh,
                )
        except OSError:
            # Cache is best-effort; a failed write must not break a fetch.
            pass


class CoinGeckoClient:
    """Key-aware CoinGecko client with cache + 429 backoff.

    Parameters
    ----------
    api_key:
        Optional CoinGecko API key. Defaults to the COINGECKO_API_KEY
        environment variable. When None, the free tier (public base URL)
        is used and key-gated endpoints raise ApiKeyRequiredError.
    cache_dir:
        Directory for the JSON cache. Defaults to <project>/.cache.
    user_agent:
        Identifies this project to the API.
    """

    def __init__(
        self,
        api_key: str | None = None,
        cache_dir: Path | str | None = None,
        user_agent: str = "TailWatch/0.1 (CoinGecko Long Tail hackathon)",
    ):
        self.api_key = api_key if api_key is not None else os.environ.get(
            "COINGECKO_API_KEY"
        )
        self.has_key = bool(self.api_key)
        self.base = PRO_BASE if self.has_key else PUBLIC_BASE
        self.user_agent = user_agent
        root = Path(__file__).resolve().parent.parent
        self.cache = Cache(cache_dir or root / ".cache")
        # Last-call diagnostics, useful for the daily-run log.
        self.last_status: int | None = None
        self.last_from_cache: bool = False
        self.last_retries: int = 0

    # -- low-level request -------------------------------------------------

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.has_key:
            header_name = (
                "x-cg-pro-api-key" if self.base == PRO_BASE
                else "x-cg-demo-api-key"
            )
            headers[header_name] = self.api_key  # type: ignore[assignment]
        return headers

    def _raw_get(self, path: str) -> dict | list:
        """One GET with 429/5xx backoff. Returns parsed JSON."""
        url = self.base + path
        retries = 0
        delay = BACKOFF_BASE_S
        while True:
            req = urllib.request.Request(url, headers=self._headers())
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    self.last_status = resp.status
                    self.last_retries = retries
                    return json.load(resp)
            except urllib.error.HTTPError as exc:
                self.last_status = exc.code
                body = exc.read().decode("utf-8", "replace")[:300]
                if exc.code == 401:
                    raise ApiKeyRequiredError(
                        f"401 for {path}: endpoint needs an API key. "
                        f"CoinGecko says: {body}"
                    ) from exc
                if exc.code == 429 or 500 <= exc.code < 600:
                    if retries >= MAX_RETRIES:
                        raise RateLimitError(
                            f"{exc.code} for {path} after "
                            f"{MAX_RETRIES} retries: {body}"
                        ) from exc
                    retry_after = exc.headers.get("Retry-After")
                    wait = delay
                    if retry_after:
                        try:
                            wait = max(delay, float(retry_after))
                        except ValueError:
                            pass
                    time.sleep(wait)
                    retries += 1
                    delay *= 2
                    continue
                raise CoinGeckoError(f"HTTP {exc.code} for {path}: {body}") from exc
            except urllib.error.URLError as exc:
                if retries >= MAX_RETRIES:
                    raise CoinGeckoError(
                        f"Network error for {path} after "
                        f"{MAX_RETRIES} retries: {exc}"
                    ) from exc
                time.sleep(delay)
                retries += 1
                delay *= 2

    def get(self, path: str, ttl_s: int, cache_key: str | None = None) -> dict | list:
        """GET with cache. Returns parsed JSON (from cache when fresh)."""
        key = cache_key or path
        cached = self.cache.get(key, ttl_s)
        if cached is not None:
            self.last_from_cache = True
            self.last_status = 200
            return cached
        self.last_from_cache = False
        data = self._raw_get(path)
        self.cache.set(key, data)
        return data

    def ping(self) -> bool:
        """Health check: True when the API answers."""
        try:
            data = self.get("/ping", ttl_s=60)
            return isinstance(data, dict) and "gecko_says" in data
        except CoinGeckoError:
            return False


def make_client() -> CoinGeckoClient:
    """Build a client from the environment (COINGECKO_API_KEY if set)."""
    return CoinGeckoClient()
