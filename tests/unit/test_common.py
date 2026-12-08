"""Shared helpers: usage accounting, CLI wrapper and HTML building blocks."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from automation_demos.common import html, llm


def response(model="claude-opus-5-5", **usage) -> SimpleNamespace:
    defaults = {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_creation_input_tokens": None,
        "cache_read_input_tokens": None,
    }
    return SimpleNamespace(model=model, usage=SimpleNamespace(**{**defaults, **usage}))


def test_usage_accumulates_across_calls_including_cache_tokens():
    usage = llm.Usage()
    usage.add(response(input_tokens=1000, output_tokens=200, cache_creation_input_tokens=5000))
    usage.add(response(input_tokens=1000, output_tokens=300, cache_read_input_tokens=5000))
    assert (usage.calls, usage.input_tokens, usage.cache_read_tokens, usage.output_tokens) == (2, 7000, 5000, 500)
    # 7000 x $4 + 5000 x $0.40 + 500 x $20, per million tokens
    assert usage.estimated_cost() == pytest.approx(0.04)
    assert usage.summary() == "2 model calls, 12,000 input and 500 output tokens, about $0.040"


def test_cost_is_omitted_for_models_without_a_known_price(monkeypatch):
    monkeypatch.setattr(llm, "MODEL", "some-future-model")
    usage = llm.Usage()
    usage.add(response(input_tokens=10, output_tokens=5))
    assert usage.estimated_cost() is None
    assert usage.summary() == "1 model calls, 10 input and 5 output tokens"


def test_run_cli_passes_through_the_exit_code():
    assert llm.run_cli(lambda: 0) == 0
    assert llm.run_cli(lambda: 1) == 1


def test_run_cli_turns_setup_problems_into_exit_code_2(capsys):
    def main() -> int:
        raise llm.ConfigError(llm.NO_KEY)

    assert llm.run_cli(main) == 2
    assert "No API credentials found" in capsys.readouterr().err


def test_page_is_self_contained_and_escapes_its_text():
    page = html.page("A <title>", "sub & title", "<p>body</p>", "foot <er>")
    assert page.startswith("<!DOCTYPE html>") and "<p>body</p>" in page
    assert "A &lt;title&gt;" in page and "sub &amp; title" in page and "foot &lt;er&gt;" in page
    assert "<script" not in page and "http" not in page  # no scripts, no external requests


def test_html_helpers_escape_values():
    assert html.tag("<x>", "ok") == '<span class="tag ok">&lt;x&gt;</span>'
    assert "<b>3 &amp; 4</b><span>Docs &lt;n&gt;</span>" in html.stats([("Docs <n>", "3 & 4")])


def test_nowrap_escapes_its_text():
    assert html.nowrap("<2026-11-03>") == '<span class="nowrap">&lt;2026-11-03&gt;</span>'


def test_table_escapes_headers_marks_numeric_columns_and_trusts_cells():
    table = html.table(["Name <x>", "Total"], [["<i>a</i>", "5"]], numeric={1})
    assert "<th>Name &lt;x&gt;</th>" in table
    assert "<td><i>a</i></td>" in table and '<td class="num">5</td>' in table
