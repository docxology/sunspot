# Sunspot

Sunspot is a Python toolkit for comparing daily activity series with
sunspot and geomagnetic observations. It aligns observations by date and
writes exploratory associations, lag and rolling summaries, and plots.

- [Documentation index](docs/README.md)
- [Setup and offline verification](docs/quickstart.md)
- [Input sources and statistical methods](docs/README.md#topical-guides)
- [Scope and interpretation](docs/scope.md)
- [Manuscript](docs/manuscript/README.md)

The [archived author example](report/docxology/README.md) shows the report
format. Its associations describe that saved run. The draft manuscript
replays those artifacts together with synthetic verification fixtures.

## Install

Requires Python 3.12 or newer and [uv](https://docs.astral.sh/uv/). From the repository root, install the locked environment including development tools:

```sh
uv sync --locked --all-groups
```

## Quick start

Inspect the CLI and its commands:

```sh
uv run --no-sync sunspot --help
uv run --no-sync sunspot correlate --help
```

`sunspot correlate <github-user>` collects public commit activity and joins it with the configured solar and geomagnetic series, writing a run directory with report JSON, tables, and plots. See [docs/quickstart.md](docs/quickstart.md) and the [API reference](docs/api/README.md) for command flags, configuration, and Python entry points.

## Verification

Run the offline checks (the default pytest configuration excludes the opt-in live integration test):

```sh
uv run --no-sync ruff check src tests scripts
uv run --no-sync pytest -q -m 'not integration'
```

Run the live network integration test explicitly only when needed:

```sh
uv run --no-sync pytest -q -m integration
```

See [docs/verification.md](docs/verification.md) for the full verification contract and [docs/manuscript/README.md](docs/manuscript/README.md) for manuscript generation.

## Testing and verification

Tests live under `tests/` and run offline with `pytest` through the locked
environment. See [docs/verification.md](docs/verification.md) for exact commands
and the manuscript gates in [docs/manuscript/README.md](docs/manuscript/README.md).

## License and citation

Sunspot is released under the MIT License; see [LICENSE](LICENSE). Cite it with
the metadata in [CITATION.cff](CITATION.cff), and see [CHANGELOG.md](CHANGELOG.md)
for release history.
