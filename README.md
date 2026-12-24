# Website Auditor

**A Python CLI for reproducible, source-based website quality reviews.**

Website Auditor inspects one public HTML document and the default `robots.txt` and `sitemap.xml` paths. It returns structured evidence, clearly labelled observations and review heuristics, actionable recommendations, and a self-contained HTML report. It deliberately does **not** crawl the site, run a vulnerability scan, claim full accessibility compliance or produce Lighthouse performance scores.

> Portfolio project for İlayda Çelik. The initial implementation and tests were prepared with AI assistance as a learning and portfolio project; review, understand and adapt the code before representing contributions in an interview. The included Atlas Demo Studio fixture is fictional. No private employer data, real company source code or unauthorized credentials are included.

## Quick start

Requires **Python 3.10+**. No third-party Python runtime dependencies are required.

1. Clone this repository (or extract the downloaded ZIP) and open a terminal in the folder containing `pyproject.toml`.
2. Check Python and run the completely offline example:

```bash
python --version
python -m website_auditor --fixture-dir fixtures/demo --output demo-output
```

On Windows, use `py -3` instead of `python` if the latter is unavailable. On macOS/Linux, `python3` generally works as well. The command writes `audit.json`, `audit.md`, and `audit.html`. Open `demo-output/audit.html` in a browser; it loads local CSS only and does not contact the internet.

### Audit an authorized public webpage

```bash
python -m website_auditor https://www.example.com/ --output audit-output
```

Use a site you own, have permission to assess, or may legitimately inspect under its public usage rules. This command performs a small number of HTTP GET requests. It may time out, report an inaccessible response or refuse a destination. Do not evade access restrictions. `--timeout 10` sets the connection/read timeout; accepted range is 1–20 seconds. DNS resolution is managed by the operating system and may take longer. No scraping of linked sites occurs.

Optional local install into a virtual environment:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e .
website-auditor --help
```

The package installation step may need setuptools from the Python package index; it is not needed to run directly from source. `python -m website_auditor --help` shows the complete CLI. The CLI writes only the three named reports in the selected output directory and overwrites them on another run.

## What it checks

| Area | Evidence / interpretation |
|---|---|
| HTTP fetch | Final checked URL, HTTP status, MIME type, bounded response length, elapsed time and followed redirect count. Failure/blocked/skipped is a test outcome, not a website defect. |
| Headings | Source counts for H1–H6; multiple/missing H1 and level jumps are review heuristics, not automatic SEO penalties. |
| Images | Count of `img` elements, missing vs empty `alt`; known placeholder image candidates. Empty alt can be correct for decorative images. |
| Metadata | Title and description presence, canonical references, hreflang alternate count; canonical absence is not always a defect. |
| Navigation | Empty/placeholder anchor targets; not a broken-link crawl. JavaScript behavior is not evaluated. |
| Locale | HTML `lang` basic pattern, other lang/hreflang counts, fixed sample-text and limited Turkish/English phrase heuristics. This is not a language detection model. |
| Crawl files | Default robots.txt plaintext/HTML signal and directive counts; sitemap.xml lightweight XML-root and location format checks. Neither file is mandatory; alternatives may exist. |

The output separates `observation` (something directly counted or observed) from `heuristic` (a pattern requiring manual review). Priority tags are `medium`, `low`, and `info`, not severity of a verified security vulnerability or guaranteed business impact. Reports intentionally do not show a fabricated quality score, page content, arbitrary URLs from the page, personal information, or private data. The user-supplied public page URL appears in the report, so avoid URLs with sensitive path segments; queries, credentials and fragments are rejected.

## Example offline result

The supplied fixture intentionally includes two H1 elements, a heading-level jump, one image with missing alternative text, another decorative image with empty alternative text, missing meta description and canonical, a placeholder link/image, a few predefined English sample phrases within a declared Turkish page, HTML markup masquerading as robots.txt, and a relative sitemap location.

The included demo produced 12 findings (5 medium, 6 low, 1 info). The status codes and MIME values in this mode are **synthetic fixture values**, not measured HTTP responses; no timing is measured. See [JSON](demo-output/audit.json), [Markdown](demo-output/audit.md), and [HTML](demo-output/audit.html).

## Architecture

```text
CLI (__main__.py)
     │
     ├── audit.py          coordinate at most three resource checks
     ├── fetch.py          public destination validation + bounded GET client / offline fixture
     ├── analysis.py       HTMLParser + limited robots/XML structural rules
     └── report.py         escaped HTML + Markdown + JSON outputs
