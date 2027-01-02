"""CLI default-resolution tests (no network)."""

from __future__ import annotations

from datetime import date
from os import utime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from typer.testing import CliRunner

from sunspot import cli as cli_mod
from sunspot import correlate as cor
from sunspot.cli import app


@pytest.fixture(autouse=True)
def local_metric_series(monkeypatch: pytest.MonkeyPatch) -> None:
    """Supply deterministic metric features without contacting data providers."""
    def synthetic_metric(metric: str, *, since: date, until: date) -> pd.Series:
        dates = pd.date_range(since, until, freq="D")
        days = np.arange(len(dates))
        phase = {"ssn": 0.0, "f107": 1.0, "dst": 2.0}.get(metric, 0.0)
        return pd.Series(50 + 5 * np.sin(days / 8 + phase), index=dates, name=metric)

    monkeypatch.setattr("sunspot.correlate.pipeline._series_for_metric", synthetic_metric)


def _fake_commits(_user, *, since, until, use_commit_cache=True, **_):
    idx = pd.date_range(pd.Timestamp(since), pd.Timestamp(until), freq="D")
    s = pd.Series(0.0, index=idx, name="commits")
    return {"__all__": s, "a/r": s}


def test_since_defaults_to_first_commit_date(tmp_path: Path, monkeypatch) -> None:
    """--since omitted → resolved via github.first_commit_date."""
    seen: dict[str, date] = {}

    def fake_first(login: str, *, client=None) -> date:
        seen["user"] = login
        return date(2015, 6, 1)

    monkeypatch.setattr(cli_mod, "first_commit_date", fake_first)
    monkeypatch.setattr(cor, "public_commit_time_series", _fake_commits)

    runner = CliRunner()
    out = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "correlate", "alice",
            "--until", "2015-06-30",
            "--metrics", "f107",
            "--out", str(out),
            "--no-mosaic", "--no-spectral", "--no-acf",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen == {"user": "alice"}
    assert (out / "statistics" / "report.json").is_file()


def test_until_defaults_to_today(tmp_path: Path, monkeypatch) -> None:
    """--until omitted → today (UTC); --since stays explicit."""
    monkeypatch.setattr(cor, "public_commit_time_series", _fake_commits)
    runner = CliRunner()
    out = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "correlate", "alice",
            "--since", (date.today().replace(day=1)).isoformat(),
            "--metrics", "f107",
            "--out", str(out),
            "--no-mosaic", "--no-spectral", "--no-acf",
        ],
    )
    assert result.exit_code == 0, result.output
    assert (out / "statistics" / "report.json").is_file()


def test_discover_latest_cohort_skips_unusable_metadata(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    root = Path("output") / "correlate"
    for name, metadata, timestamp in [
        ("a-array", "[]", 40),
        ("b-invalid-json", "{", 30),
        ("c-other-kind", '{"report_kind": "single"}', 25),
        ("d-older-cohort", '{"report_kind": "cohort"}', 10),
        ("e-newer-cohort", '{"report_kind": "cohort"}', 20),
    ]:
        directory = root / name
        report = directory / "statistics" / "report.json"
        report.parent.mkdir(parents=True)
        report.write_text(metadata, encoding="utf-8")
        utime(report, (timestamp, timestamp))
        wide = directory / "data" / "commits" / "daily_users_wide.csv"
        wide.parent.mkdir(parents=True)
        wide.write_text("date,user\n", encoding="utf-8")

    assert cli_mod._discover_latest_cohort_run_for_regenerate() == root / "e-newer-cohort"


def test_utc_today_uses_utc_calendar_date(monkeypatch) -> None:
    from datetime import datetime, timezone

    from sunspot import timeutil

    class FakeDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                # Local clock (e.g. UTC+14) is already on the next calendar day.
                return datetime(2026, 12, 25, 13, 30)
            return datetime(2026, 12, 24, 23, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(timeutil, "datetime", FakeDateTime)
    assert timeutil.utc_today() == date(2026, 12, 24)


def test_until_default_uses_utc_today(tmp_path: Path, monkeypatch) -> None:
    """--until omitted resolves through utc_today(), not the local date."""
    seen: dict[str, date] = {}
    monkeypatch.setattr(cli_mod, "utc_today", lambda: date(2030, 1, 2))

    def fake_commits(_user, *, since, until, **_kwargs):
        seen["until"] = until
        idx = pd.date_range(pd.Timestamp(since), pd.Timestamp(until), freq="D")
        s = pd.Series(0.0, index=idx, name="commits")
        return {"__all__": s, "a/r": s}

    monkeypatch.setattr(cor, "public_commit_time_series", fake_commits)
    runner = CliRunner()
    out = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "correlate", "alice",
            "--since", "2029-12-01",
            "--metrics", "f107",
            "--out", str(out),
            "--no-mosaic", "--no-spectral", "--no-acf",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen["until"] == date(2030, 1, 2)


def test_since_resolution_failure_is_reported(tmp_path: Path, monkeypatch) -> None:
    """If first_commit_date returns None we fail loudly with a useful hint."""
    monkeypatch.setattr(cli_mod, "first_commit_date", lambda *_a, **_kw: None)
    runner = CliRunner()
    out = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "correlate", "ghost",
            "--until", "2020-01-01",
            "--metrics", "f107",
            "--out", str(out),
        ],
    )
    assert result.exit_code != 0
    assert "first commit date" in (result.output + str(result.exception))


