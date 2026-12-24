# Website quality audit

**Target:** https://demo.example/
**Mode:** offline fixture (fictional; no HTTP requests)  
**Generated:** 2026-12-24T15:29:48+00:00 UTC

URL paths redacted by default; review hostnames and findings before sharing.

## Executive summary

Medium priority: 5 · Low: 6 · Info: 1
Observations: 5 · Heuristics: 7

A priority indicates a suggested review order, not verified business impact or a ranking penalty.

## Fetch evidence

Fixture status codes and MIME types are synthetic and timing was not measured. No HTTP was performed.

| Resource | HTTP | Content type | Bytes | Elapsed ms | Notes |
|---|---:|---|---:|---:|---|
| page | 200 | text/html | 663 | not measured | — |
| robots | 200 | text/plain | 158 | not measured | — |
| sitemap | 200 | application/xml | 217 | not measured | — |

- page: https://demo.example/ (redirects: 0)

- robots: https://demo.example/robots.txt (redirects: 0)

- sitemap: https://demo.example/sitemap.xml (redirects: 0)

## Findings

### No non-empty meta description found
**MEDIUM · observation · META\_DESCRIPTION\_MISSING**
- Evidence: 0 description element(s); zero non-empty values.
- Next step: Write a useful page-specific description; search engines may choose different snippets.

### Heading-level jumps found
**MEDIUM · heuristic · HEADING\_LEVEL\_JUMP**
- Evidence: 1 forward level jump(s) in source sequence.
- Next step: Audit section structure and screen-reader navigation; verify the rendered page manually.

### Images without alt attributes
**MEDIUM · observation · IMG\_ALT\_MISSING**
- Evidence: 1 of 3 img elements have no alt attribute.
- Next step: Supply descriptive alt for informative images; use alt=&quot;&quot; for genuinely decorative images.

### robots.txt returned HTML-like content
**MEDIUM · observation · ROBOTS\_HTML**
- Evidence: HTTP/status 200; Content-Type: text/plain; HTML type or HTML markup found.
- Next step: Serve crawler rules as plain text at /robots.txt if intended.

### Sitemap location records need review
**MEDIUM · heuristic · SITEMAP\_LOC**
- Evidence: 2 loc elements, 1 absolute HTTP(S) locations.
- Next step: Validate sitemap namespace and URLs; child sitemaps and URLs were not fetched.

### No non-empty canonical reference found
**LOW · observation · CANONICAL\_MISSING**
- Evidence: 0 canonical link(s).
- Next step: Consider a canonical when duplicate variants exist; absence does not itself prove an indexing problem.

### Review H1 structure
**LOW · heuristic · HEADING\_H1\_COUNT**
- Evidence: 2 H1 elements in response HTML; visibility and JS-generated DOM not evaluated.
- Next step: Use headings that describe page structure; multiple H1s do not automatically cause a ranking penalty.

### Possible placeholder images
**LOW · heuristic · IMG\_PLACEHOLDER**
- Evidence: 1 src value(s) matched known placeholder hosts or filenames.
- Next step: Check whether these appear in the intended user experience; replace draft assets when appropriate.

### Possible placeholder links
**LOW · heuristic · LINK\_PLACEHOLDER**
- Evidence: 1 of 2 anchor elements have empty or placeholder href values.
- Next step: Manually verify intended behaviors and use buttons for actions; no outbound links were fetched.

### Possible sample interface text
**LOW · heuristic · SAMPLE\_TEXT**
- Evidence: Matched predefined markers: lorem ipsum, search item.
- Next step: Verify the context; sample wording may be intentionally present.

### Possible mixed-language interface phrases
**LOW · heuristic · MIXED\_LANGUAGE**
- Evidence: tr page language; matched predefined terms: read more, search item.
- Next step: Check language-specific controls and lang attributes. This is a limited phrase heuristic, not a language detector.

### Empty alt attributes
**INFO · observation · IMG\_ALT\_EMPTY**
- Evidence: 1 img elements have alt=&quot;&quot;. This may be correct for decorative images.
- Next step: Review context manually; do not indiscriminately replace empty alt text.

## Measured source counts

### Page

- headings: h1: 2, h2: 0, h3: 1, h4: 0, h5: 0, h6: 0
- heading level jumps: 1
- images: 3
- missing alt: 1
- empty alt: 1
- placeholder image candidates: 1
- links: 2
- placeholder link candidates: 1
- title elements: 1
- title nonempty: yes
- meta description elements: 0
- meta description nonempty: 0
- canonical elements: 0
- canonical nonempty: 0
- hreflang alternate elements: 0
- html lang present: yes
- html lang format valid: yes
- other lang attributes: 0
- sample marker candidates: lorem ipsum, search item
- mixed language candidates: read more, search item

### Robots

- available: yes
- user agent records: 0
- allow disallow records: 0
- sitemap records: 0

### Sitemap

- available: yes
- xml root: urlset
- loc elements: 2
- absolute http locations: 1

## Scope and limitations

- Only the supplied page and the default /robots.txt and /sitemap.xml paths are inspected; no site crawl.
- HTML is static response source, not the rendered DOM; JavaScript, CSS visibility and interaction behavior are not tested.
- No vulnerability testing, authentication, credentials, Lighthouse scores, full accessibility or WCAG conformance claims.
- Links and sitemap locations are counted but never followed; heuristics require manual confirmation.
- Sitemap checking is a lightweight XML structure check rather than complete schema validation.
- Fetch elapsed time is a single request observation, not equivalent to Core Web Vitals or real-user performance.
- A failed, blocked, skipped or missing response is not proof of a website defect.
