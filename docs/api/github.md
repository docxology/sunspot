# `sunspot.github`

## `client` ([`client.py`](../../src/sunspot/github/client.py))

| name | description |
|------|-------------|
| `github_token() -> str \| None` | `GITHUB_TOKEN` or `GH_TOKEN`. |
| `has_github_token() -> bool` | Whether a non-empty token exists. |
| `github_headers() -> dict` | `Accept`, `User-Agent`, optional `Authorization: Bearer`. |
| `default_sqlite_path() -> Path` | If **`SUNSPOT_CACHE`** is set: `{SUNSPOT_CACHE}/github_cache.sqlite3`; else **`output/github_data/github_cache.sqlite3`** (resolved from `cwd`, see `github_data_dir()` in `commit_cache.py`). A one-time copy from `~/.cache/sunspot/github_cache.sqlite3` may run if the new file is missing. |
| `http_client() -> httpx.Client` | Base URL `https://api.github.com`, shared headers, `httpx.Timeout(60.0, connect=20.0)` (60 s overall, 20 s connect). |

**Rate limits:** unauthenticated calls are **very** low (on the order of tens
of requests per hour for search-related endpoints). For multi-repo or
[cohort](cohort.md) runs, set **`GITHUB_TOKEN`** (or **`GH_TOKEN`**) to a
read-only personal access token — the same `Authorization: Bearer` path
[`github_headers()`](../../src/sunspot/github/client.py) uses. The CLI and
`commits` log warnings when the API returns a rate-limit body and may sleep
until the reset window.

## `commits` ([`commits.py`](../../src/sunspot/github/commits.py))

| name | description |
|------|-------------|
| `first_commit_date(user_login, *, client=None, use_cache=True) -> date \| None` | If `use_cache` and `client` is `None`, returns `try_load_first_commit_date` when a JSON file exists under `default_cache_dir()/first_commit_date/`. Otherwise: `GET /search/commits?…` then `GET /users/{user_login}` `created_at`. Successful lookups are saved to that cache. Used when `--since` is omitted (correlate and cohort). |
| `list_public_repos(user_login, client=None) -> list[dict]` | Non-fork owner repos, paginated; each dict has `full_name`, `default_branch`, `pushed_at`. |
| `iter_commits(user_login, full_name, default_branch, *, since=None, until=None, client=None)` | Yields authored `(sha, datetime)` from `/commits?author=user_login&since=...&until=...`. HTTP 404 or 409 ends iteration without retracting earlier rows. Records seen SHAs in the SQLite commit-seen audit log. |
| `to_daily_commit_counts(times: list[datetime]) -> pd.Series` | Daily sum of commit counts, name `commits`. |
| `public_commit_time_series(user_login, *, since=None, until=None, use_commit_cache=True) -> dict[str, pd.Series]` | Keys include `owner/repo` and `__all__` (sum). A complete refresh replaces uncovered days, including days with no commits. If any page fails, including HTTP 404 or 409, cached counts and coverage are retained for the next attempt. |

## `commit_cache` ([`commit_cache.py`](../../src/sunspot/github/commit_cache.py))

| name | description |
|------|-------------|
| `github_data_dir() -> Path` | `output/github_data` (from cwd); base for default GitHub on-disk state. |
| `commit_series_dir() -> Path` | Default `github_data_dir()/commit_series` or `SUNSPOT_COMMIT_SERIES` if set. |
| `commit_series_cache_path(user, full_name, since, until, *, root=None) -> Path` | Legacy exact-window path `{repo}__{since}__{until}.csv` under `commit_series_dir()` / `{user}/` (or `root` if passed); still read for cache hits. |
| `stable_commit_series_cache_path(user, full_name, since, *, root=None) -> Path` | Stable path `{repo}__from-{since}.csv`, keyed only on the window start; new writes go here. |
| `commit_series_meta_path(path) -> Path` | Sidecar `.meta.json` recording the user, repo, start and last complete UTC day. With missing or invalid metadata, the final CSV date remains provisional and coverage ends the day before it. |
| `load_commit_series_coverage(...) -> tuple[pd.Series, date] \| None` | Prefers a readable stable series over exact-window files. A lookup corrects coverage that includes today and copies an open legacy window and its cutoff into a missing or zero-byte stable CSV. While a damaged stable entry prevents migration, the last legacy day remains provisional. Returns `None` when coverage is unavailable. |
| `try_load_commit_series(...) -> pd.Series \| None` | Returns the daily series reindexed to `[since, until]` when cached coverage reaches `until`, else `None`. |
| `save_commit_series_cache(series, user, full_name, since, until, *, root=None) -> Path` | Stores provisional counts in the CSV. Coverage stops at the earlier of `until` and yesterday UTC, which can precede `since` for a run starting today. |
| `first_commit_date_cache_path(user_login) -> Path` | `default_cache_dir()/first_commit_date/{sanitized}.json`. |
| `try_load_first_commit_date(user_login) -> date \| None` | Read cached first-commit date. |
| `save_first_commit_date(user_login, d) -> Path` | Write cache after a successful API resolution. |

Older caches may already mark a day complete after a run that ended before
midnight UTC. If you first use such a cache after that day has closed, the
sidecar cannot distinguish a partial count from a full day. For a one-time
refresh, point `SUNSPOT_COMMIT_SERIES` and `XDG_CACHE_HOME` at fresh directories
and rerun the affected window with caching enabled. Keep the new series root
for subsequent runs.

**Private** helpers: `_get` (rate-limit retry), DB init, throttle — not stable API.