def test_swapped_dates_are_rejected(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(cor, "public_commit_time_series", _fake_commits)
    runner = CliRunner()
    out = tmp_path / "run"
    result = runner.invoke(
        app,
        [
            "correlate", "alice",
            "--since", "2020-01-10",
            "--until", "2020-01-01",
            "--metrics", "f107",
            "--out", str(out),
        ],
    )
    assert result.exit_code != 0
    assert "must be on or before" in (result.output + str(result.exception))


def test_cohort_accepts_logging_flags(tmp_path: Path, monkeypatch) -> None:
    """Cohort has the same logging controls as correlate."""
    seen: dict[str, object] = {}

    def fake_run(logins, **kwargs):
        seen["logins"] = list(logins)
        seen["kwargs"] = kwargs
        out_dir = Path(kwargs["out_dir"])
        (out_dir / "statistics").mkdir(parents=True, exist_ok=True)
        (out_dir / "statistics" / "report.json").write_text("{}", encoding="utf-8")
        return {}

    monkeypatch.setattr(cli_mod, "run_cohort_report", fake_run)
    runner = CliRunner()
    out = tmp_path / "cohort"
    result = runner.invoke(
        app,
        [
            "cohort", "alice,bob",
            "--since", "2020-01-01",
            "--until", "2020-01-31",
            "--out", str(out),
            "--quiet",
            "--dpi", "300",
        ],
    )
    assert result.exit_code == 0, result.output
    assert seen["logins"] == ["alice", "bob"]
    assert seen["kwargs"]["out_dir"] == out


def test_cohort_logins_file_merges_and_passes_large_threshold(
    tmp_path: Path, monkeypatch,
) -> None:
    """File + comma logins union; threshold triggers large_cohort in kwargs."""
    f = tmp_path / "logins.txt"
    f.write_text("alice\nbob\n", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_run(logins, **kwargs):
        seen["logins"] = list(logins)
        seen["kwargs"] = kwargs
        out_dir = Path(kwargs["out_dir"])
        (out_dir / "statistics").mkdir(parents=True, exist_ok=True)
        (out_dir / "statistics" / "report.json").write_text("{}", encoding="utf-8")
        return {}

    monkeypatch.setattr(cli_mod, "run_cohort_report", fake_run)
    # carol from arg -> order file first then charlie,dave -> wait we need 3 for threshold 3
    f2 = tmp_path / "l2.txt"
    f2.write_text("alice\nbob\ncarol\n", encoding="utf-8")
    out = tmp_path / "o"
    result = CliRunner().invoke(
        app,
        [
            "cohort", "dave",  # 4th login
            "--logins-file", str(f2),
            "--since", "2020-01-01",
            "--until", "2020-01-31",
            "--out", str(out),
            "--large-cohort-threshold", "3",
        ],
    )
    assert result.exit_code == 0, result.output
    assert set(seen["logins"]) == {"alice", "bob", "carol", "dave"}
    assert seen["kwargs"].get("large_cohort") is True
    assert seen["kwargs"].get("min_active_days") == 30
