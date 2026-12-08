"""Turn pytest's JUnit and coverage output into a job summary and README badge data.

Used by the CI workflow. Reads junit.xml and coverage.json from the current folder.
Badge files follow the shields.io endpoint format: https://shields.io/badges/endpoint-badge
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path


def read_tests(path: Path) -> dict[str, int]:
    """Total counts across every test suite in a JUnit XML file."""
    counts = {"tests": 0, "failures": 0, "errors": 0, "skipped": 0}
    for suite in ET.parse(path).getroot().iter("testsuite"):
        for key in counts:
            counts[key] += int(suite.get(key, 0))
    counts["passed"] = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    return counts


def read_coverage(path: Path) -> float:
    return float(json.loads(path.read_text(encoding="utf-8"))["totals"]["percent_covered"])


def coverage_colour(percent: float) -> str:
    for floor, colour in ((95, "brightgreen"), (90, "green"), (80, "yellow"), (70, "orange")):
        if percent >= floor:
            return colour
    return "red"


def tests_badge(counts: dict[str, int]) -> dict[str, object]:
    failed = counts["failures"] + counts["errors"]
    message = f"{counts['passed']} passed" + (f", {failed} failed" if failed else "")
    return {"schemaVersion": 1, "label": "tests", "message": message, "color": "red" if failed else "brightgreen"}


def coverage_badge(percent: float) -> dict[str, object]:
    return {"schemaVersion": 1, "label": "coverage", "message": f"{percent:.0f}%", "color": coverage_colour(percent)}


def summary(counts: dict[str, int] | None, percent: float | None) -> str:
    lines = ["## Test results", "", "| Measure | Result |", "|---|---|"]
    if counts is not None:
        lines.append(f"| Tests passed | {counts['passed']} of {counts['tests']} |")
        lines.append(f"| Failed or errored | {counts['failures'] + counts['errors']} |")
        lines.append(f"| Skipped | {counts['skipped']} |")
    if percent is not None:
        lines.append(f"| Coverage (lines and branches) | {percent:.1f}% |")
    if counts is None and percent is None:
        lines.append("| No results found | the test step did not produce output |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--junit", type=Path, default=Path("junit.xml"))
    parser.add_argument("--coverage", type=Path, default=Path("coverage.json"))
    parser.add_argument("--summary", type=Path, help="Markdown file to append the summary to.")
    parser.add_argument("--badges", type=Path, help="Folder to write tests.json and coverage.json badge data to.")
    args = parser.parse_args(argv)

    counts = read_tests(args.junit) if args.junit.exists() else None
    percent = read_coverage(args.coverage) if args.coverage.exists() else None

    text = summary(counts, percent)
    if args.summary:
        with args.summary.open("a", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text)

    if args.badges and counts is not None and percent is not None:
        args.badges.mkdir(parents=True, exist_ok=True)
        (args.badges / "tests.json").write_text(json.dumps(tests_badge(counts)), encoding="utf-8")
        (args.badges / "coverage.json").write_text(json.dumps(coverage_badge(percent)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
