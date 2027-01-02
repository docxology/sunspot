# Changelog

All notable changes to `sunspot` are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the version scheme
declared in `pyproject.toml`.

## [Unreleased]

### Fixed

- Clip time series using the UTC calendar day of timezone-aware bounds.
- Refresh provisional UTC commit counts without double counting. Preserve
  cached rows across incomplete requests and prevent stale legacy files,
  empty stable CSVs or invalid metadata from marking provisional counts complete.
- Compute Spearman ranks within each rolling window and include every week
  in pooled cohort heatmaps.
- List importable package names in the generated API reference.

## [2026.12.29] (planned)

### Changed

- Use calendar versions in the form `YYYY.MM.DD`, with an optional same-day revision. Earlier release identifiers remain unchanged.

## [0.1.0] - 2026-12-26

### Added

- Public-repository standard surfaces: `docs/` documentation tree, task guides,
  manuscript configuration alignment, API reference, verification guide,
  citation/release metadata, and repository-local standard check scripts.
- Continuous integration standard-compliance checks alongside the project's own
  test gates.
