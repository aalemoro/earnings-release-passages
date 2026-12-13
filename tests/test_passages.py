"""Offline tests of the text processing. Run with pytest, or: python tests/test_passages.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import passages as px                                    # noqa: E402
from extract_passages import exhibits_in_index           # noqa: E402

RELEASE = """<html><body><p>ACME REPORTS THIRD QUARTER RESULTS</p>
<p>Net sales were $100.0 million, down 3% from the prior year. Foreign exchange unfavorably impacted sales by 5%, said John A. Smith, Chief Executive Officer. Excluding currency, sales rose 2%.</p>
<p>Revenue for the quarter was up 3% from the prior-year quarter including the negative<br>impact from foreign exchange.</p>
<table><tr><td>Effect of exchange rate changes on cash</td><td>(12)</td><td>5</td></tr></table>
<p>Effect of exchange rate changes on cash</p>
<p>This release contains forward-looking statements. Actual results may differ.</p>
<p>These risks include changes in currency exchange rates and general economic conditions.</p>
<p>We define organic growth, a non-GAAP measure, as growth excluding the impact of foreign currency.</p></body></html>"""


def test_zones_and_keywords():
    hits, words, n = px.extract_hits(RELEASE)
    assert [(h["zone"], h["keywords"]) for h in hits] == [
        ("narrative", "FX"), ("narrative", "FX"), ("narrative", "FX"), ("table", "FX"), ("label", "FX"),
        ("fls", "FX+MAC"), ("nongaap_def", "FX")]


def test_no_split_after_an_initial():
    hits, _, _ = px.extract_hits(RELEASE)
    assert hits[0]["sentence"].endswith("John A. Smith, Chief Executive Officer.")


def test_hard_line_break_is_joined():
    hits, _, _ = px.extract_hits(RELEASE)
    assert hits[2]["sentence"].endswith("negative impact from foreign exchange.")


def test_flags_and_previous_sentence():
    hits, _, _ = px.extract_hits(RELEASE)
    assert hits[0]["number_auto"] == 1 and hits[0]["forward_looking_auto"] == 0
    assert hits[0]["previous_sentence"].startswith("Net sales were $100.0 million")


def test_plain_text_release():
    plain = ("Sales rose 4% as the weaker U.S. dollar added\n$3 million to revenue. Inflation in input\n"
             "costs was offset by pricing.\n\nGDP growth slowed.")
    hits, _, _ = px.extract_hits(plain)
    assert [h["keywords"] for h in hits] == ["FX", "INF", "GDP"]


def test_filing_index_parsing():
    page = """<table><tr><th>Seq</th><th>Description</th><th>Document</th><th>Type</th><th>Size</th></tr>
    <tr><td>1</td><td>8-K</td><td><a href="/ix?doc=/Archives/edgar/data/1/a/form8k.htm">form8k.htm</a></td><td>8-K</td><td>1</td></tr>
    <tr><td>2</td><td>PRESS RELEASE</td><td><a href="/Archives/edgar/data/1/a/ex991.htm">ex991.htm</a></td><td>EX-99.1</td><td>1</td></tr>
    <tr><td>3</td><td>SLIDES</td><td><a href="/Archives/edgar/data/1/a/ex992.pdf">ex992.pdf</a></td><td>EX-99.2</td><td>1</td></tr>
    <tr><td>4</td><td>GRAPHIC</td><td><a href="/Archives/edgar/data/1/a/logo.jpg">logo.jpg</a></td><td>GRAPHIC</td><td>1</td></tr></table>"""
    assert exhibits_in_index(page) == [("EX-99.1", "/Archives/edgar/data/1/a/ex991.htm")]


def run_all():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
    print(len(tests), "tests passed")


if __name__ == "__main__":
    run_all()
