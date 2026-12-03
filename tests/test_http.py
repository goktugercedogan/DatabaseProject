import time

import pytest

from scraper.http import Fetcher, FetchError, HostPolicy


class FakeResponse:
    def __init__(self, status, content=b"ok"):
        self.status_code = status
        self.content = content


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs, time.monotonic()))
        return self.responses.pop(0)


def make(tmp_path, responses, delay=0.0, **kw):
    f = Fetcher(tmp_path, {"example.org": HostPolicy("test-agent", delay)}, **kw)
    f.session = FakeSession(responses)
    return f


def test_cache_hit_and_expiry(tmp_path):
    f = make(tmp_path, [FakeResponse(200, b"one"), FakeResponse(200, b"two")])
    url = "https://example.org/a"
    assert f.get(url, max_age=None) == b"one"
    assert f.get(url, max_age=None) == b"one"       # cached
    assert len(f.session.calls) == 1
    assert f.get(url, max_age=0) == b"two"          # max_age=0 forces a refetch
    assert f.stats == {"network": 2, "cache": 1}
    assert f.session.calls[0][2]["headers"]["User-Agent"] == "test-agent"


def test_offline_uses_cache_only(tmp_path):
    f = make(tmp_path, [FakeResponse(200, b"one")])
    f.get("https://example.org/a", max_age=None)
    off = make(tmp_path, [], offline=True)
    assert off.get("https://example.org/a", max_age=0) == b"one"
    with pytest.raises(FetchError):
        off.get("https://example.org/missing", max_age=None)


def test_delay_between_requests(tmp_path):
    f = make(tmp_path, [FakeResponse(200)] * 3, delay=0.2)
    for i in range(3):
        f.get(f"https://example.org/{i}", max_age=None)
    times = [c[3] for c in f.session.calls]
    assert all(b - a >= 0.19 for a, b in zip(times, times[1:]))


def test_retry_then_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    f = make(tmp_path, [FakeResponse(503), FakeResponse(200, b"ok")])
    assert f.get("https://example.org/x", max_age=None) == b"ok"
    g = make(tmp_path, [FakeResponse(404)])
    with pytest.raises(FetchError):
        g.get("https://example.org/y", max_age=None)


def test_unknown_host_refused(tmp_path):
    f = make(tmp_path, [])
    with pytest.raises(FetchError):
        f.get("https://other.org/", max_age=None)
