# AGENTS — repository root

Treat correlations as exploratory associations. Use public activity only, align by UTC day and keep any inference about causality out of reports.

Before submitting, follow the [setup and verification guide](docs/quickstart.md). Install with `uv sync --locked --all-groups`, then run `uv run --no-sync ruff check src tests scripts` and `uv run --no-sync pytest -q` to match the CI check scope. Pytest excludes `integration` tests by default. Two CLI date-default tests can still attempt solar-data fetches on an empty cache. Use the quickstart’s explicit deselections when a run must avoid those requests. Run the live integration selection only when requested. The [test guide](tests/README.md) describes the fixture and network boundaries.

| path | content |
|------|---------|
| `src/sunspot/` | Python package: CLI (`correlate` + `cohort`), `correlate/` (package) + `cohort.py`, `config.py`, `cohort_presets.py`, `datasets/`, `github/`, `align/`, `stats/`, `tables.py`, `viz/` (incl. `viz/cohort.py`) |
| `docs/` | Modular reference: API (`docs/api/*.md`), topical method notes (`docs/methods/`), per-dataset references (`docs/measures/`); index in `docs/README.md` |
| `tests/` | Pytest: parsers on real-style fixtures; offline report tests with synthetic activity and solar-like series |
| `pyproject.toml` | `uv` project; `sunspot` script → `sunspot.cli:main` |
| `.github/workflows/ci.yml` | `uv sync --locked --all-groups`, `ruff check src tests scripts`, `pytest` |

**Public CLI:**

```text
uv run sunspot correlate <user>
  [--since YYYY-MM-DD]   # default: user's first GitHub commit (search/commits → /users created_at fallback)
  [--until YYYY-MM-DD]   # default: today (UTC)
  [--metrics ssn,f107,dst,ap]
  [--rolling-window 90 --lag-max 60]
  [--bootstrap 0 --no-prewhiten --top-repos 8 --no-acf --no-spectral]
  [--no-mosaic --no-commit-cache --compare-users a,b,c]
 [--font-scale 1.45 --line-width 1.9 --dpi 300 --theme light]
  [--log-level INFO -v --quiet --out /path/to/run]
```

```text
uv run sunspot cohort a,b,c
  [--preset full|panel|ai|famous|wide]   # alternative to a,b,c
  [--since YYYY-MM-DD]   # if omitted: see --since-policy
  [--since-policy union|intersection]   # default: union = min first-commit (longest window); intersection = max
  [--until YYYY-MM-DD]   # default: today (UTC)
  [--metrics ssn,f107,dst,ap]  [--out /path]  [--no-mosaic]  [--no-commit-cache]
  [--logins-file /path]  [--min-active-days 30]  [--large-cohort]  [--large-cohort-threshold 200]
 [--font-scale 1.45 --line-width 1.9 --dpi 300 --theme light]
```

`--since` defaults to the earliest commit GitHub knows for `<user>` via
`sunspot.github.commits.first_commit_date`; on lookup failure the CLI fails
fast with a hint to set `--since` explicitly. `--until` defaults to today
(UTC). Default run root: `output/correlate/{user}__{since}__{until}/` with
the resolved dates. Logging configured by
`sunspot.logutil.configure_sunspot_logging`, invoked from `cli.py` before
work; honours `SUNSPOT_LOG_LEVEL` when no flag is set.

**Python API:** `from sunspot.correlate import run_correlation_report` —
keyword args: `since`, `until`, `metrics`, `out_dir`,
`use_commit_cache=True`, `compare_user_logins=None`, `rolling_window=90`,
`lag_max=60`, `make_mosaic=True`, `bootstrap=0`, `prewhiten=True`, `top_repos=8`,
`enable_acf=True`, `enable_spectral=True`, `style_overrides=None`.
**Config:** [docs/configuration.md](docs/configuration.md) lists env vars; implementation in `src/sunspot/config.py`.

**Cohort API:** `from sunspot.cohort import run_cohort_report, default_cohort_dir, read_logins_file` —
multi-user window, `min_active_days` / `large_cohort` keyword args. Guide: [docs/large_cohort.md](docs/large_cohort.md).

**Caching:** SILSO/OMNI URL files under `~/.cache/sunspot/url/` (set `XDG_CACHE_HOME`
to move the `sunspot` directory). **GitHub** per-repo commit CSVs and the commit-seen
audit DB default to **`output/github_data/`** (`commit_series/`, `github_cache.sqlite3`);
see `output/github_data/README.md`. Set `SUNSPOT_COMMIT_SERIES` (CSV tree) or
`SUNSPOT_CACHE` (parent of `github_cache.sqlite3`) to override; legacy
`~/.cache/sunspot/commit_series/` is still read for cache hits.

## Learned User Preferences

- Plot outputs should prioritize readable annotations: larger fonts, thicker lines, legends, time-window metadata, supported statistical significance markings, and high-resolution mosaics that preserve source image aspect ratios.
- Analysis runs should emit plaintext or tidy statistical outputs alongside visualizations, with daily statistics and rolling or moving-average correlations where the data support them.

## Learned Workspace Facts

- Cohort among-user output includes `analysis/multi_user_associations.csv` with one row per (user, metric) and an `insufficient_active` column when the user is below `min_active_days` (missing `rho`/`p` for those rows). When the among-user block runs, the pipeline also writes per-metric `correlation_distribution_{metric}.*` under `visualizations/cohort/` and `analysis/`, and records `correlation_distribution` in `statistics/report.json`. See `docs/large_cohort.md` for `large_cohort` tradeoffs and skipped plots.

The [documentation index](docs/README.md) links to the [offline verification guide](docs/quickstart.md).

## Outputs and caches


Run directories under `output/correlate/` are untracked scratch space. What *is* versioned under `output/`: the `README.md` / `AGENTS.md` layout stubs, the `github_data/` per-repo commit-CSV tree (the `github_cache.sqlite3` commit-seen audit DB is ignored via `*.sqlite`), `_logs/` notes, and the cohort run logs / login lists. The CLI default run root is `output/correlate/{user}__{since}__{until}/`. GitHub per-repo commit CSVs + commit-seen sqlite default to `output/github_data/`. The commit-seen table records `(user, repo, sha)` for auditing; `__all__` is the plain per-repo sum (a commit pushed to two owned repos is counted in each).