```

- `fetch.py` uses the Python standard library (`http.client`, `ssl`, `socket`, `ipaddress`) instead of a large dependency chain. It validates schemes and every resolved address, rejects non-public networks and transition addresses, and pins a checked numeric address before dialing while preserving the hostname for HTTPS certificate verification and SNI. It limits redirects to three per resource and same hostname or `www`/apex alias; never follows arbitrary external redirects or HTTPS downgrades. Only default HTTP(S) ports are allowed. It sends no authentication or cookie headers, requests uncompressed content, and bounds inspection to 2 MiB per response. It never reuses an HTTP connection or fetches a URL found in an anchor, image or sitemap. IPv4/IPv6 destination filtering is defense-in-depth, not a guarantee suitable for exposing this CLI as a multi-tenant web service.
- `analysis.py` parses static source. Its rule outputs use stable finding IDs, evidence summaries, recommendations, priorities and types rather than free-form judgments. XML with DTD/entity declarations or embedded NUL bytes is not parsed; this is a lightweight sitemap check, not schema validation.
- `audit.py` preserves a clear request record and separates skipped tests. If the page is unavailable, later network requests are skipped. After a 403/429 on robots.txt, the sitemap request is skipped. No retries are performed automatically.
- `report.py` converts the same report dictionary into JSON (automation), Markdown (plain review) and responsive, print-friendly HTML (human-readable). All external strings rendered as HTML are escaped. No JavaScript, web fonts, external assets or analytics are embedded.

## Tests and verification

```bash
python -m unittest discover -s tests -v
```

The initial release was verified with Python 3.12.16: **27 tests passed**, including the CLI invoked as a real subprocess, offline file analysis, destination rejection (localhost/private ranges, credentials, query strings, redirect policy), mocked public-IP pinning, redirect/response limits, no link crawling, XML safety, no network in fixture mode, and report escaping. The included `.github/workflows/tests.yml` defines an optional GitHub Actions matrix for Python 3.10, 3.12 and 3.13. The workflow is included for GitHub Actions; see the repository's Actions tab for run results. Live network behavior was not independently integration-tested during this release; unit tests mock HTTP/network paths and the runnable demo is offline. The CLI's request elapsed metric is not a performance benchmark.

### Exit codes

- `0`: main page inspected; findings may still exist.
- `1`: reports written, but main page not inspected.
- `2`: invalid arguments, rejected URL or file/output failure.

## Limitations and next steps

The tool reads the initial source, not the rendered JavaScript DOM, and does not evaluate responsive layout, keyboard navigation, color contrast or actual link interactions. It does not treat multiple H1s as penalties or absence of robots/sitemap files as automatically wrong. Sitemap locations and redirects use narrow, intentionally conservative checks. DNS/connection limitations, TLS errors, a 403, or rate-limiting may prevent an audit; never claim that a blocked test demonstrates a defect.

Potential next steps: strict canonical URL format validation, opt-in comparisons between two authorized URLs, fixture-based rules for more locales, machine-readable rule configuration and snapshot regression tests. Add optional browser/Lighthouse checks only with permission, independently run tools and evidence, and clear distinction between observations and estimates.

For an explanatory Turkish guide, see [QUICKSTART_TR.md](QUICKSTART_TR.md). This portfolio project is intended for hands-on learning and extension.
