"""
Text processing for earnings press releases.

extract_hits(raw) takes the raw text of an exhibit (HTML or plain text) and returns every sentence
that contains a macro keyword, with an automatic zone:

  narrative     running text of the release
  fls           safe-harbor / forward-looking-statement and risk-factor paragraphs
  nongaap_def   paragraphs that define a non-GAAP measure (constant currency, organic growth, ...)
  label         short lines without a final full stop (headings, table captions)
  table         table rows (two or more numeric cells)

Keyword families: FX (currency, foreign exchange, exchange rates, dollar strength or weakness),
GDP, INF (inflation, deflation), MAC (general economic conditions, recession, the economy).
Change KEYWORDS to study other topics; the zones do not depend on the keywords.
"""
import html
import re

KEYWORDS = {
    "FX": re.compile(r"\bcurrenc(?:y|ies)\b|\bforeign exchange\b|\bexchange rates?\b|\bFX\b"
                     r"|\b(?:strong|weak)(?:er|ening)?\s+(?:u\.?\s?s\.?\s+)?dollar\b"
                     r"|\bdollar(?:'s|’s)?\s+(?:strength|weakness|appreciation|depreciation)\b"
                     r"|\b(?:strengthening|weakening)\s+of\s+the\s+(?:u\.?\s?s\.?\s+)?dollar\b", re.I),
    "GDP": re.compile(r"\bGDP\b|\bgross domestic product\b", re.I),
    "INF": re.compile(r"\b(?:in|de)flation(?:ary)?\b", re.I),
    "MAC": re.compile(r"\bmacro-?economic\b|\beconomic (?:conditions?|environment|climate|downturn|slowdown|recovery"
                      r"|uncertaint(?:y|ies)|weakness|growth|activity)\b|\brecession(?:ary)?\b"
                      r"|\b(?:global|world|u\.s\.|domestic) economy\b|\bthe economy\b", re.I),
}
FLS = re.compile(r"forward[- ]looking|safe harbor|private securities litigation reform act"
                 r"|actual results (?:may|could|might|to|will) differ|risks and uncertainties|undue reliance", re.I)
FLS_CONT = re.compile(r"risk|uncertaint|factor|could|may |ability to|changes in|not limited to", re.I)
NG = re.compile(r"non-gaap|constant[- ]currency|constant[- ]dollar|organic", re.I)
NGD = re.compile(r"defin|exclud|believ|useful|supplement|should not be considered|calculated|reconcil|in accordance with", re.I)
NGM = re.compile(r"non-gaap|measure", re.I)
FWD = re.compile(r"\b(expects?|expected|outlook|guidance|anticipates?|forecasts?|projected|will|going forward"
                 r"|next quarter|full[- ]year 20\d\d)\b", re.I)
QNT = re.compile(r"\$\s?\d|\d\s?%|\d(?:\.\d+)?\s*(?:percent|million|billion|basis points|bps|cents|points?)\b", re.I)
NUMCELL = re.compile(r"^[\s$(\-—–]*[\d,.]+[)%\sx]*$")
ENDT = re.compile(r"[.!?:;\"”)]$")
ABB = re.compile(r"(?:\b[A-Z]|\b(?:Inc|Corp|Co|Ltd|Mr|Ms|Mrs|Dr|Jr|Sr|vs|No|Nos|U\.S|St|Messrs))\.$")
SPLIT = re.compile(r"(?:(?<=[.!?])|(?<=[.!?][\"”)]))\s+(?=[A-Z“\"(\[])")


# ----------------------------------------------------------------------------- text processing
def to_text(raw):
    """Return (text, is_html). Block ends become newlines and table cells become tabs."""
    if not re.search(r"<(html|body|p|div|table|font)\b", raw, re.I):
        return raw, False
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
    h = re.sub(r"(?i)<(br|/p|/div|/tr|/li|/h[1-6]|/table)\b[^>]*>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " \t ", h)
    h = re.sub(r"(?s)<[^>]+>", "", h)
    return html.unescape(h), True


def is_table(line):
    cells = [c.strip() for c in line.split("\t") if c.strip()]
    return sum(bool(NUMCELL.match(c)) for c in cells) >= 2


def paragraphs(text, is_html):
    """Join hard-wrapped lines into paragraphs; keep table rows as their own lines."""
    t = text.replace(" ", " ").replace("\r", "")
    if not is_html:
        t = re.sub(r"\n[ \t]*\n", "\n\n", t)
    lines = [re.sub(r"[ ]+", " ", l).strip() for l in t.split("\n")]
    nar = [l for l in lines if 45 <= len(l) <= 95 and not is_table(l)]
    hard = (not is_html) or (len(nar) > 20 and sum(not ENDT.search(l) for l in nar) / len(nar) > 0.35)
    out, cur = [], ""
    for l in lines:
        if not l.replace("\t", "").strip():
            if cur:
                out.append(cur)
            cur = ""
            continue
        if is_table(l):
            if cur:
                out.append(cur)
            cur = ""
            out.append(l)
            continue
        if cur and not ENDT.search(cur) and (re.match(r"[a-z(]", l) or (hard and len(cur) >= 45)):
            cur += " " + l
        else:
            if cur:
                out.append(cur)
            cur = l
    if cur:
        out.append(cur)
    return out


def sentences(par):
    out = []
    for piece in SPLIT.split(par):
        if out and ABB.search(out[-1]):
            out[-1] += " " + piece
        else:
            out.append(piece)
    return out


def extract_hits(raw):
    """Return (hits, n_words, n_sentences). Each hit is a dict with the full sentence text."""
    text, is_html = to_text(raw)
    hits, words, si, fls_mode = [], 0, 0, 0
    for p in paragraphs(text, is_html):
        tab = is_table(p)
        clean = re.sub(r"\s*\t\s*", " ", p).strip()
        words += len(clean.split())
        zone = "narrative"
        if tab:
            zone = "table"
        elif FLS.search(clean):
            zone, fls_mode = "fls", 4
        elif fls_mode > 0 and FLS_CONT.search(clean):
            zone, fls_mode = "fls", 4
        else:
            fls_mode = max(0, fls_mode - 1)
            if NG.search(clean) and NGD.search(clean) and NGM.search(clean):
                zone = "nongaap_def"
        if zone == "narrative" and len(clean.split()) <= 10 and not re.search(r"[.!?]$", clean):
            zone = "label"
        sents = [clean] if tab else sentences(clean)
        for k, s in enumerate(sents):
            si += 1
            cats = [c for c, rx in KEYWORDS.items() if rx.search(s)]
            if not cats:
                continue
            hits.append({"sentence_no": si, "zone": zone, "keywords": "+".join(cats),
                         "forward_looking_auto": int(bool(FWD.search(s))), "number_auto": int(bool(QNT.search(s))),
                         "previous_sentence": sents[k - 1] if k > 0 else "", "sentence": s})
    return hits, words, si
