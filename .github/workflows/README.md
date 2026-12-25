# workflows/

GitHub Actions workflows.

| file | content |
|------|---------|
| `ci.yml` | `ci` workflow — one job (`test`) on `ubuntu-latest`: pinned checkout and `astral-sh/setup-uv` (`version: "0.14.0"`), then `uv sync --locked --all-groups`, `uv run --no-sync ruff check src tests scripts`, `uv run --no-sync pytest -q` |

Triggers: `push` to `main` and `pull_request` targeting `main`. Pytest runs
offline by default (`-m "not integration"` comes from `pyproject.toml`
`addopts`); network/GitHub-API tests opt in via the `integration` marker.

Parent: [`../GITHUB.md`](../GITHUB.md) / repo walkthrough: [`../AGENTS.md`](../AGENTS.md).
