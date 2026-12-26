# sunspot — documentation

- [Setup, offline checks, and manuscript rendering](quickstart.md)
- [Project scope and interpretation](scope.md)
- [Manuscript](manuscript/README.md) and [status](manuscript_status.md)
- [Maintenance backlog](TODO.md)

## Topical guides

| topic | folder | content |
|-------|--------|---------|
| Statistical methods | [`methods/`](methods/README.md) | Regression diagnostics, correlation, time-lag analysis, mutual information |
| Geophysical inputs  | [`measures/`](measures/README.md) | SSN, F10.7, Dst, Ap — physics, units, sources, pitfalls |
| Environment and CLI | [`configuration.md`](configuration.md) | `SUNSPOT_*` / `XDG_*` / GitHub token table and `config.py` |
| Many logins (cohort) | [`large_cohort.md`](large_cohort.md) | `--logins-file`, large-cohort mode, correlation histograms |


## API reference

| module | file |
|--------|------|
| CLI (`sunspot.cli`) — `correlate` / `cohort` | [`api/cli.md`](api/cli.md)        |
| Single-user + anchor pipeline             | [`api/correlate.md`](api/correlate.md) |
| Cohort (multi-user-only)                  | [`api/cohort.md`](api/cohort.md)  |
| Logging                                     | [`api/logutil.md`](api/logutil.md) |
| Alignment / z-scores                        | [`api/align.md`](api/align.md)    |
| Datasets (SILSO, OMNI2, NOAA, URL cache)    | [`api/datasets.md`](api/datasets.md) |
| GitHub API + commit cache                   | [`api/github.md`](api/github.md)  |
| Statistics (correlation, spectral, **information**) | [`api/stats.md`](api/stats.md) |
| Plaintext analysis tables                   | [`api/tables.md`](api/tables.md)  |
| Plots and mosaic                            | [`api/viz.md`](api/viz.md)        |

```mermaid
flowchart TB
    CLI["sunspot.cli"]
    OR["sunspot.correlate"]
    CO["sunspot.cohort"]
    GH["sunspot.github"]
    DS["sunspot.datasets"]
    AL["sunspot.align"]
    ST["sunspot.stats<br/>correlation · information · spectral · per_repo · multi_user"]
    VZ["sunspot.viz<br/>plots · multi_user · cohort · mosaic · style"]
    OUT1["output/correlate/{user}__{since}__{until}/"]
    OUT2["output/correlate/cohort_nN__{since}__{until}/"]

    CLI --> OR
    CLI --> CO
    OR --> GH
    CO --> GH
    OR --> DS
    CO --> DS
    OR --> AL
    CO --> AL
    OR --> ST
    CO --> ST
    OR --> VZ
    CO --> VZ
    ST --> VZ
    VZ --> OUT1
    VZ --> OUT2
    ST --> OUT1
    ST --> OUT2
    GH --> OUT1
    GH --> OUT2
    DS --> OUT1
    DS --> OUT2
```

Per-package signposts: [`src/sunspot/README.md`](../src/sunspot/README.md)
and [`src/sunspot/AGENTS.md`](../src/sunspot/AGENTS.md) (and each
subpackage under `src/sunspot/`).

## Repository-standard documentation

- [Documentation index](documentation-index.md) — complete index of documents under `docs/`.
- [Repository standard](repository-standard.md) — the docxology public-repository standard followed here.
- [Verification](verification.md) — exact reproducible verification commands and what they prove.
- Guides: [getting started](guides/getting-started.md), [testing](guides/testing.md), [manuscript rendering](guides/manuscript-rendering.md), [versioning and releases](guides/versioning-and-releases.md).
- [Manuscript](manuscript/README.md) · [API reference](api/README.md) · [Release notes v0.1.0](releases/v0.1.0.md)
