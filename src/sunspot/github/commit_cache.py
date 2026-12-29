"""On-disk cache for per-repository daily commit counts (avoids re-fetching GitHub API)."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from sunspot import config
from sunspot.datasets.cache import default_cache_dir
from sunspot.timeutil import utc_today

_LOG = logging.getLogger(__name__)


def github_data_dir() -> Path:
    """
    Project-local base for GitHub client data under ``output/github_data/``
    (portable: archive or rsync this tree to reuse fetches on another machine).

    Override individual pieces with ``SUNSPOT_COMMIT_SERIES`` (per-repo CSV tree)
    or ``SUNSPOT_CACHE`` (SQLite, see :func:`sunspot.github.client.default_sqlite_path`).
    """
    return (Path.cwd() / "output" / "github_data").resolve()


def commit_series_dir() -> Path:
    """
    Directory root for per-user subfolders of per-repo daily CSVs. Default:
    ``output/github_data/commit_series/`` (see :func:`github_data_dir`).

    Set ``SUNSPOT_COMMIT_SERIES`` to an absolute path to use a different root
    (replaces the default, not merged with ``github_data_dir()``).
    """
    override = config.commit_series_root_from_env()
    if override is not None:
        return override
    return (github_data_dir() / "commit_series").resolve()


def _legacy_commit_series_dir() -> Path:
    return (default_cache_dir() / "commit_series").resolve()


def _safe_segment(s: str) -> str:
    return s.replace("\\", "_").replace("/", "__").replace(":", "-")


def commit_series_cache_path(
    user: str,
    full_name: str,
    since: date,
    until: date,
    *,
    root: Path | None = None,
) -> Path:
    """Legacy exact-window path: ``{repo}__{since}__{until}.csv``."""
    base = root if root is not None else commit_series_dir()
    base = base / _safe_segment(user)
    base.mkdir(parents=True, exist_ok=True)
    fn = f"{_safe_segment(full_name)}__{since.isoformat()}__{until.isoformat()}.csv"
    return base / fn


def stable_commit_series_cache_path(
    user: str,
    full_name: str,
    since: date,
    *,
    root: Path | None = None,
) -> Path:
    """Stable path keyed by (user, repo, since), independent of the moving ``until``."""
    base = root if root is not None else commit_series_dir()
    base = base / _safe_segment(user)
    base.mkdir(parents=True, exist_ok=True)
    fn = f"{_safe_segment(full_name)}__from-{since.isoformat()}.csv"
    return base / fn


def commit_series_meta_path(path: Path) -> Path:
    return path.with_name(path.stem + ".meta.json")


def _read_commit_series_path(p: Path) -> pd.Series | None:
    if not p.is_file() or p.stat().st_size == 0:
        return None
    try:
        df = pd.read_csv(p, index_col=0, parse_dates=True)
        if df.empty:
            s = pd.Series(dtype="float64", name="commits")
        else:
            s = df.squeeze("columns")
            if not isinstance(s, pd.Series):
                s = pd.Series(s.iloc[:, 0], name="commits")
            s = s.sort_index()
            s.index = pd.to_datetime(s.index).normalize()
            s.name = s.name or "commits"
    except (OSError, ValueError) as e:
        _LOG.debug("commit cache read failed %s: %s", p, e)
        return None
    nz = int((s > 0).sum()) if len(s) else 0
    _LOG.debug("commit cache hit: %s (%s non-zero days)", p.name, nz)
    return s


def _read_meta_until(path: Path) -> date | None:
    meta = commit_series_meta_path(path)
    if not meta.is_file() or meta.stat().st_size == 0:
        return None
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        until_s = data.get("until")
        if not isinstance(until_s, str):
            return None
        y, m, d = until_s.strip().split("-", 2)
        return date(int(y), int(m), int(d))
    except (OSError, ValueError, json.JSONDecodeError, TypeError) as e:
        _LOG.debug("commit cache meta read failed %s: %s", meta, e)
        return None


def _covered_until(series: pd.Series, path: Path) -> date | None:
    recorded = _read_meta_until(path)
    if recorded is not None:
        return recorded
    if len(series):
        # The last observation may have been written while that UTC day was
        # still open. Midnight alone cannot certify it if the sidecar is lost.
        return pd.Timestamp(series.index.max()).date() - timedelta(days=1)
    return None


def _write_series_meta(
    path: Path, user: str, full_name: str, since: date, until: date, rows: int,
) -> None:
    meta = {
        "user": user,
        "full_name": full_name,
        "since": since.isoformat(),
        "until": until.isoformat(),
        "rows": rows,
    }
    commit_series_meta_path(path).write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _clip_series_to_window(s: pd.Series, since: date, until: date) -> pd.Series:
    idx = pd.date_range(pd.Timestamp(since), pd.Timestamp(until), freq="D")
    out = s.reindex(idx, fill_value=0.0)
    out.name = "commits"
    return out


def load_commit_series_coverage(
    user: str,
    full_name: str,
    since: date,
    until: date,
    *,
    root: Path | None = None,
) -> tuple[pd.Series, date] | None:
    """
    Return ``(series, covered_until)`` for a cached per-repo series.

    Prefer the stable per-(user, repo, since) file, including any provisional
    counts beyond its last complete UTC day. Fall back to a legacy exact-window
    file only when no stable series is available. A provisional legacy window
    is copied to the stable cache to preserve its cutoff across midnight.
    """
    yesterday = utc_today() - timedelta(days=1)
    stable = stable_commit_series_cache_path(user, full_name, since, root=root)
    s = _read_commit_series_path(stable)
    if s is not None:
        covered = _covered_until(s, stable)
        if covered is None:
            return None
        if covered > yesterday:
            # An older writer may have certified today. Persist the correction
            # before a failed refresh can let that claim survive midnight.
            covered = yesterday
            try:
                _write_series_meta(stable, user, full_name, since, covered, len(s))
            except OSError as e:
                _LOG.debug("commit coverage correction failed %s: %s", stable, e)
        return s, covered

    p = commit_series_cache_path(user, full_name, since, until, root=root)
    s = _read_commit_series_path(p)
    if s is None and root is None:
        p2 = commit_series_cache_path(
            user, full_name, since, until, root=_legacy_commit_series_dir(),
        )
        s = _read_commit_series_path(p2)
    if s is None:
        return None
    covered = min(until, yesterday)
    # An interrupted stable write can leave an empty CSV or an orphaned
    # sidecar. Retry the final legacy day even after midnight. A surviving
    # cutoff can shorten coverage, but cannot certify an unreadable CSV.
    if stable.exists() or stable.is_symlink() or commit_series_meta_path(stable).exists():
        covered = min(covered, until - timedelta(days=1))
        previous = _read_meta_until(stable)
        if previous is not None:
            covered = min(covered, previous)
    if covered < until:
        try:
            # Only fill a missing or zero-length regular file during lookup.
            # Preserve unreadable data and never follow a link to write a copy.
            if stable.is_symlink() or (
                stable.exists() and (not stable.is_file() or stable.stat().st_size != 0)
            ):
                return s, covered
            save_commit_series_cache(s, user, full_name, since, covered, root=root)
        except OSError as e:
            _LOG.debug("legacy commit cache migration failed %s: %s", stable, e)
    return s, covered


def try_load_commit_series(
    user: str,
    full_name: str,
    since: date,
    until: date,
    *,
    root: Path | None = None,
) -> pd.Series | None:
    entry = load_commit_series_coverage(
        user, full_name, since, until, root=root,
    )
    if entry is None:
        return None
    s, covered = entry
    if covered < until:
        return None
    return _clip_series_to_window(s, since, until)


def save_commit_series_cache(
    series: pd.Series,
    user: str,
    full_name: str,
    since: date,
    until: date,
    *,
    root: Path | None = None,
) -> Path:
    p = stable_commit_series_cache_path(user, full_name, since, root=root)
    p.parent.mkdir(parents=True, exist_ok=True)
    out = series.sort_index()
    if out.name is None:
        out.name = "commits"
    covered = min(until, utc_today() - timedelta(days=1))
    # Stage both files on the destination filesystem. Publish new rows before
    # advancing a cutoff, and lower stale coverage before replacing the rows.
    meta = commit_series_meta_path(p)
    previous = _read_meta_until(p)
    with TemporaryDirectory(dir=p.parent) as staging:
        staged = Path(staging) / p.name
        out.to_csv(staged, index_label="date")
        _write_series_meta(staged, user, full_name, since, covered, len(out))
        staged_meta = commit_series_meta_path(staged)
        if not p.exists() or p.stat().st_size == 0 or (previous and previous > covered):
            staged_meta.replace(meta)
            staged.replace(p)
        else:
            staged.replace(p)
            staged_meta.replace(meta)
    _LOG.debug("wrote commit cache %s", p)
    return p


def first_commit_date_cache_path(user_login: str) -> Path:
    """``default_cache_dir()/first_commit_date/{sanitized_login}.json``."""
    base = default_cache_dir() / "first_commit_date"
    base.mkdir(parents=True, exist_ok=True)
    return base / f"{_safe_segment(user_login)}.json"


def try_load_first_commit_date(user_login: str) -> date | None:
    p = first_commit_date_cache_path(user_login)
    if not p.is_file() or p.stat().st_size == 0:
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as e:
        _LOG.debug("first_commit_date cache read failed %s: %s", p, e)
        return None
    if not isinstance(data, dict):
        return None
    ds = data.get("first_commit_date") or data.get("date")
    if not ds or not isinstance(ds, str):
        return None
    try:
        y, m, d = ds.strip().split("-", 2)
        return date(int(y), int(m), int(d))
    except (ValueError, TypeError) as e:
        _LOG.debug("first_commit_date cache bad date in %s: %s", p, e)
        return None


def save_first_commit_date(user_login: str, d: date) -> Path:
    p = first_commit_date_cache_path(user_login)
    payload = {
        "user_login": user_login,
        "first_commit_date": d.isoformat(),
    }
    p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    _LOG.debug("wrote first_commit_date cache %s", p)
    return p
