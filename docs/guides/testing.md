# Testing

The test suite is part of the tracked source and should run offline with real files or deterministic fixtures.

```bash
uv sync --locked --all-groups
uv run --no-sync pytest -q
```

## Related gates

```bash
uv run --no-sync ruff check src tests scripts
```

See [../verification.md](../verification.md) for expected scope and
[../manuscript/README.md](../manuscript/README.md) for manuscript checks.
