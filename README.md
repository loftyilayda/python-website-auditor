# Website Auditor

**A Python CLI for reproducible, source-based website quality reviews.**

Website Auditor inspects one public HTML document and the default `robots.txt` and `sitemap.xml` paths. It returns structured evidence, clearly labelled observations and review heuristics, actionable recommendations, and a self-contained HTML report. It deliberately does **not** crawl the site, run a vulnerability scan, claim full accessibility compliance or produce Lighthouse performance scores.

> Portfolio project for İlayda Çelik. The initial implementation and tests were prepared with AI assistance as a learning and portfolio project; review, understand and adapt the code before representing contributions in an interview. The included Atlas Demo Studio fixture is fictional. No private employer data, real company source code or unauthorized credentials are included.

## Quick start

Requires **Python 3.10+**. No third-party Python runtime dependencies are required.

1. Extract the downloaded ZIP and open a terminal in `website-auditor/` (the folder containing `pyproject.toml`).
2. Check Python and run the completely offline example:

```bash
python --version
python -m website_auditor --fixture-dir fixtures/demo --output my-demo-output
```

On Windows, use `py -3` instead of `python` if the latter is unavailable. On macOS/Linux, `python3` generally works as well. The command writes `audit.json`, `audit.md`, and `audit.html`. Open `my-demo-output/audit.html` in a browser; it loads local CSS only and does not contact the internet.

### Audit an authorized public webpage

```bash
python -m website_auditor https://www.example.com/ --output audit-output
```

Use a site you own, have permission to assess, or may legitimately inspect under its public usage rules. This command performs a small number of HTTP GET requests. It may time out, report an inaccessible response or refuse a destination. Do not evade access restrictions. `--timeout 10` sets the connection/read timeout; accepted range is 1–20 seconds. The CLI runs inspection in a dedicated subprocess with a hard overall worker deadline (including DNS, TLS, headers, redirects, body reads and parsing): default 60 seconds, configurable with --overall-timeout 5–120. A timeout aborts the audit without writing reports and is not evidence of a defect in the site. Direct Python run_audit() calls do not have the subprocess guarantee. No scraping of linked sites occurs.

Optional local install into a virtual environment:

```bash
python -m venv .venv
# Windows PowerShell
.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -e .
website-auditor --help
```

The package installation step may need setuptools from the Python package index; it is not needed to run directly from source. `python -m website_auditor --help` shows the complete CLI. The CLI stages all three reports in a private temporary location, then publishes them individually. It refuses existing report filenames unless --overwrite is explicitly supplied; symlink/junction/non-regular report targets and symlinked output directory components are rejected. Use an output directory that you own, not shared or writable by other users. Reports are mode 0600 on POSIX; Windows access follows the private directory’s ACL. Ordinary commit failures roll back prior files; if rollback itself fails, retained .audit-stage-* directories contain backups to recover manually. An abrupt OS crash can still produce an inconsistent three-file set. Local trusted output filesystems must support hardlinks and atomic replacement; use a real non-symlink path, not a synced or network folder that does not support these operations. This is not an API for arbitrary client file paths.

## What it checks

| Area | Evidence / interpretation |
|---|---|
| HTTP fetch | Final checked origin and redacted path, HTTP status, MIME type, bounded response length, elapsed time and followed redirect count. Failure/blocked/skipped is a test outcome, not a website defect. |
| Headings | Source counts for H1–H6; multiple/missing H1 and level jumps are review heuristics, not automatic SEO penalties. |
| Images | Count of `img` elements, missing vs empty `alt`; known placeholder image candidates. Empty alt can be correct for decorative images. |
| Metadata | Title and description presence, canonical references, hreflang alternate count; canonical absence is not always a defect. |
| Navigation | Empty/placeholder anchor targets; not a broken-link crawl. JavaScript behavior is not evaluated. |
| Locale | HTML `lang` basic pattern, other lang/hreflang counts, fixed sample-text and limited Turkish/English phrase heuristics. This is not a language detection model. |
| Crawl files | Default robots.txt plaintext/HTML signal and directive counts; sitemap.xml lightweight XML-root and location format checks. Neither file is mandatory; alternatives may exist. |

