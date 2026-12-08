"""Minimal self-contained HTML report shell shared by the demos."""

from __future__ import annotations

from html import escape

CSS = """
:root { color-scheme: light dark; --bg:#f6f7f9; --card:#fff; --text:#1c2430; --muted:#5d6b7c;
  --line:#dfe4ea; --ok:#1a7f4b; --warn:#a15c00; --bad:#b3261e; --accent:#2457c5; }
@media (prefers-color-scheme: dark) { :root { --bg:#12161c; --card:#1b212a; --text:#e6eaf0;
  --muted:#9aa7b6; --line:#2c3541; --ok:#5fd093; --warn:#f0b35a; --bad:#ff8a80; --accent:#8fb2ff; } }
* { box-sizing: border-box; }
body { margin:0; padding:32px 20px 64px; background:var(--bg); color:var(--text);
  font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
main { max-width:1080px; margin:0 auto; }
h1 { font-size:24px; margin:0 0 4px; } h2 { font-size:17px; margin:32px 0 12px; }
.sub { color:var(--muted); margin:0 0 24px; }
.stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
.stat b { display:block; font-size:24px; font-variant-numeric:tabular-nums; }
.stat span { color:var(--muted); font-size:13px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:16px 18px; margin-bottom:12px; }
.scroll { overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:10px; }
table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
th,td { text-align:left; padding:9px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
th { font-size:12px; text-transform:uppercase; letter-spacing:.04em; color:var(--muted); white-space:nowrap; }
tr:last-child td { border-bottom:0; } td.num { text-align:right; white-space:nowrap; }
.tag { display:inline-block; padding:1px 8px; border-radius:99px; font-size:12px; border:1px solid currentColor; white-space:nowrap; }
.ok { color:var(--ok); } .warn { color:var(--warn); } .bad { color:var(--bad); } .muted { color:var(--muted); }
pre { white-space:pre-wrap; overflow-wrap:anywhere; margin:8px 0 0; padding:12px; border-radius:8px;
  background:var(--bg); border:1px solid var(--line); font:inherit; font-size:14px; }
.nowrap { white-space:nowrap; }
ul { margin:6px 0 0; padding-left:20px; }
footer { margin-top:32px; color:var(--muted); font-size:13px; }
"""


def page(title: str, subtitle: str, body: str, footer: str = "") -> str:
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(title)}</title><style>{CSS}</style></head><body><main>"
        f'<h1>{escape(title)}</h1><p class="sub">{escape(subtitle)}</p>{body}'
        f"<footer>{escape(footer)}</footer></main></body></html>\n"
    )


def stats(items: list[tuple[str, str]]) -> str:
    cells = "".join(f'<div class="stat"><b>{escape(v)}</b><span>{escape(k)}</span></div>' for k, v in items)
    return f'<div class="stats">{cells}</div>'


def tag(text: str, kind: str = "muted") -> str:
    return f'<span class="tag {kind}">{escape(text)}</span>'


def nowrap(text: str) -> str:
    """Escaped text that will not break across lines, for dates and reference numbers."""
    return f'<span class="nowrap">{escape(text)}</span>'


def table(headers: list[str], rows: list[list[str]], numeric: set[int] | None = None) -> str:
    """Rows hold already-escaped HTML fragments."""
    numeric = numeric or set()
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td{' class="num"' if i in numeric else ''}>{c}</td>" for i, c in enumerate(r)) + "</tr>"
        for r in rows
    )
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
