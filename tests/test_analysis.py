from pathlib import Path
import unittest
from website_auditor.analysis import check_page,check_robots,check_sitemap
from website_auditor.fetch import Response
from website_auditor.audit import run_audit


def sample(body,status=200,content_type='text/html'):
    return Response('https://demo.example/',status,content_type,body.encode())


class AnalysisTests(unittest.TestCase):
    def test_good_html_empty_decorative_alt_not_error(self):
        html='''<html lang="en"><head><title>Demo</title><meta name="description" content="Example description"><link rel="canonical" href="https://demo.example/"></head><body><h1>Welcome</h1><h2>About</h2><img src="decor.svg" alt=""><img src="useful.jpg" alt="A sample"></body></html>'''
        stats,findings=check_page(sample(html)); codes={f['code'] for f in findings}
        self.assertEqual(stats['missing_alt'],0); self.assertEqual(stats['empty_alt'],1)
        self.assertEqual(codes,{'IMG_ALT_EMPTY'})

    def test_missing_image_and_meta_and_heuristics(self):
        root=Path(__file__).resolve().parents[1]
        stats,findings=check_page(sample((root/'fixtures/demo/index.html').read_text(encoding='utf-8')))
        self.assertEqual(stats['headings']['h1'],2); self.assertEqual(stats['missing_alt'],1)
        lookup={f['code']:f['kind'] for f in findings}
        self.assertEqual(lookup['META_DESCRIPTION_MISSING'],'observation')
        self.assertEqual(lookup['LINK_PLACEHOLDER'],'heuristic')
        self.assertEqual(lookup['HEADING_H1_COUNT'],'heuristic')
        self.assertEqual(lookup['MIXED_LANGUAGE'],'heuristic')

    def test_skip_non_html_or_failed(self):
        for r in (sample('oops',status=403),sample('{}',content_type='application/json')):
            stats,findings=check_page(r); self.assertEqual(stats,{})
            self.assertEqual(findings[0]['severity'],'info')

    def test_robots_html_wrong_and_good(self):
        _,f=check_robots(sample('<html></html>',content_type='text/plain'))
        self.assertEqual(f[0]['code'],'ROBOTS_HTML')
        stats,f=check_robots(sample('User-agent: *\nDisallow: /private\nSitemap: https://demo.example/sitemap.xml',content_type='text/plain'))
        self.assertEqual(stats['user_agent_records'],1); self.assertEqual(stats['sitemap_records'],1); self.assertFalse(f)

    def test_sitemap_good_and_invalid(self):
        xml='<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://demo.example/</loc></url></urlset>'
        st,f=check_sitemap(sample(xml,content_type='application/xml')); self.assertEqual(st['loc_elements'],1); self.assertFalse(f)
        _,f=check_sitemap(sample('<urlset',content_type='application/xml')); self.assertEqual(f[0]['code'],'SITEMAP_INVALID_XML')
        _,f=check_sitemap(sample('<!DOCTYPE a [<!ENTITY example SYSTEM "file:///etc/passwd">]><a>&example;</a>',content_type='application/xml'))
        self.assertEqual(f[0]['code'],'SITEMAP_XML_BLOCKED')
        _,f=check_sitemap(sample('<html></html>',content_type='text/html')); self.assertEqual(f[0]['code'],'SITEMAP_HTML')

    def test_sitemap_missing_not_a_defect(self):
        _,f=check_sitemap(sample('',status=404,content_type='text/xml'))
        self.assertEqual(f[0]['severity'],'info')

    def test_fixture_end_to_end(self):
        root=Path(__file__).resolve().parents[1]
        result=run_audit(fixture_dir=root/'fixtures/demo')
        self.assertIn('offline fixture',result['mode']); self.assertTrue(result['page_inspected'])
        self.assertEqual(result['metrics']['sitemap']['absolute_http_locations'],1)
        self.assertIn('ROBOTS_HTML',{f['code'] for f in result['findings']})
        self.assertIn('SITEMAP_LOC',{f['code'] for f in result['findings']})
        self.assertIsNone(result['requests']['page']['elapsed_ms'])
