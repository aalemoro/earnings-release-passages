#!/usr/bin/env python3
"""
Extract macro-keyword passages from earnings press releases on SEC EDGAR.

For every filing in an input CSV the script opens the filing index, reads the first Exhibit 99
documents (the press release of an 8-K with item 2.02) and writes every sentence that mentions
currency, GDP, inflation or general economic conditions, word for word, with the sentence before
it, an automatic zone and the URL of the exhibit.

Usage
  python extract_passages.py --input links.csv --user-agent "Your Name your.email@university.edu"
  python extract_passages.py --selftest       # text processing only, no network

Input   CSV with a column url holding the filing index URL
        (https://www.sec.gov/Archives/edgar/data/<cik>/<accession without dashes>/<accession>-index.htm).
        Rows with an empty url are skipped. Other columns are copied to announcements.csv.
Output  announcements.csv  one row per filing: exhibits read, words, passages, yes/no per keyword family
        passages.csv       one row per sentence with a keyword (column row = input row number)

Notes
  * The SEC asks automated clients to identify themselves in the User-Agent (name and email) and
    to stay under 10 requests per second. All threads share one limiter (about 7.5 requests a second).
  * Exhibits are not stored; only the passages are.
  * Only the Python standard library is used (Python 3.9 or newer).
"""
import argparse, concurrent.futures as cf, csv, os, re, sys, threading, time, urllib.error, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # find passages.py wherever the script is run from
import passages as px                                               # noqa: E402

BASE = "https://www.sec.gov"
FAMILIES = list(px.KEYWORDS)
PASSAGE_COLS = ["row", "exhibit", "sentence_no", "keywords", "zone", "forward_looking_auto", "number_auto",
                "sentence", "previous_sentence", "exhibit_url"]


class Edgar:
    """Polite client shared by all threads: declared User-Agent, one global pause, retries."""

    def __init__(self, user_agent, pause=0.13):
        self.ua, self.pause, self.last, self.requests, self.failed = user_agent, pause, 0.0, 0, []
        self.lock = threading.Lock()

    def get(self, url):
        for attempt in range(5):
            with self.lock:
                wait = self.last + self.pause - time.time()
                if wait > 0:
                    time.sleep(wait)
                self.last = time.time()
                self.requests += 1
            try:
                req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity"})
                return urllib.request.urlopen(req, timeout=120).read()
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return None
                time.sleep(15 if e.code in (403, 429) else 3 * (attempt + 1))
            except Exception:
                time.sleep(3 * (attempt + 1))
        self.failed.append(url)
        return None


def exhibits_in_index(page):
    """(type, href) of the Exhibit 99 text documents listed in a filing index page, in filing order."""
    out = []
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)
        if len(cells) < 4:
            continue
        typ = re.sub(r"<[^>]+>", "", cells[3]).strip()
        m = re.search(r'href="([^"]+)"', cells[2])
        if m and re.match(r"EX-99", typ, re.I) and re.search(r"\.(htm|html|txt)$", m.group(1), re.I):
            out.append((typ, m.group(1).replace("/ix?doc=", "")))
    return out


def read_filing(ed, row, index_url, max_exhibits=2):
    """Return (summary dict, list of passage dicts) for one filing."""
    res = {"row": row, "n_ex99": "", "status": "ok", "exhibits": [], "words": 0}
    hits_all = []
    try:
        b = ed.get(index_url)
        if b is None:
            res["status"] = "filing index not retrieved"
            return res, hits_all
        exs = exhibits_in_index(b.decode("utf-8", "replace"))
        res["n_ex99"] = len(exs)
        if not exs:
            res["status"] = "no Exhibit 99 text document"
        for typ, href in exs[:max_exhibits]:
            b = ed.get(BASE + href)
            if b is None:
                res["status"] = "exhibit not retrieved"
                continue
            try:
                raw = b.decode("utf-8")
            except UnicodeDecodeError:
                raw = b.decode("latin-1")
            hits, words, _ = px.extract_hits(raw)
            res["exhibits"].append((typ, BASE + href))
            res["words"] += words
            for h in hits:
                hits_all.append({"row": row, "exhibit": typ, "exhibit_url": BASE + href, **h})
    except Exception as e:                                   # one bad document must not stop the run
        res["status"] = "error: " + str(e)[:100]
    return res, hits_all


def run(args):
    if not args.user_agent or "@" not in args.user_agent:
        sys.exit('--user-agent "Your Name your.email@university.edu" is required (the SEC asks for it)')
    with open(args.input, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows or "url" not in rows[0]:
        sys.exit("the input needs a column url with the filing index URL")
    todo = [(i, r["url"].strip()) for i, r in enumerate(rows, 1) if r["url"].strip()]
    if args.limit:
        todo = todo[:args.limit]
    ed, results, passages, t0 = Edgar(args.user_agent), {}, [], time.time()
    with cf.ThreadPoolExecutor(args.threads) as ex:
        jobs = ex.map(lambda t: read_filing(ed, t[0], t[1], args.max_exhibits), todo)
        for n, (res, hits) in enumerate(jobs, 1):
            results[res["row"]] = res
            passages += hits
            if n % 250 == 0:
                print(n, "filings |", len(passages), "passages |", ed.requests, "requests |",
                      round(time.time() - t0), "s", file=sys.stderr, flush=True)
    passages.sort(key=lambda h: (h["row"], h["exhibit"], h["sentence_no"]))
    with open(args.out_passages, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=PASSAGE_COLS)
        w.writeheader()
        w.writerows(passages)
    extra = (["n_ex99", "exhibits_read", "exhibit_1_url", "exhibit_2_url", "words", "n_passages"]
             + [f"{k}_{s}" for k in FAMILIES for s in ("anywhere", "running_text")] + ["status"])
    with open(args.out_announcements, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["row"] + list(rows[0].keys()) + extra)
        w.writeheader()
        for i, _ in todo:
            res, mine = results[i], [h for h in passages if h["row"] == i]
            urls = [u for _, u in res["exhibits"]] + ["", ""]
            rec = {"row": i, **rows[i - 1], "n_ex99": res["n_ex99"], "exhibits_read": "; ".join(t for t, _ in res["exhibits"]),
                   "exhibit_1_url": urls[0], "exhibit_2_url": urls[1], "words": res["words"], "n_passages": len(mine),
                   "status": res["status"]}
            for k in FAMILIES:
                fam = [h for h in mine if k in h["keywords"].split("+")]
                rec[f"{k}_anywhere"] = "Yes" if fam else "No"
                rec[f"{k}_running_text"] = "Yes" if any(h["zone"] == "narrative" for h in fam) else "No"
            w.writerow(rec)
    print(len(todo), "filings read,", len(passages), "passages,", ed.requests, "requests,", len(ed.failed), "failed URLs")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--input", help="CSV with a column url (filing index URL)")
    ap.add_argument("--user-agent", help='your name and email, as the SEC asks: "Name email@university.edu"')
    ap.add_argument("--out-passages", default="passages.csv")
    ap.add_argument("--out-announcements", default="announcements.csv")
    ap.add_argument("--max-exhibits", type=int, default=2, help="Exhibit 99 documents read per filing (default 2)")
    ap.add_argument("--threads", type=int, default=6)
    ap.add_argument("--limit", type=int, help="first N filings only")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests"))
        import test_passages
        test_passages.run_all()
    elif not a.input:
        ap.error("--input is required")
    else:
        run(a)
