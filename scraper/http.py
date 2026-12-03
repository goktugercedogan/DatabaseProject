"""Polite HTTP client: one request at a time per host, retries, disk cache."""
from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)


class FetchError(RuntimeError):
    pass


@dataclass
class HostPolicy:
    user_agent: str
    delay_seconds: float


class Fetcher:
    """GET/POST with a minimum delay between requests to the same host.

    Responses are stored as raw bytes under ``cache_dir`` and reused while
    younger than ``max_age`` seconds (``None`` = forever, ``0`` = always refetch).
    """

    def __init__(
        self,
        cache_dir: Path,
        policies: Mapping[str, HostPolicy],
        *,
        timeout: float = 30,
        retries: int = 3,
        offline: bool = False,
        force_refresh: bool = False,
    ):
        self.cache_dir = Path(cache_dir)
        self.policies = dict(policies)
        self.timeout = timeout
        self.retries = retries
        self.offline = offline
        self.force_refresh = force_refresh
        self.session = requests.Session()
        self._last_request: dict[str, float] = {}
        self.stats = {"network": 0, "cache": 0}

    # -- cache -----------------------------------------------------------------
    def _cache_path(self, key: str) -> Path:
        digest = hashlib.sha1(key.encode("utf-8")).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.bin"

    def _read_cache(self, key: str, max_age: float | None) -> bytes | None:
        path = self._cache_path(key)
        if not path.exists():
            return None
        if self.offline:
            return path.read_bytes()
        if self.force_refresh or max_age == 0:
            return None
        if max_age is not None and time.time() - path.stat().st_mtime > max_age:
            return None
        return path.read_bytes()

    def _write_cache(self, key: str, body: bytes, url: str) -> None:
        path = self._cache_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        path.with_suffix(".json").write_text(
            json.dumps({"key": key, "url": url, "fetched_at": time.time()}),
            encoding="utf-8",
        )

    def cached_age(self, key: str) -> float | None:
        path = self._cache_path(key)
        return time.time() - path.stat().st_mtime if path.exists() else None

    # -- network ---------------------------------------------------------------
    def _policy(self, url: str) -> tuple[str, HostPolicy]:
        host = urlparse(url).netloc.lower()
        policy = self.policies.get(host)
        if policy is None:
            raise FetchError(f"No policy configured for host {host!r}")
        return host, policy

    def _wait_turn(self, host: str, delay: float) -> None:
        last = self._last_request.get(host)
        if last is not None:
            remaining = delay - (time.monotonic() - last)
            if remaining > 0:
                time.sleep(remaining)
        self._last_request[host] = time.monotonic()

    def _request(self, method: str, url: str, **kwargs) -> bytes:
        if self.offline:
            raise FetchError(f"Offline mode and not cached: {method} {url}")
        host, policy = self._policy(url)
        headers = {"User-Agent": policy.user_agent, **kwargs.pop("headers", {})}
        last_error: Exception | None = None
        for attempt in range(1, self.retries + 1):
            self._wait_turn(host, policy.delay_seconds)
            try:
                resp = self.session.request(
                    method, url, headers=headers, timeout=self.timeout, **kwargs
                )
            except requests.RequestException as exc:
                last_error = exc
            else:
                self.stats["network"] += 1
                if resp.status_code == 200:
                    return resp.content
                if resp.status_code in (429, 500, 502, 503, 504):
                    last_error = FetchError(f"HTTP {resp.status_code} for {url}")
                else:
                    raise FetchError(f"HTTP {resp.status_code} for {method} {url}")
            backoff = policy.delay_seconds * (2 ** attempt)
            log.warning("Attempt %d failed for %s (%s); retrying in %.0fs",
                        attempt, url, last_error, backoff)
            time.sleep(backoff)
        raise FetchError(f"Giving up on {method} {url}: {last_error}")

    def get(self, url: str, *, max_age: float | None, cache_key: str | None = None) -> bytes:
        key = cache_key or f"GET {url}"
        cached = self._read_cache(key, max_age)
        if cached is not None:
            self.stats["cache"] += 1
            return cached
        log.debug("GET %s", url)
        body = self._request("GET", url)
        self._write_cache(key, body, url)
        return body

    def post(self, url: str, data: Mapping[str, str], *, max_age: float | None,
             cache_key: str) -> bytes:
        cached = self._read_cache(cache_key, max_age)
        if cached is not None:
            self.stats["cache"] += 1
            return cached
        log.debug("POST %s", url)
        body = self._request("POST", url, data=dict(data),
                             headers={"Referer": url})
        self._write_cache(cache_key, body, url)
        return body

    def is_cached(self, key: str, max_age: float | None) -> bool:
        return self._read_cache(key, max_age) is not None
