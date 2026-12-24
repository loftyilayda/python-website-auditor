"""Orchestrate a deliberately bounded audit and preserve evidence provenance."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from . import __version__
from .analysis import check_page, check_robots, check_sitemap
from .fetch import fetch, fixture_responses, normalize_url, redact_url_path, Response

LIMITATIONS = [
    'Only the supplied page and the default /robots.txt and /sitemap.xml paths are inspected; no site crawl.',
    'HTML is static response source, not the rendered DOM; JavaScript, CSS visibility and interaction behavior are not tested.',
    'No vulnerability testing, authentication, credentials, Lighthouse scores, full accessibility or WCAG conformance claims.',
    'Links and sitemap locations are counted but never followed; heuristics require manual confirmation.',
    'Sitemap checking is a lightweight XML structure check rather than complete schema validation.',
    'Fetch elapsed time is a single request observation, not equivalent to Core Web Vitals or real-user performance.',
    'A failed, blocked, skipped or missing response is not proof of a website defect.',
]


def _origin_paths(url: str) -> tuple[str,str]:
    p=urlsplit(url)
    return (urlunsplit((p.scheme,p.netloc,'/robots.txt','','')),
            urlunsplit((p.scheme,p.netloc,'/sitemap.xml','','')))


def run_audit(url: str | None = None, fixture_dir: Path | None = None, timeout: float = 10.0,
              include_url_paths: bool = False) -> dict:
    if (url is None) == (fixture_dir is None):
        raise ValueError('Choose exactly one public URL or offline fixture directory.')
    if fixture_dir is not None:
        mode='offline fixture (fictional; no HTTP requests)'
        target='https://demo.example/'
        responses=fixture_responses(fixture_dir)
    else:
        mode='live HTTP(S) source'
        target=normalize_url(url)
        page=fetch(target,timeout)
        robots_url,sitemap_url=_origin_paths(page.url if page.ok else target)
        if not page.ok:
            responses={'page':page,
                       'robots':Response(robots_url,None,error='Skipped because page was not available.'),
                       'sitemap':Response(sitemap_url,None,error='Skipped because page was not available.')}
        else:
            robots=fetch(robots_url,timeout)
            sitemap=(Response(sitemap_url,None,error='Skipped after access refusal or rate limit.')
                     if robots.status in {403,429} else fetch(sitemap_url,timeout))
            responses={'page':page,'robots':robots,'sitemap':sitemap}
    pages,fp=check_page(responses['page']); robots,fr=check_robots(responses['robots']); sitemap,fs=check_sitemap(responses['sitemap'])
    findings=fp+fr+fs
    return {'schema_version':1,'tool_version':__version__,
            'generated_at':datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'target':target if include_url_paths else redact_url_path(target),
            'url_paths_in_report':include_url_paths,'mode':mode,'page_inspected':bool(pages),
            'requests':{k:v.evidence(include_url_paths) for k,v in responses.items()},
            'metrics':{'page':pages,'robots':robots,'sitemap':sitemap},
            'summary':{**{v:sum(x['severity']==v for x in findings) for v in ('medium','low','info')},
                       'observations':sum(x['kind']=='observation' for x in findings),
                       'heuristics':sum(x['kind']=='heuristic' for x in findings)},
            'findings':findings,'limitations':LIMITATIONS}
