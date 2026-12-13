# earnings-release-passages

Pull the sentences about currency, inflation, GDP and the economy out of earnings press releases on SEC EDGAR, word for word, ready for hand coding.

Text studies of earnings press releases need the exact sentence, where in the release it sits and a link back to the source. This script reads the press release attached to an 8-K (Exhibit 99) and writes one row per sentence that mentions a macro factor.

## What it does

1. Opens the filing index and takes the first Exhibit 99 text documents (two by default).
2. Turns HTML or plain text into paragraphs. Hard-wrapped lines are joined, table rows are kept apart.
3. Splits paragraphs into sentences without breaking after initials and abbreviations.
4. Keeps every sentence that matches a keyword family and assigns a zone.

| Keyword family | Examples |
|---|---|
| `FX` | currency, foreign exchange, exchange rates, stronger dollar |
| `GDP` | GDP, gross domestic product |
| `INF` | inflation, deflationary |
| `MAC` | economic conditions, recession, the economy, macroeconomic |

| Zone | Meaning |
|---|---|
| `narrative` | running text of the release |
| `fls` | safe-harbor and risk-factor paragraphs |
| `nongaap_def` | paragraphs that define a non-GAAP measure, such as constant currency |
| `label` | headings and table captions |
| `table` | table rows |

The zone matters because most keyword matches are boilerplate. A sentence in the running text is a candidate explanation of results; a sentence in the safe harbor is not.

## Use

```bash
python extract_passages.py --input links.csv \
    --user-agent "Your Name your.email@university.edu"
```

The input is a CSV with a column `url` that holds the filing index URL. The output of [edgar-8k-earnings-linker](https://github.com/aalemoro/edgar-8k-earnings-linker) works as it is.

Two files come out:

- `passages.csv`: one row per sentence, with the sentence, the sentence before it, the keyword families, the zone, two automatic flags (forward-looking wording, contains a figure) and the exhibit URL;
- `announcements.csv`: one row per filing, with the exhibits read, the word count and a yes/no per keyword family, anywhere and in running text.

The SEC asks automated clients to identify themselves with a name and an email address and to stay under 10 requests per second. All threads share one limiter. Exhibits are not stored, only the passages.

Python 3.9 or newer, standard library only.

## Tests

```bash
python extract_passages.py --selftest      # or: pytest
```

## Limits

- The zones are rules, not a classifier. They separate boilerplate from running text well, but whether a sentence explains a result still has to be read.
- A sentence that ends in "Corp." or "Inc." is merged with the next one.
- Exhibits filed only as PDF or images are not read.
- To study other topics, change `KEYWORDS` in `passages.py`.

## License

MIT
