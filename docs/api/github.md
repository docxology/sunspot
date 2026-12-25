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
| `iter_commits(user_login, full_name, default_branch, *, since=None, until=None, client=None)` | Yields authored `(sha, datetime)` from `/commits?author=user_login&since=...&until=...`; stops when responses are exhausted. Records seen SHAs in the SQLite commit-seen audit log (not read back for dedup). |
| `to_daily_commit_counts(times: list[datetime]) -> pd.Series` | Daily sum of commit counts, name `commits`. |
| `public_commit_time_series(user_login, *, since=None, until=None, use_commit_cache=True) -> dict[str, pd.Series]` | Keys: `owner/repo` and `__all__` (sum). Uses the per-repo CSV cache when enabled; a per-repo HTTP error logs a warning and yields an empty series for that repo without aborting the run. |

## `commit_cache` ([`commit_cache.py`](../../src/sunspot/github/commit_cache.py))

| name | description |
|------|-------------|
| `github_data_dir() -> Path` | `output/github_data` (from cwd); base for default GitHub on-disk state. |
| `commit_series_dir() -> Path` | Default `github_data_dir()/commit_series` or `SUNSPOT_COMMIT_SERIES` if set. |
| `commit_series_cache_path(user, full_name, since, until, *, root=None) -> Path` | Legacy exact-window path `{repo}__{since}__{until}.csv` under `commit_series_dir()` / `{user}/` (or `root` if passed); still read for cache hits. |
| `stable_commit_series_cache_path(user, full_name, since, *, root=None) -> Path` | Stable path `{repo}__from-{since}.csv`, keyed only on the window start; new writes go here. |
| `commit_series_meta_path(path) -> Path` | Sidecar `.meta.json` recording the user, repo, and covered `[since, until]`. |
| `load_commit_series_coverage(...) -> tuple[pd.Series, date] \| None` | Returns cached series plus the covered end date, or `None` if missing/invalid. |
| `try_load_commit_series(...) -> pd.Series \| None` | Returns the daily series reindexed to `[since, until]` when cached coverage reaches `until`, else `None`. |
| `save_commit_series_cache(series, user, full_name, since, until, *, root=None) -> Path` | Writes the stable CSV + meta (covering through `until`). |
| `first_commit_date_cache_path(user_login) -> Path` | `default_cache_dir()/first_commit_date/{sanitized}.json`. |
| `try_load_first_commit_date(user_login) -> date \| None` | Read cached first-commit date. |
| `save_first_commit_date(user_login, d) -> Path` | Write cache after a successful API resolution. |

**Private** helpers: `_get` (rate-limit retry), DB init, throttle — not stable API.
