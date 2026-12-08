from __future__ import annotations

import argparse
import sys
from pathlib import Path

from automation_demos.common import llm

from . import export, pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="invoice-extractor",
        description="Extract invoice data from a folder of PDFs, images and text files into a spreadsheet.",
    )
    parser.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path("samples/invoices"),
        help="Folder of invoices to read. Default: samples/invoices",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output/invoices"),
        help="Folder to write invoices.xlsx and report.html to. Default: output/invoices",
    )
    args = parser.parse_args(argv)

    if not args.folder.is_dir():
        print(f"Not a folder: {args.folder}", file=sys.stderr)
        return 2
    documents = pipeline.find_documents(args.folder)
    if not documents:
        print(f"No supported documents in {args.folder}", file=sys.stderr)
        return 2

    client, usage = llm.make_client(), llm.Usage()  # before any output, so a missing key fails cleanly
    print(f"Processing {len(documents)} documents with {llm.MODEL}")
    results = pipeline.process(
        documents,
        pipeline.claude_extractor(client, usage),
        on_progress=lambda r: print(f"  {r.file}: {r.error or r.status}"),
    )

    args.out.mkdir(parents=True, exist_ok=True)
    export.write_xlsx(results, args.out / "invoices.xlsx")
    export.write_html(results, args.out / "report.html", usage.summary())

    flagged = sum(r.status != "ok" for r in results)
    print(f"\n{len(results) - flagged} ready, {flagged} for review. {usage.summary()}.")
    print(f"Spreadsheet: {args.out / 'invoices.xlsx'}\nReport:      {args.out / 'report.html'}")
    return 1 if all(r.error for r in results) else 0
