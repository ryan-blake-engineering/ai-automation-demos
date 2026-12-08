from __future__ import annotations

import argparse
import sys
from html import escape
from pathlib import Path

from automation_demos.common import html, llm

from . import assistant

LABEL_KIND = {
    "sourced": "ok",
    "partly covered": "warn",
    "not in the documents": "muted",
    "no source found": "warn",
    "failed": "bad",
}


def write_html(answers: list[assistant.Answer], path: Path, usage_summary: str) -> None:
    body = html.stats(
        [
            ("Questions", str(len(answers))),
            ("Answered with sources", str(sum(a.grounded for a in answers))),
            ("Not in the documents", str(sum(a.label == "not in the documents" for a in answers))),
            ("Unverified", str(sum(a.label == "no source found" for a in answers))),
        ]
    )
    body += "<h2>Answers</h2>"
    for a in answers:
        card = f"<b>{escape(a.question)}</b> "
        if a.error:
            card += html.tag("failed", "bad") + f'<p class="bad">{escape(a.error)}</p>'
        else:
            card += html.tag(a.label, LABEL_KIND[a.label])
            card += f'<p style="white-space:pre-wrap">{escape(a.text)}</p>'
            if a.sources:
                items = "".join(
                    f'<li><b>[{s.number}] {escape(s.document)}</b><br><span class="muted">“{escape(s.quote)}”</span></li>'
                    for s in a.sources
                )
                card += f'<ul style="list-style:none;padding-left:0">{items}</ul>'
        body += f'<div class="card">{card}</div>'
    path.write_text(
        html.page(
            "Knowledge-base assistant",
            "Answers come only from the company's own documents, each with the exact passage it relies on.",
            body,
            usage_summary,
        ),
        encoding="utf-8",
    )


def print_answer(a: assistant.Answer) -> None:
    print(f"\nQ: {a.question}")
    if a.error:
        print(f"   failed: {a.error}")
        return
    print(a.text)
    for s in a.sources:
        print(f'   [{s.number}] {s.document}: "{s.quote}"')
    if a.label != "sourced":
        print(f"   ({a.label})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="kb-assistant",
        description="Answer questions from a folder of documents, citing the passage behind each answer.",
    )
    parser.add_argument("questions", nargs="*", help="Questions to ask. Omit to use questions.txt in the folder.")
    parser.add_argument(
        "--docs", type=Path, default=Path("samples/kb"), help="Folder of .md and .txt documents. Default: samples/kb"
    )
    parser.add_argument(
        "--out", type=Path, default=Path("output/kb"), help="Folder to write report.html to. Default: output/kb"
    )
    args = parser.parse_args(argv)

    try:
        documents = assistant.load_documents(args.docs)
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 2

    questions = args.questions
    if not questions:
        question_file = args.docs / "questions.txt"
        if not question_file.exists():
            print("Give a question, or add questions.txt to the documents folder", file=sys.stderr)
            return 2
        text = question_file.read_text(encoding="utf-8", errors="replace")
        questions = [line.strip() for line in text.splitlines() if line.strip()]
        if not questions:
            print(f"{question_file} has no questions in it", file=sys.stderr)
            return 2

    client, usage = llm.make_client(), llm.Usage()  # before any output, so a missing key fails cleanly
    print(f"{len(documents)} documents loaded, answering with {llm.MODEL}")
    answers = []
    for question in questions:
        answer = assistant.ask(client, documents, question, usage)
        print_answer(answer)
        answers.append(answer)

    args.out.mkdir(parents=True, exist_ok=True)
    write_html(answers, args.out / "report.html", usage.summary())
    print(f"\n{usage.summary()}.\nReport: {args.out / 'report.html'}")
    return 1 if all(a.error for a in answers) else 0
