from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path

from automation_demos.common import llm

from . import export, pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="inbox-triage",
        description="Classify a folder of support emails, draft replies and route them to the right team.",
    )
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path("samples/inbox"),
        help="Folder of .eml or .txt emails. Default: samples/inbox",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output/inbox"),
        help="Folder to write triage.csv and report.html to. Default: output/inbox",
    )
    parser.add_argument("--policy", type=Path, help="JSON file with company, routes, always_human and guidelines.")
    parser.add_argument("--company", help="Company name; overrides the policy file.")
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        print(f"Not a folder: {args.folder}", file=sys.stderr)
        return 2
    try:
        policy = pipeline.load_policy(args.policy) if args.policy else pipeline.Policy()
    except (OSError, ValueError) as exc:  # unreadable, not JSON, or the wrong shape
        print(f"Could not load policy: {exc}", file=sys.stderr)
        return 2
    if args.company:
        policy = dataclasses.replace(policy, company=args.company)

    emails = pipeline.find_emails(args.folder)
    if not emails:
        print(f"No .eml or .txt files in {args.folder}", file=sys.stderr)
        return 2

    client, usage = llm.make_client(), llm.Usage()  # before any output, so a missing key fails cleanly
    print(f"Triaging {len(emails)} emails with {llm.MODEL}")

    def show(result: pipeline.Result) -> None:
        triage = result.triage
        detail = f"{triage.category} -> {result.action}" if triage else (result.error or "failed")
        print(f"  {result.email.file}: {detail}")

    results = pipeline.process(emails, pipeline.claude_classifier(client, usage, policy), policy, on_progress=show)

    args.out.mkdir(parents=True, exist_ok=True)
    export.write_csv(results, args.out / "triage.csv")
    export.write_html(results, args.out / "report.html", usage.summary())
    print(f"\n{usage.summary()}.\nCSV:    {args.out / 'triage.csv'}\nReport: {args.out / 'report.html'}")
    return 1 if all(r.error for r in results) else 0
