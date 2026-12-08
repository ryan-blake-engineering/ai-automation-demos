from __future__ import annotations

import csv
from html import escape
from pathlib import Path

from automation_demos.common import html

from .pipeline import Result

ACTION_KIND = {"review draft and send": "ok", "human decides": "warn", "archive": "muted", "failed": "bad"}
URGENCY_KIND = {"high": "bad", "normal": "muted", "low": "muted"}


FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


def _text(value: str) -> str:
    """Neutralise text a spreadsheet would run as a formula when the CSV is opened.

    Subjects, senders and drafts come from outside. A leading apostrophe is the
    standard defence: spreadsheet programs then show the value as text.
    """
    return "'" + value if value.startswith(FORMULA_TRIGGERS) else value


def write_csv(results: list[Result], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "file",
                "from",
                "subject",
                "category",
                "urgency",
                "queue",
                "action",
                "reference",
                "summary",
                "why_human",
                "draft_reply",
                "error",
            ]
        )
        for r in results:
            t = r.triage
            row = [
                r.email.file,
                r.email.sender,
                r.email.subject,
                t.category if t else "",
                t.urgency if t else "",
                r.queue,
                r.action,
                (t.reference or "") if t else "",
                t.summary if t else "",
                "; ".join(r.human_reasons),
                (t.draft_reply or "") if t else "",
                r.error or "",
            ]
            writer.writerow([_text(value) for value in row])


def write_html(results: list[Result], path: Path, usage_summary: str) -> None:
    counts = {action: sum(r.action == action for r in results) for action in ACTION_KIND}
    body = html.stats(
        [
            ("Emails", str(len(results))),
            ("Draft ready", str(counts["review draft and send"])),
            ("Human decides", str(counts["human decides"])),
            ("Archived", str(counts["archive"])),
            ("Failed", str(counts["failed"])),
        ]
    )

    rows = []
    for r in results:
        t = r.triage
        rows.append(
            [
                escape(r.email.subject),
                escape(t.category.replace("_", " ")) if t else "",
                html.tag(t.urgency, URGENCY_KIND[t.urgency]) if t else "",
                escape(r.queue),
                html.tag(r.action, ACTION_KIND[r.action]),
            ]
        )
    body += "<h2>Inbox</h2>" + html.table(["Subject", "Category", "Urgency", "Queue", "Next step"], rows)

    body += "<h2>Detail</h2>"
    for r in results:
        t = r.triage
        card = f"<b>{escape(r.email.subject)}</b> {html.tag(r.action, ACTION_KIND[r.action])}"
        card += f'<div class="muted">From {escape(r.email.sender)} · {escape(r.email.file)}</div>'
        if t is None:
            card += f'<p class="bad">{escape(r.error or "failed")}</p>'
        else:
            card += f"<p>{escape(t.summary)}</p>"
            if r.human_reasons:
                card += "<ul>" + "".join(f'<li class="warn">{escape(x)}</li>' for x in r.human_reasons) + "</ul>"
            if t.draft_reply:
                card += f"<pre>{escape(t.draft_reply)}</pre>"
        body += f'<div class="card">{card}</div>'

    path.write_text(
        html.page(
            "Support inbox triage",
            "Claude classifies and drafts; fixed rules decide what a person must handle. Nothing is sent automatically.",
            body,
            usage_summary,
        ),
        encoding="utf-8",
    )
