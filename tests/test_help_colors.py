"""Colored help: every line closes its own colors.

A help piped into `head` stops at any line; if a color opened on that line
were closed only on the next one, the terminal would stay colored. Each line
must end with no color open, and a color that spans lines is opened again on
the next one.
"""
import argparse
import re
import subprocess
import sys

import pytest

from pyntacle.parser import create_parser

ANSI = re.compile(r"\x1b\[[0-9;]*m")
RESET = "\x1b[0m"


def helps():
    top = create_parser()
    action = next(a for a in top._actions if isinstance(a, argparse._SubParsersAction))
    yield "pyntacle", top
    yield from action.choices.items()


def open_codes(line):
    """The codes still active at the end of the line."""
    active = ""
    for code in ANSI.findall(line):
        active = "" if code == RESET else active + code
    return active


@pytest.mark.parametrize("name,parser", list(helps()), ids=[n for n, _ in helps()])
def test_every_help_line_closes_its_colors(name, parser, monkeypatch):
    monkeypatch.setenv("COLUMNS", "100")
    text = parser.format_help()
    assert ANSI.search(text), "no color codes: the test would prove nothing"
    left_open = [line for line in text.split("\n") if open_codes(line)]
    assert not left_open, "{}: {} line(s) end with a color open, e.g. {!r}".format(
        name, len(left_open), left_open[0][:80])


def test_usage_of_an_error_closes_its_colors():
    r = subprocess.run([sys.executable, "-m", "pyntacle", "keyplayer"], capture_output=True, text=True)
    assert r.returncode != 0
    assert all(not open_codes(line) for line in r.stderr.split("\n"))


def test_a_color_that_spans_lines_is_opened_again():
    from pyntacle.parser import _close_lines
    green = "\x1b[32m"
    assert _close_lines(green + "a\nb" + RESET + "\nc") == green + "a" + RESET + "\n" + green + "b" + RESET + "\nc"
