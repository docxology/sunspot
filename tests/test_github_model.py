import json
import sqlite3
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from sunspot.github import commits as gh
from sunspot.github.commits import (
    _commit_dt,
    _get,
    first_commit_date,
    iter_commits,
    list_public_repos,
)

FIX = Path(__file__).parent / "fixtures" / "github_commit.json"


def test_commit_time_from_api_sample() -> None:
    d = json.loads(FIX.read_text())
    t = _commit_dt(d)
    assert t is not None
    assert t.year == 2020
    assert t.month == 1
    assert t.day == 15


def _client_with(transport: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(base_url="https://api.github.com", transport=transport)


def test_first_commit_date_uses_disk_cache_skips_http(tmp_path, monkeypatch) -> None:
    from sunspot.github import commit_cache as cc

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    cc.save_first_commit_date("nohttp", date(2011, 6, 15))

    def boom(*_a, **_kw):
        raise RuntimeError("HTTP should not run when first_commit_date cache hits")

    monkeypatch.setattr("sunspot.github.commits.http_client", boom)
    assert first_commit_date("nohttp") == date(2011, 6, 15)


def test_first_commit_date_uses_search_api() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/search/commits"
        assert request.url.params["q"] == "author:alice"
        assert request.url.params["sort"] == "author-date"
        assert request.url.params["order"] == "asc"
        body = {
            "items": [
                {"commit": {"author": {"date": "2012-04-21T08:30:00Z"}}},
            ],
        }
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    client = _client_with(httpx.MockTransport(handler))
    try:
        assert first_commit_date("alice", client=client) == date(2012, 4, 21)
    finally:
        client.close()


def test_first_commit_date_falls_back_to_account_created_at() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/search/commits":
            return httpx.Response(
                200, json={"items": []},
                headers={"X-RateLimit-Remaining": "30"},
            )
        if request.url.path == "/users/bob":
            return httpx.Response(
                200, json={"created_at": "2010-09-01T00:00:00Z"},
                headers={"X-RateLimit-Remaining": "30"},
            )
        return httpx.Response(404)

    client = _client_with(httpx.MockTransport(handler))
    try:
        assert first_commit_date("bob", client=client) == date(2010, 9, 1)
    finally:
        client.close()


def test_first_commit_date_returns_none_when_both_fail(monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    client = _client_with(httpx.MockTransport(handler))
    try:
        assert first_commit_date("ghost", client=client) is None
    finally:
        client.close()
    assert gh.first_commit_date.__doc__ is not None


def test_iter_commits_scopes_api_to_author_and_window(tmp_path, monkeypatch) -> None:
    seen_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/repos/alice/project/commits"
        seen_params.update(dict(request.url.params))
        body = [
            {
                "sha": "abc123",
                "commit": {"author": {"date": "2024-01-15T12:30:00Z"}},
            }
        ]
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    client = _client_with(httpx.MockTransport(handler))
    try:
        rows = list(
            iter_commits(
                "alice",
                "alice/project",
                "main",
                since=date(2024, 1, 1),
                until=date(2024, 1, 31),
                client=client,
            )
        )
    finally:
        client.close()

    assert len(rows) == 1
    assert rows[0][0] == "abc123"
    assert seen_params["author"] == "alice"
    assert seen_params["sha"] == "main"
    assert seen_params["since"] == "2024-01-01T00:00:00Z"
    assert seen_params["until"] == "2024-01-31T23:59:59Z"


def test_iter_commits_empty_on_404(tmp_path, monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    client = _client_with(httpx.MockTransport(handler))
    try:
        rows = list(
            iter_commits(
                "alice",
                "alice/gone",
                "main",
                since=date(2024, 1, 1),
                until=date(2024, 1, 31),
                client=client,
            )
        )
    finally:
        client.close()
    assert rows == []


def test_get_retries_on_transient_request_error(monkeypatch) -> None:
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    req = httpx.Request("GET", "https://api.github.com/foo")
    ok = httpx.Response(200, json={}, request=httpx.Request("GET", "https://api.github.com/foo"))
    c = MagicMock()
    c.get = MagicMock(
        side_effect=[
            httpx.ConnectTimeout("timeout", request=req),
            httpx.ConnectTimeout("timeout", request=req),
            ok,
        ],
    )
    r = _get(c, "/foo", {})
    assert r.status_code == 200
    assert c.get.call_count == 3


def test_get_raises_after_bounded_rate_limit_retries(monkeypatch) -> None:
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(
            403,
            json={"message": "API rate limit exceeded"},
            headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000000"},
        )

    client = _client_with(httpx.MockTransport(handler))
    try:
        with pytest.raises(RuntimeError, match="rate limit persisted"):
            _get(client, "/repos/alice/project/commits", {})
    finally:
        client.close()
    assert calls["n"] == gh._MAX_RATE_LIMIT_RETRIES + 1


def test_get_recovers_after_rate_limit(monkeypatch) -> None:
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    limited = httpx.Response(
        403,
        json={"message": "API rate limit exceeded"},
        headers={"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1700000000"},
    )
    ok = httpx.Response(200, json={}, headers={"X-RateLimit-Remaining": "55"})
    c = MagicMock()
    c.get = MagicMock(side_effect=[limited, ok])
    r = _get(c, "/foo", {})
    assert r.status_code == 200
    assert c.get.call_count == 2


def test_iter_commits_records_commit_seen_audit_log(tmp_path, monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = [{"sha": "abc123", "commit": {"author": {"date": "2024-01-15T12:30:00Z"}}}]
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    client = _client_with(httpx.MockTransport(handler))
    try:
        rows = list(
            iter_commits(
                "alice",
                "alice/project",
                "main",
                since=date(2024, 1, 1),
                until=date(2024, 1, 31),
                client=client,
            )
        )
    finally:
        client.close()
    assert [sha for sha, _ in rows] == ["abc123"]
    with sqlite3.connect(tmp_path / "github_cache.sqlite3") as cx:
        recorded = cx.execute("SELECT user_login, repo, sha FROM commit_seen").fetchall()
    assert recorded == [("alice", "alice/project", "abc123")]


def test_public_commit_time_series_sums_shared_sha_across_repos(tmp_path, monkeypatch) -> None:
    """Documented aggregate: ``__all__`` is the plain per-repo sum."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = [{"sha": "shared", "commit": {"author": {"date": "2024-01-15T12:30:00Z"}}}]
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    client = _client_with(httpx.MockTransport(handler))
    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    monkeypatch.setattr(
        gh,
        "list_public_repos",
        lambda _user: [
            {"full_name": "alice/one", "default_branch": "main"},
            {"full_name": "alice/two", "default_branch": "main"},
        ],
    )
    monkeypatch.setattr(gh, "http_client", lambda: client)
    try:
        series = gh.public_commit_time_series(
            "alice",
            since=date(2024, 1, 1),
            until=date(2024, 1, 31),
            use_commit_cache=False,
        )
    finally:
        client.close()
    assert series["alice/one"].sum() == 1.0
    assert series["alice/two"].sum() == 1.0
    assert series["__all__"].sum() == 2.0


def test_list_public_repos_empty_on_404(tmp_path, monkeypatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "Not Found"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    client = _client_with(httpx.MockTransport(handler))
    try:
        assert list_public_repos("goneuser", client=client) == []
    finally:
        client.close()


def test_public_commit_time_series_skips_repo_http_error(tmp_path, monkeypatch) -> None:
    """A 500 for one repo is logged and skipped; the rest of the run completes."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/alice/bad/commits":
            return httpx.Response(500, json={"message": "boom"})
        body = [{"sha": "good", "commit": {"author": {"date": "2024-01-15T12:30:00Z"}}}]
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    monkeypatch.setattr(
        gh,
        "list_public_repos",
        lambda _user: [
            {"full_name": "alice/bad", "default_branch": "main"},
            {"full_name": "alice/good", "default_branch": "main"},
        ],
    )
    monkeypatch.setattr(
        gh, "http_client", lambda: _client_with(httpx.MockTransport(handler)),
    )
    series = gh.public_commit_time_series(
        "alice",
        since=date(2024, 1, 1),
        until=date(2024, 1, 31),
        use_commit_cache=False,
    )
    assert series["alice/bad"].sum() == 0.0
    assert series["alice/good"].sum() == 1.0
    assert series["__all__"].sum() == 1.0


def test_public_commit_time_series_reuses_cache_and_fetches_only_tail(
    tmp_path, monkeypatch,
) -> None:
    seen_since: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        since = request.url.params.get("since", "")
        seen_since.append(since)
        if since.startswith("2024-01-16"):
            body = [{"sha": "day2", "commit": {"author": {"date": "2024-01-16T12:00:00Z"}}}]
        else:
            body = [{"sha": "day1", "commit": {"author": {"date": "2024-01-15T12:00:00Z"}}}]
        return httpx.Response(200, json=body, headers={"X-RateLimit-Remaining": "30"})

    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path / "cache"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SUNSPOT_COMMIT_SERIES", str(tmp_path / "series"))
    monkeypatch.setattr("sunspot.github.commits.time.sleep", lambda _s: None)
    monkeypatch.setattr(
        gh,
        "list_public_repos",
        lambda _user: [{"full_name": "alice/demo", "default_branch": "main"}],
    )
    monkeypatch.setattr(
        gh, "http_client", lambda: _client_with(httpx.MockTransport(handler)),
    )
    day1 = gh.public_commit_time_series(
        "alice", since=date(2024, 1, 1), until=date(2024, 1, 15), use_commit_cache=True,
    )
    day2 = gh.public_commit_time_series(
        "alice", since=date(2024, 1, 1), until=date(2024, 1, 16), use_commit_cache=True,
    )
    assert day1["__all__"].sum() == 1.0
    assert day2["__all__"].sum() == 2.0
    assert len(seen_since) == 2
    assert seen_since[1] == "2024-01-16T00:00:00Z"
