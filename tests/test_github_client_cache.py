"""Tests for :mod:`sunspot.github.client` header / token handling and
:mod:`sunspot.github.commit_cache` round-trip behaviour. Both modules ship
without direct coverage otherwise."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import httpx
import pandas as pd
import pytest

from sunspot.github import client as gc
from sunspot.github import commit_cache as cc
from sunspot.github import commits as gh


def test_github_token_prefers_github_token_env(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "  abc123  ")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert gc.github_token() == "abc123"
    assert gc.has_github_token() is True


def test_github_token_falls_back_to_gh_token(monkeypatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GH_TOKEN", "xyz789")
    assert gc.github_token() == "xyz789"


def test_github_token_empty_treated_as_missing(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "   ")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    assert gc.github_token() is None
    assert gc.has_github_token() is False


def test_github_headers_injects_authorization_when_token_present(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "tok")
    monkeypatch.delenv("GH_TOKEN", raising=False)
    h = gc.github_headers()
    assert h["Accept"] == "application/vnd.github+json"
    assert h["User-Agent"].startswith("sunspot")
    assert h["Authorization"] == "Bearer tok"


def test_github_headers_omits_authorization_without_token(monkeypatch) -> None:
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    h = gc.github_headers()
    assert "Authorization" not in h


def test_default_sqlite_path_respects_sunspot_cache_env(
    monkeypatch, tmp_path: Path,
) -> None:
    base = tmp_path / "custom_cache"
    monkeypatch.setenv("SUNSPOT_CACHE", str(base))
    p = gc.default_sqlite_path()
    assert p.parent.exists()
    assert p.name == "github_cache.sqlite3"
    assert str(p).startswith(str(base.resolve()))


def test_commit_series_dir_respects_env(monkeypatch, tmp_path: Path) -> None:
    root = tmp_path / "series_root"
    monkeypatch.setenv("SUNSPOT_COMMIT_SERIES", str(root))
    assert cc.commit_series_dir() == root.resolve()


def test_commit_series_roundtrip_preserves_data(tmp_path: Path) -> None:
    s0, u0 = date(2020, 1, 1), date(2020, 1, 10)
    idx = pd.date_range(pd.Timestamp(s0), pd.Timestamp(u0), freq="D")
    series = pd.Series([0, 1, 0, 3, 2, 0, 0, 5, 1, 0], index=idx, name="commits")

    p = cc.save_commit_series_cache(
        series, "alice", "alice/demo", s0, u0, root=tmp_path,
    )
    assert p.is_file()
    meta = cc.commit_series_meta_path(p)
    assert meta.is_file()

    back = cc.try_load_commit_series(
        "alice", "alice/demo", s0, u0, root=tmp_path,
    )
    assert back is not None
    assert back.index.equals(series.index)
    assert back.to_numpy().tolist() == series.to_numpy().tolist()


def test_try_load_commit_series_returns_none_on_cache_miss(tmp_path: Path) -> None:
    out = cc.try_load_commit_series(
        "bob", "bob/ghost", date(2020, 1, 1), date(2020, 1, 2), root=tmp_path,
    )
    assert out is None


def test_stable_commit_cache_reused_when_until_changes(tmp_path: Path) -> None:
    s0, u0, u1 = date(2020, 1, 1), date(2020, 1, 10), date(2020, 1, 15)
    idx = pd.date_range(pd.Timestamp(s0), pd.Timestamp(u1), freq="D")
    series = pd.Series(range(len(idx)), index=idx, name="commits")

    p = cc.save_commit_series_cache(
        series, "alice", "alice/demo", s0, u1, root=tmp_path,
    )
    assert p.name == "alice__demo__from-2020-01-01.csv"

    # A lookup for an earlier `until` hits the stable file and clips the range.
    back = cc.try_load_commit_series(
        "alice", "alice/demo", s0, u0, root=tmp_path,
    )
    assert back is not None
    assert len(back) == 10
    assert back.index.max() == pd.Timestamp(u0)

    # Coverage lookup exposes the covered end so callers can extend the tail.
    entry = cc.load_commit_series_coverage(
        "alice", "alice/demo", s0, u1, root=tmp_path,
    )
    assert entry is not None
    cached, covered = entry
    assert covered == u1
    assert cached.sum() == series.sum()


def test_legacy_exact_window_cache_still_readable(tmp_path: Path) -> None:
    s0, u0 = date(2020, 1, 1), date(2020, 1, 5)
    idx = pd.date_range(pd.Timestamp(s0), pd.Timestamp(u0), freq="D")
    series = pd.Series([0, 2, 0, 0, 1], index=idx, name="commits")
    p = cc.commit_series_cache_path("alice", "alice/legacy", s0, u0, root=tmp_path)
    series.to_csv(p, index_label="date")

    back = cc.try_load_commit_series("alice", "alice/legacy", s0, u0, root=tmp_path)
    assert back is not None
    assert back.to_numpy().tolist() == [0, 2, 0, 0, 1]


def test_safe_segment_sanitizes_special_chars(tmp_path: Path) -> None:
    # Indirect: path construction must not contain raw slashes.
    p = cc.commit_series_cache_path(
        "al/ice", "al/ice/demo",
        date(2020, 1, 1), date(2020, 1, 2),
        root=tmp_path,
    )
    # User segment sanitized (the "/" in the login becomes "__")
    assert "al__ice" in p.parent.name
    # Repo segment sanitized to use "__" between owner and repo.
    assert "al__ice__demo" in p.name


def test_first_commit_date_cache_roundtrip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    d = date(2012, 4, 21)
    p = cc.save_first_commit_date("alice", d)
    assert p.is_file()
    assert cc.try_load_first_commit_date("alice") == d
    assert (
        cc.first_commit_date_cache_path("a/b")
        == tmp_path / "sunspot" / "first_commit_date" / "a__b.json"
    )


@pytest.mark.parametrize("payload", ["null", "[]", "true", "7", '"text"'])
def test_non_object_metadata_falls_back_to_csv(tmp_path: Path, monkeypatch, payload) -> None:
    first, last = date(2020, 1, 1), date(2020, 1, 2)
    counts = pd.Series([2, 1], index=pd.date_range(first, last))
    path = cc.save_commit_series_cache(counts, "u", "u/r", first, last, root=tmp_path)
    cc.commit_series_meta_path(path).write_text(payload, encoding="utf-8")
    entry = cc.load_commit_series_coverage("u", "u/r", first, last, root=tmp_path)
    assert entry is not None and entry[1] == first
    assert entry[0].tolist() == [2, 1]

    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    cc.first_commit_date_cache_path("u").write_text(payload, encoding="utf-8")
    assert cc.try_load_first_commit_date("u") is None


def test_current_day_is_provisional_even_for_exact_window_files(tmp_path, monkeypatch) -> None:
    today = date(2024, 3, 1)
    monkeypatch.setattr(cc, "utc_today", lambda: today)
    counts = pd.Series([1], index=[pd.Timestamp(today)], name="commits")
    path = cc.save_commit_series_cache(counts, "u", "u/r", today, today, root=tmp_path)
    assert cc._read_meta_until(path) == date(2024, 2, 29)
    legacy = cc.commit_series_cache_path("u", "u/old", today, today, root=tmp_path)
    counts.to_csv(legacy, index_label="date")
    for repo in ("u/r", "u/old"):
        assert cc.try_load_commit_series("u", repo, today, today, root=tmp_path) is None


_FEB29 = date(2024, 2, 29)
_MAR1 = date(2024, 3, 1)
_MAR2 = date(2024, 3, 2)
_MAR3 = date(2024, 3, 3)
_EARLIER = "2024-02-29T12:00:00Z"
_MORNING = "2024-03-01T09:00:00Z"
_AFTERNOON = "2024-03-01T14:00:00Z"
_LATE = "2024-03-01T23:59:00Z"
_NEXT_DAY = "2024-03-02T01:00:00Z"


@pytest.fixture
def fetch_commits(tmp_path, monkeypatch):
    """Use a real cache and supply either timestamps or an HTTP error for each page."""
    monkeypatch.setattr(gh, "_LOW_RATE_LIMIT_WARNED", True)
    monkeypatch.setattr(gh.time, "sleep", lambda _: None)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.setenv("SUNSPOT_CACHE", str(tmp_path))
    monkeypatch.setenv("SUNSPOT_COMMIT_SERIES", str(tmp_path / "counts"))

    def fetch(today: date, expected_since: date | None, *pages, until: date | None = None):
        monkeypatch.setattr(gh, "utc_today", lambda: today)
        monkeypatch.setattr(cc, "utc_today", lambda: today)
        seen = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal seen
            if request.url.path == "/users/u/repos":
                return httpx.Response(200, json=[{"full_name": "u/r"}])
            assert request.url.path == "/repos/u/r/commits"
            assert expected_since is not None, "expected a cache hit"
            params = request.url.params
            assert params["since"] == f"{expected_since}T00:00:00Z"
            assert params["until"] == f"{until or today}T23:59:59Z"
            assert int(params["page"]) == seen + 1
            page = pages[seen]
            seen += 1
            if isinstance(page, int):
                return httpx.Response(page, json=[])
            if isinstance(page, httpx.Response):
                return page
            rows = [
                {"sha": f"{ts}-{i}", "commit": {"author": {"date": ts}}}
                for i, ts in enumerate(page)
            ]
            return httpx.Response(200, json=rows)

        monkeypatch.setattr(
            gh, "http_client",
            lambda: httpx.Client(
                base_url="https://example.test", transport=httpx.MockTransport(handler),
            ),
        )
        result = gh.public_commit_time_series("u", since=_FEB29, until=until)
        assert seen == len(pages)
        assert result["u/r"].tolist() == result["__all__"].tolist()
        return result["u/r"].tolist()

    return fetch


def test_open_day_replaced_until_closed_and_retained_on_failure(fetch_commits) -> None:
    assert fetch_commits(_MAR1, _FEB29, [_EARLIER, _MORNING]) == [1, 1]
    assert cc.try_load_commit_series("u", "u/r", _FEB29, _MAR1) is None
    assert fetch_commits(_MAR1, _MAR1, [_MORNING, _AFTERNOON], until=_MAR1) == [1, 2]
    assert fetch_commits(_MAR1, _MAR1, 503) == [1, 2]
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _AFTERNOON, _LATE, _NEXT_DAY]) == [1, 3, 1]
    assert fetch_commits(_MAR2, None, until=_MAR1) == [1, 3]
    assert fetch_commits(_MAR2, _MAR2, []) == [1, 3, 0]


@pytest.mark.parametrize("status", [404, 409, 206])
@pytest.mark.parametrize("page", [1, 2])
def test_skipped_page_cannot_replace_rows_or_advance_coverage(fetch_commits, status, page) -> None:
    assert fetch_commits(_MAR1, _FEB29, [_EARLIER, _MORNING, _AFTERNOON]) == [1, 2]
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    meta = cc.commit_series_meta_path(path)
    before = path.read_bytes(), meta.read_bytes()
    assert cc._read_meta_until(path) == _FEB29

    # Even an older author date in a full page cannot certify the whole interval.
    pages = [status] if page == 1 else [[_NEXT_DAY] * 99 + [_EARLIER], status]
    assert fetch_commits(_MAR2, _MAR1, *pages) == [1, 2, 0]
    assert (path.read_bytes(), meta.read_bytes()) == before
    assert cc.try_load_commit_series("u", "u/r", _FEB29, _MAR1) is None

    counts = fetch_commits(_MAR3, _MAR1, [_MORNING, _AFTERNOON, _LATE, _NEXT_DAY])
    assert counts == [1, 3, 1, 0]
    assert cc._read_meta_until(path) == _MAR2
    assert fetch_commits(_MAR3, None, until=_MAR2) == [1, 3, 1]


@pytest.mark.parametrize("body", [
    b"{", b"{}", b"[null]", b"[{}]",
    b'[{"sha":"x","commit":{"author":{"date":"bad"}}}]',
])
def test_invalid_commit_page_is_not_an_empty_result(fetch_commits, body) -> None:
    assert fetch_commits(_MAR1, _FEB29, [_EARLIER, _MORNING]) == [1, 1]
    assert fetch_commits(_MAR2, _MAR1, httpx.Response(200, content=body)) == [1, 1, 0]
    assert cc.try_load_commit_series("u", "u/r", _FEB29, _MAR1) is None
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _LATE]) == [1, 2, 0]


def test_skipped_first_fetch_differs_from_successful_empty_page(fetch_commits) -> None:
    assert fetch_commits(_MAR2, _FEB29, 409, until=_MAR1) == [0, 0]
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    assert not path.exists()
    assert not cc.commit_series_meta_path(path).exists()
    assert fetch_commits(_MAR2, _FEB29, [], until=_MAR1) == [0, 0]
    assert cc._read_meta_until(path) == _MAR1
    assert fetch_commits(_MAR2, None, until=_MAR1) == [0, 0]


def test_empty_closing_refresh_replaces_provisional_counts(fetch_commits) -> None:
    assert fetch_commits(_MAR1, _FEB29, [_EARLIER, _MORNING]) == [1, 1]
    assert fetch_commits(_MAR2, _MAR1, [], until=_MAR1) == [1, 0]
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    assert cc._read_meta_until(path) == _MAR1
    assert fetch_commits(_MAR2, None, until=_MAR1) == [1, 0]


@pytest.mark.parametrize("old_root", [False, True])
@pytest.mark.parametrize("first_refresh_fails", [False, True])
def test_legacy_window_never_overrides_refreshed_series(
    fetch_commits, old_root, first_refresh_fails,
) -> None:
    root = cc._legacy_commit_series_dir() if old_root else None
    legacy = cc.commit_series_cache_path("u", "u/r", _FEB29, _MAR1, root=root)
    pd.Series([1, 1], index=pd.date_range(_FEB29, _MAR1), name="commits").to_csv(
        legacy, index_label="date",
    )
    original = legacy.read_bytes()
    response = 409 if first_refresh_fails else [_MORNING, _AFTERNOON]
    expected = [1, 1] if first_refresh_fails else [1, 2]
    assert fetch_commits(_MAR1, _MAR1, response) == expected
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    assert cc._read_meta_until(path) == _FEB29

    # The former exact match still needs a closing fetch after midnight.
    assert fetch_commits(_MAR2, _MAR1, 404, until=_MAR1) == expected
    assert cc.try_load_commit_series("u", "u/r", _FEB29, _MAR1) is None
    assert cc._read_meta_until(path) == _FEB29
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _AFTERNOON, _LATE, _NEXT_DAY]) == [1, 3, 1]
    assert cc._read_meta_until(path) == _MAR1
    assert fetch_commits(_MAR2, None, until=_MAR1) == [1, 3]
    assert legacy.read_bytes() == original


@pytest.mark.parametrize("old_root", [False, True])
@pytest.mark.parametrize("blocked_migration", [False, True])
def test_empty_stable_csv_cannot_certify_legacy_tail_after_midnight(
    fetch_commits, old_root, blocked_migration,
) -> None:
    root = cc._legacy_commit_series_dir() if old_root else None
    legacy = cc.commit_series_cache_path("u", "u/r", _FEB29, _MAR1, root=root)
    legacy.write_text("date,commits\n2024-02-29,1\n2024-03-01,1\n", encoding="utf-8")
    original = legacy.read_bytes()
    stable = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    stable.touch()
    meta = cc.commit_series_meta_path(stable)
    if blocked_migration:
        # A directory blocks replacement even when tests run with elevated permissions.
        meta.mkdir()
    else:
        meta.write_text('{"until":"2024-03-01"}', encoding="utf-8")

    assert fetch_commits(_MAR1, _MAR1, 409) == [1, 1]
    if blocked_migration:
        assert stable.read_bytes() == b""
        meta.rmdir()
    else:
        assert cc._read_meta_until(stable) == _FEB29
        assert stable.stat().st_size > 0

    # The fixture checks both request bounds and equality with the aggregate.
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _AFTERNOON], until=_MAR1) == [1, 2]
    assert cc._read_meta_until(stable) == _MAR1
    assert fetch_commits(_MAR2, None, until=_MAR1) == [1, 2]
    assert legacy.read_bytes() == original


def test_empty_stable_csv_keeps_earlier_cutoff_for_a_longer_legacy_window(fetch_commits) -> None:
    stable = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    stable.touch()
    cc.commit_series_meta_path(stable).write_text('{"until":"2024-02-29"}', encoding="utf-8")
    legacy = cc.commit_series_cache_path("u", "u/r", _FEB29, _MAR2)
    pd.Series([1, 1, 1], index=pd.date_range(_FEB29, _MAR2), name="commits").to_csv(
        legacy, index_label="date",
    )
    assert fetch_commits(_MAR3, _MAR1, [_MORNING, _LATE, _NEXT_DAY], until=_MAR2) == [1, 2, 1]
    assert cc._read_meta_until(stable) == _MAR2


def test_old_sidecar_claiming_today_is_corrected_even_if_refresh_fails(fetch_commits) -> None:
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    pd.Series([1, 1], index=pd.date_range(_FEB29, _MAR1), name="commits").to_csv(
        path, index_label="date",
    )
    cc.commit_series_meta_path(path).write_text('{"until":"2024-03-01"}', encoding="utf-8")
    before = path.read_bytes()
    assert fetch_commits(_MAR1, _MAR1, 404) == [1, 1]
    assert path.read_bytes() == before
    assert cc._read_meta_until(path) == _FEB29
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _LATE], until=_MAR1) == [1, 2]
    assert cc._read_meta_until(path) == _MAR1


@pytest.mark.parametrize("payload", [None, "{", "null", "[]", '{"until":"bad"}'])
def test_lost_sidecar_cannot_certify_the_last_observation(fetch_commits, payload) -> None:
    assert fetch_commits(_MAR1, _FEB29, [_EARLIER, _MORNING]) == [1, 1]
    path = cc.stable_commit_series_cache_path("u", "u/r", _FEB29)
    meta = cc.commit_series_meta_path(path)
    if payload is None:
        meta.unlink()
    else:
        meta.write_text(payload, encoding="utf-8")

    assert fetch_commits(_MAR2, _MAR1, 503, until=_MAR1) == [1, 1]
    assert cc.try_load_commit_series("u", "u/r", _FEB29, _MAR1) is None
    assert fetch_commits(_MAR2, _MAR1, [_MORNING, _LATE], until=_MAR1) == [1, 2]
    assert cc._read_meta_until(path) == _MAR1
    assert fetch_commits(_MAR2, None, until=_MAR1) == [1, 2]
