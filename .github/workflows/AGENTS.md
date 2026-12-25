# AGENTS.md — `sunspot/.github/workflows`

## What this is

GitHub Actions workflows. Exactly one: [`ci.yml`](ci.yml) — job `test`
(ubuntu-latest, pinned `actions/checkout` and `astral-sh/setup-uv` at
`version: "0.14.0"`): `uv sync --locked --all-groups` → `uv run --no-sync
ruff check src tests scripts` → `uv run --no-sync pytest -q` (offline;
`integration`-marked tests excluded via `pyproject.toml` addopts). Triggers:
push/PR on `main`.

## Layout (verified by direct listing, 2026-08-29)

```
ci.yml
```

## Gotchas

- CI runs on push to `main` and on PRs targeting `main`; the repo root is a
  standalone project with `src/`, `tests/`, `pyproject.toml`.