The output separates `observation` (something directly counted or observed) from `heuristic` (a pattern requiring manual review). Priority tags are `medium`, `low`, and `info`, not severity of a verified security vulnerability or guaranteed business impact. Reports intentionally do not show a fabricated quality score, page content, arbitrary URLs from the page, personal information, or private data. Reports retain the origin and standard /robots.txt or /sitemap.xml names but redact other target and redirected URL paths by default. Custom remote Content-Type parameters and uncommon subtypes are omitted from reports. --include-url-paths opts in to private-path evidence; do not share those reports without review. Queries, credentials and fragments are rejected. Hostnames, timestamps and findings can still be sensitive; always review before sharing.

## Example offline result

The supplied fixture intentionally includes two H1 elements, a heading-level jump, one image with missing alternative text, another decorative image with empty alternative text, missing meta description and canonical, a placeholder link/image, a few predefined English sample phrases within a declared Turkish page, HTML markup masquerading as robots.txt, and a relative sitemap location.

The included demo produced 12 findings (5 medium, 6 low, 1 info). The status codes and MIME values in this mode are **synthetic fixture values**, not measured HTTP responses; no timing is measured. See [JSON](demo-output/audit.json), [Markdown](demo-output/audit.md), and [HTML](demo-output/audit.html).

## Architecture

```text
CLI (__main__.py)
     │
     ├── _worker.py        isolated CLI audit worker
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

The initial release was verified with Python 3.12.16: **27 tests passed**, including the CLI invoked as a real subprocess, offline file analysis, destination rejection (localhost/private ranges, credentials, query strings, redirect policy), mocked public-IP pinning, redirect/response limits, no link crawling, XML safety, no network in fixture mode, and report escaping. The included `.github/workflows/tests.yml` defines an optional GitHub Actions matrix for Python 3.10, 3.12 and 3.13. The workflow is included for GitHub Actions; see the repository Actions tab for verified run results. Live network behavior was not independently integration-tested during this release; unit tests mock HTTP/network paths and the runnable demo is offline. The CLI's request elapsed metric is not a performance benchmark.

### Exit codes

- `0`: main page inspected; findings may still exist.
- `1`: reports written, but main page not inspected.
- `2`: invalid arguments, rejected URL, worker deadline or file/output failure.

## Hardened inspection limits and deployment boundary

HTML parsing is capped at 256 nested elements, 40,000 start/end/data events and 128 attributes per start tag. XML is capped at 256 levels and 50,000 element nodes. A limit hit is an informational incomplete inspection, not a confirmed defect. The CLI worker deadline provides an independent stop for blocked I/O and parser processing. Regression tests cover synthetic malformed/deep input, privacy redaction, real harmless child-process timeout, symlink refusal, non-overwrite and rollback. The hardened local candidate passed 46 tests on Python 3.12 and 3.13, including 19 new regression tests. The updated hosted CI run has not yet been verified. Do not expose this CLI as a public multi-tenant service without independent deployment-level egress/network denials, resource quotas, tenant isolation, rate limits and monitoring.

## Limitations and next steps

The tool reads the initial source, not the rendered JavaScript DOM, and does not evaluate responsive layout, keyboard navigation, color contrast or actual link interactions. It does not treat multiple H1s as penalties or absence of robots/sitemap files as automatically wrong. Sitemap locations and redirects use narrow, intentionally conservative checks. DNS/connection limitations, TLS errors, a 403, or rate-limiting may prevent an audit; never claim that a blocked test demonstrates a defect.

Potential next steps: strict canonical URL format validation, opt-in comparisons between two authorized URLs, fixture-based rules for more locales, machine-readable rule configuration and snapshot regression tests. Add optional browser/Lighthouse checks only with permission, independently run tools and evidence, and clear distinction between observations and estimates.

For an explanatory Turkish guide, see [QUICKSTART_TR.md](QUICKSTART_TR.md). Review and understand changes before publishing a new portfolio release.
