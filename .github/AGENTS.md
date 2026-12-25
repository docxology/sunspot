# AGENTS — `.github/`

Human-oriented walkthrough: [`GITHUB.md`](GITHUB.md).

| path | content |
|------|---------|
| [`workflows/ci.yml`](workflows/ci.yml) | GitHub Actions: Ubuntu, `astral-sh/setup-uv`, working directory default workspace root |

**Triggers:** `push` to `main`, `pull_request` targeting `main` (any branch of the PR).

**Job `test`:** `uv sync --locked --all-groups` then `uv run --no-sync ruff check src tests scripts` then `uv run --no-sync pytest -q` (pytest uses `addopts` from `pyproject.toml` — by default ``-m "not integration"`` for offline CI). `setup-uv` is pinned to `version: "0.14.0"` and actions are pinned to commit SHAs. To change markers or opt-in to network tests, adjust [`pyproject.toml`](../pyproject.toml) and the workflow line as needed.
