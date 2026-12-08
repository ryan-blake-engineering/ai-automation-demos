"""The CI reporting script that feeds the job summary and the README badges."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from helpers import ROOT

spec = importlib.util.spec_from_file_location("ci_report", ROOT / "tools" / "ci_report.py")
ci_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci_report)

JUNIT = """<?xml version="1.0"?>
<testsuites>
  <testsuite name="pytest" tests="10" failures="{failures}" errors="{errors}" skipped="1"/>
</testsuites>"""


def write_inputs(folder: Path, failures: int = 0, errors: int = 0, percent: float = 97.72) -> None:
    (folder / "junit.xml").write_text(JUNIT.format(failures=failures, errors=errors))
    (folder / "coverage.json").write_text(json.dumps({"totals": {"percent_covered": percent}}))


def test_passing_run_produces_green_badges_and_a_summary(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_inputs(tmp_path)
    assert ci_report.main(["--summary", "summary.md", "--badges", "badges"]) == 0

    tests = json.loads((tmp_path / "badges" / "tests.json").read_text())
    coverage = json.loads((tmp_path / "badges" / "coverage.json").read_text())
    assert tests == {"schemaVersion": 1, "label": "tests", "message": "9 passed", "color": "brightgreen"}
    assert coverage == {"schemaVersion": 1, "label": "coverage", "message": "98%", "color": "brightgreen"}
    summary = (tmp_path / "summary.md").read_text()
    assert "| Tests passed | 9 of 10 |" in summary and "| Coverage (lines and branches) | 97.7% |" in summary


def test_failures_and_errors_turn_the_tests_badge_red(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_inputs(tmp_path, failures=2, errors=1)
    ci_report.main(["--badges", "badges"])
    tests = json.loads((tmp_path / "badges" / "tests.json").read_text())
    assert (tests["message"], tests["color"]) == ("6 passed, 3 failed", "red")


@pytest.mark.parametrize(
    ("percent", "colour"),
    [
        (100, "brightgreen"),
        (95, "brightgreen"),
        (94.9, "green"),
        (90, "green"),
        (85, "yellow"),
        (75, "orange"),
        (40, "red"),
    ],
)
def test_coverage_colour_bands(percent, colour):
    assert ci_report.coverage_colour(percent) == colour


def test_summary_is_appended_not_overwritten(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    write_inputs(tmp_path)
    (tmp_path / "summary.md").write_text("earlier step\n")
    ci_report.main(["--summary", "summary.md"])
    assert (tmp_path / "summary.md").read_text().startswith("earlier step\n## Test results")


def test_missing_inputs_are_reported_and_no_badges_are_written(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert ci_report.main(["--badges", "badges"]) == 0
    assert "No results found" in capsys.readouterr().out
    assert not (tmp_path / "badges").exists()
