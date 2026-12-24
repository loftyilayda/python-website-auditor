"""Static HTML/robots/sitemap checks. Observations are not WCAG/SEO verdicts."""
from __future__ import annotations

from collections import Counter
from io import BytesIO
from html.parser import HTMLParser
import re
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET
from .fetch import Response

LEVELS = {f'h{n}' for n in range(1, 7)}
SKIP_TEXT = {'script', 'style', 'template', 'noscript'}
VOID = {'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
SAMPLE_MARKERS = ('lorem ipsum', 'search item', 'placeholder text', 'example text', 'coming soon')
LANG_MARKERS = {'tr': ('learn more', 'read more', 'contact us', 'search item'),
                'en': ('daha fazla bilgi', 'bizimle iletişime geçin', 'en çok arananlar', 'şimdi indirin')}


MAX_HTML_DEPTH = 256
MAX_HTML_EVENTS = 40000
MAX_HTML_ATTRS = 128
MAX_XML_DEPTH = 256
MAX_XML_NODES = 50000


class AnalysisLimitError(ValueError):
    """Bounded inspection stopped; this is not a website defect."""


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.headings: list[str] = []
        self.imgs: list[dict] = []
        self.links: list[dict] = []
        self.title_count = 0
        self.title_present = False
        self.descriptions: list[str] = []
        self.canonical: list[str] = []
        self.hreflangs = 0
        self.lang = ''
        self.lang_tag_count = 0
        self.texts: list[str] = []
        self.stack: list[str] = []
        self.stack_counts = Counter()
        self.events = 0

    def _count_event(self):
        self.events += 1
        if self.events > MAX_HTML_EVENTS:
            raise AnalysisLimitError('HTML event limit reached.')

    def handle_starttag(self, tag, attrs):
        self._count_event()
        if len(attrs) > MAX_HTML_ATTRS:
            raise AnalysisLimitError('HTML attribute limit reached.')
        a = dict(attrs)
        if tag not in VOID:
            if len(self.stack) >= MAX_HTML_DEPTH:
                raise AnalysisLimitError('HTML depth limit reached.')
            self.stack.append(tag)
            self.stack_counts[tag] += 1
        if tag == 'html':
            self.lang = (a.get('lang') or '').strip()
        elif a.get('lang'):
            self.lang_tag_count += 1
        if tag in LEVELS:
            self.headings.append(tag)
        elif tag == 'title':
            self.title_count += 1
        elif tag == 'meta' and (a.get('name') or '').lower() == 'description':
            self.descriptions.append(a.get('content') or '')
        elif tag == 'link':
            rel = (a.get('rel') or '').lower().split()
            if 'canonical' in rel:
                self.canonical.append(a.get('href') or '')
            if 'alternate' in rel and a.get('hreflang'):
                self.hreflangs += 1
        elif tag == 'img':
            self.imgs.append({k: a[k] for k in ('src','alt') if k in a})
        elif tag == 'a':
            self.links.append({'href': a.get('href')})

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        # Keep counts for O(1) membership, unwind each pushed tag at most once.
        self._count_event()
        if self.stack_counts.get(tag, 0):
            while self.stack:
                top = self.stack.pop()
                self.stack_counts[top] -= 1
                if not self.stack_counts[top]:
                    del self.stack_counts[top]
                if top == tag:
                    break

    def handle_data(self, data):
        self._count_event()
        if self.stack_counts.get('title', 0) and data.strip():
            self.title_present = True
        if not any(self.stack_counts.get(tag, 0) for tag in SKIP_TEXT | {'head', 'title'}):
            self.texts.append(data)


def finding(code: str, category: str, severity: str, kind: str, title: str,
            evidence: str, recommendation: str) -> dict:
    return dict(code=code, category=category, severity=severity, kind=kind,
                title=title, evidence=evidence, recommendation=recommendation)


def _placeholder_image(src: str) -> bool:
    try:
        u = urlsplit(src.lower())
    except ValueError:
        return False
    host = u.hostname or ''
    return (host in {'via.placeholder.com','placeholder.com','placehold.co','dummyimage.com','lorempixel.com'}
            or 'placeholder' in u.path.rsplit('/', 1)[-1])


def check_page(response: Response) -> tuple[dict, list[dict]]:
    f = []
    if not response.ok:
        f.append(finding('PAGE_UNAVAILABLE','fetch','info','observation','Page was not inspected',
                         f'HTTP status: {response.status}; {response.error or "response was not 2xx"}.',
                         'Check the URL or access restrictions; do not treat an unavailable test as a defect.'))
        return {}, f
    # We only parse a bounded response advertised as HTML.
    if response.media_type not in {'text/html','application/xhtml+xml'}:
        f.append(finding('PAGE_MEDIA','fetch','info','observation','HTML response not confirmed',
                         f'Content-Type: {response.safe_media_type or "not supplied"}.',
                         'Supply a public HTML page; the tool did not inspect this body.'))
        return {}, f
    p = PageParser()
    try:
        p.feed(response.text()); p.close()
    except AnalysisLimitError as exc:
        return {}, [finding('HTML_LIMIT','fetch','info','observation','HTML inspection stopped',
                            str(exc),'Use a scoped manual inspection; these limits do not prove a defect.')]
    except (ValueError, AssertionError, RecursionError):
        return {}, [finding('PARSE_FAILED','fetch','info','observation','HTML could not be parsed',
                            'Static parser did not complete.','Inspect source with a browser or HTML validator.')]
    counts = Counter(p.headings)
    jumps = sum(1 for prev, curr in zip(p.headings,p.headings[1:]) if int(curr[1])-int(prev[1]) > 1)
    missing_alt = sum('alt' not in img or img['alt'] is None for img in p.imgs)
    empty_alt = sum(img.get('alt') == '' for img in p.imgs)
    placeholder_img = sum(_placeholder_image(img.get('src') or '') for img in p.imgs)
    placeholder_link = sum((a.get('href') or '').strip().lower() in {'','#','javascript:;','javascript:void(0)','javascript:void(0);'} for a in p.links)
    text = re.sub(r'\s+',' ', ' '.join(p.texts)).lower()
    samples = [marker for marker in SAMPLE_MARKERS if marker in text]
    base_lang = p.lang.lower().split('-')[0]
    mixed = [marker for marker in LANG_MARKERS.get(base_lang, ()) if marker in text]
    stats = {'headings': {h: counts[h] for h in sorted(LEVELS)}, 'heading_level_jumps': jumps,
             'images': len(p.imgs), 'missing_alt': missing_alt, 'empty_alt': empty_alt,
             'placeholder_image_candidates': placeholder_img, 'links': len(p.links),
             'placeholder_link_candidates': placeholder_link, 'title_elements': p.title_count,
             'title_nonempty': p.title_present, 'meta_description_elements': len(p.descriptions),
             'meta_description_nonempty': sum(bool(d.strip()) for d in p.descriptions),
             'canonical_elements': len(p.canonical), 'canonical_nonempty': sum(bool(c.strip()) for c in p.canonical),
             'hreflang_alternate_elements': p.hreflangs, 'html_lang_present': bool(p.lang),
             'html_lang_format_valid': bool(re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*',p.lang)),
             'other_lang_attributes': p.lang_tag_count, 'sample_marker_candidates': samples,
             'mixed_language_candidates': mixed}
    def add(code,category,severity,kind,title,evidence,recommendation):
        f.append(finding(code,category,severity,kind,title,evidence,recommendation))
    if not p.title_present:
        add('META_TITLE_MISSING','metadata','medium','observation','No non-empty title found',
            f'{p.title_count} title element(s); no non-empty text.','Add a unique descriptive title.')
    if not stats['meta_description_nonempty']:
        add('META_DESCRIPTION_MISSING','metadata','medium','observation','No non-empty meta description found',
            f'{len(p.descriptions)} description element(s); zero non-empty values.','Write a useful page-specific description; search engines may choose different snippets.')
    if not stats['canonical_nonempty']:
        add('CANONICAL_MISSING','metadata','low','observation','No non-empty canonical reference found',
            f'{len(p.canonical)} canonical link(s).','Consider a canonical when duplicate variants exist; absence does not itself prove an indexing problem.')
    if len(p.canonical)>1:
        add('CANONICAL_MULTIPLE','metadata','medium','observation','Multiple canonical links',
            f'{len(p.canonical)} canonical links.','Review and retain a single intended canonical target.')
    if counts['h1'] != 1:
        add('HEADING_H1_COUNT','headings','low','heuristic','Review H1 structure',
            f"{counts['h1']} H1 elements in response HTML; visibility and JS-generated DOM not evaluated.",
            'Use headings that describe page structure; multiple H1s do not automatically cause a ranking penalty.')
    if jumps:
        add('HEADING_LEVEL_JUMP','headings','medium','heuristic','Heading-level jumps found',f'{jumps} forward level jump(s) in source sequence.',
            'Audit section structure and screen-reader navigation; verify the rendered page manually.')
    if missing_alt:
        add('IMG_ALT_MISSING','accessibility','medium','observation','Images without alt attributes',
            f'{missing_alt} of {len(p.imgs)} img elements have no alt attribute.',
            'Supply descriptive alt for informative images; use alt="" for genuinely decorative images.')
    if empty_alt:
        add('IMG_ALT_EMPTY','accessibility','info','observation','Empty alt attributes',
            f'{empty_alt} img elements have alt="". This may be correct for decorative images.',
            'Review context manually; do not indiscriminately replace empty alt text.')
    if placeholder_img:
        add('IMG_PLACEHOLDER','content','low','heuristic','Possible placeholder images',
            f'{placeholder_img} src value(s) matched known placeholder hosts or filenames.',
            'Check whether these appear in the intended user experience; replace draft assets when appropriate.')
    if placeholder_link:
        add('LINK_PLACEHOLDER','navigation','low','heuristic','Possible placeholder links',
            f'{placeholder_link} of {len(p.links)} anchor elements have empty or placeholder href values.',
            'Manually verify intended behaviors and use buttons for actions; no outbound links were fetched.')
    if not stats['html_lang_format_valid']:
        add('HTML_LANG','localization','medium','heuristic','Page-language attribute needs review',
            'html lang is absent or does not match a simple language-tag pattern.',
            'Set an appropriate language attribute and check it against the rendered content.')
    if samples:
        add('SAMPLE_TEXT','content','low','heuristic','Possible sample interface text',
            'Matched predefined markers: ' + ', '.join(samples) + '.',
            'Verify the context; sample wording may be intentionally present.')
    if mixed:
        add('MIXED_LANGUAGE','localization','low','heuristic','Possible mixed-language interface phrases',
            f'{base_lang} page language; matched predefined terms: '+', '.join(mixed)+'.',
            'Check language-specific controls and lang attributes. This is a limited phrase heuristic, not a language detector.')
    return stats, f


def _looks_html(response: Response) -> bool:
    return response.media_type == 'text/html' or bool(re.search(r'<(?:!doctype\s+html|html\b|head\b|body\b)',response.text()[:3000],re.I))


def check_robots(response: Response) -> tuple[dict,list[dict]]:
    stats = {'available': response.ok, 'user_agent_records': 0, 'allow_disallow_records': 0, 'sitemap_records': 0}
    if not response.ok:
        return stats,[finding('ROBOTS_UNAVAILABLE','crawl','info','observation','Default robots.txt not inspected',
                              f'HTTP status: {response.status}; {response.error or "not 2xx"}.',
                              'robots.txt is optional; confirm server policy and intended crawler behavior.')]
    if _looks_html(response):
        return stats,[finding('ROBOTS_HTML','crawl','medium','observation','robots.txt returned HTML-like content',
                              f'HTTP/status {response.status}; Content-Type: {response.safe_media_type or "unspecified"}; HTML type or HTML markup found.',
                              'Serve crawler rules as plain text at /robots.txt if intended.')]
    text=response.text()
    lines=[line.split('#',1)[0].strip() for line in text.splitlines()]
    stats.update(user_agent_records=sum(bool(re.match(r'^user-agent\s*:',line,re.I)) for line in lines),
                 allow_disallow_records=sum(bool(re.match(r'^(?:disallow|allow)\s*:',line,re.I)) for line in lines),
                 sitemap_records=sum(bool(re.match(r'^sitemap\s*:',line,re.I)) for line in lines))
    f=[]
    if response.media_type != 'text/plain':
        f.append(finding('ROBOTS_MEDIA','crawl','low','observation','Unexpected robots.txt content type',
                         f'Content-Type: {response.safe_media_type or "unspecified"}.','Prefer text/plain for robots.txt.'))
    if stats['user_agent_records']==0 and text.strip():
        f.append(finding('ROBOTS_STRUCTURE','crawl','low','heuristic','No user-agent record detected',
                         'No lines matching User-agent:; comments or sitemap-only files may be intentional.',
                         'Review crawler directives manually; this is not a full robots parser.'))
    return stats, f


def check_sitemap(response: Response) -> tuple[dict,list[dict]]:
    stats={'available':response.ok,'xml_root':None,'loc_elements':0,'absolute_http_locations':0}
    if not response.ok:
        return stats,[finding('SITEMAP_UNAVAILABLE','crawl','info','observation','Default sitemap.xml not inspected',
                              f'HTTP status: {response.status}; {response.error or "not 2xx"}.',
                              'A sitemap is optional and may be declared at another path; use Search Console or robots.txt to verify.')]
    if _looks_html(response):
        return stats,[finding('SITEMAP_HTML','crawl','medium','observation','sitemap.xml returned HTML-like content',
                              f'HTTP/status {response.status}; Content-Type: {response.safe_media_type or "unspecified"}; HTML type or HTML markup found.',
                              'Serve valid XML at the intended sitemap path or declare the correct sitemap URL.')]
    if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',response.body,re.I) or b'\x00' in response.body:
        return stats,[finding('SITEMAP_XML_BLOCKED','crawl','info','observation','Unsupported XML content',
                              'DTD/entity declarations or non-UTF-8-like encoding detected; XML not parsed.',
                              'Use plain UTF-8 sitemap XML without DTD/entity declarations.')]
    local=lambda tag: tag.rsplit('}',1)[-1]
    def absolute_http(s):
        try:
            u=urlsplit(s); return u.scheme in {'http','https'} and bool(u.hostname)
        except ValueError:
            return False
    root=None
    depth=elements=locations=absolute_locations=0
    try:
        for event,node in ET.iterparse(BytesIO(response.body), events=('start','end')):
            if event=='start':
                depth += 1
                elements += 1
                if root is None:
                    root=local(node.tag)
                if depth > MAX_XML_DEPTH or elements > MAX_XML_NODES:
                    raise AnalysisLimitError('XML depth or element limit reached.')
            else:
                if local(node.tag)=='loc':
                    locations += 1
                    absolute_locations += int(absolute_http((node.text or '').strip()))
                depth -= 1
                node.clear()
    except AnalysisLimitError as exc:
        return stats,[finding('SITEMAP_LIMIT','crawl','info','observation','XML inspection stopped',
                              str(exc),'Review sitemap in bounded chunks; limit is not evidence of malformed XML.')]
    except (ET.ParseError,ValueError):
        return stats,[finding('SITEMAP_INVALID_XML','crawl','medium','observation','Default sitemap could not be parsed as XML',
                              'XML parser rejected the bounded response body.','Validate serialization and correct encoding.')]
    stats.update(xml_root=root if root in {'urlset','sitemapindex'} else 'other',
                 loc_elements=locations,absolute_http_locations=absolute_locations)
    f=[]
    if root not in {'urlset','sitemapindex'}:
        f.append(finding('SITEMAP_ROOT','crawl','medium','observation','Unexpected XML root',
                         'Root is neither urlset nor sitemapindex.','Use the sitemap protocol format.'))
    elif not locations or stats['absolute_http_locations'] != locations:
        f.append(finding('SITEMAP_LOC','crawl','medium','heuristic','Sitemap location records need review',
                         f"{locations} loc elements, {stats['absolute_http_locations']} absolute HTTP(S) locations.",
                         'Validate sitemap namespace and URLs; child sitemaps and URLs were not fetched.'))
    if response.media_type not in {'application/xml','text/xml'} and not response.media_type.endswith('+xml'):
        f.append(finding('SITEMAP_MEDIA','crawl','low','observation','Unexpected sitemap content type',
                         f'Content-Type: {response.safe_media_type or "unspecified"}.','Use an XML content type.'))
    return stats, f
