import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from website_auditor.audit import run_audit
from website_auditor.fetch import Response
from website_auditor.report import html_report,markdown

ROOT=Path(__file__).resolve().parents[1]


class CLITests(unittest.TestCase):
    def test_real_entrypoint_writes_three_reports(self):
        with tempfile.TemporaryDirectory() as output:
            r=subprocess.run([sys.executable,'-m','website_auditor','--fixture-dir','fixtures/demo','--output',output],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(set(p.name for p in Path(output).iterdir()),{'audit.json','audit.md','audit.html'})
            data=json.loads((Path(output)/'audit.json').read_text(encoding='utf-8'))
            self.assertEqual(data['schema_version'],1)
            self.assertTrue(data['page_inspected'])
            self.assertIn('heuristic',(Path(output)/'audit.html').read_text(encoding='utf-8'))

    def test_localhost_rejected_entrypoint(self):
        with tempfile.TemporaryDirectory() as output:
            r=subprocess.run([sys.executable,'-m','website_auditor','http://localhost/','--output',output],cwd=ROOT,capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            self.assertEqual(list(Path(output).iterdir()),[])

    def test_offline_never_fetches(self):
        with patch('website_auditor.audit.fetch') as f:
            run_audit(fixture_dir=ROOT/'fixtures/demo'); f.assert_not_called()

    def test_live_request_count_and_not_crawling(self):
        base='https://example.com/'
        page=Response(base,200,'text/html',b'<html lang="en"><h1>Demo</h1><a href="https://other.example/">link</a></html>')
        robots=Response(base+'robots.txt',200,'text/plain',b'User-agent: *\nSitemap: https://other.example/ignored.xml')
        sitemap=Response(base+'sitemap.xml',200,'application/xml',b'<urlset><url><loc>https://other.example/</loc></url></urlset>')
        with patch('website_auditor.audit.fetch',side_effect=[page,robots,sitemap]) as f:
            run_audit(base)
        self.assertEqual([call.args[0] for call in f.call_args_list],[base,base+'robots.txt',base+'sitemap.xml'])

    def test_stop_after_access_denial(self):
        with patch('website_auditor.audit.fetch',return_value=Response('https://example.com/',403,'text/html')) as f:
            report=run_audit('https://example.com/')
        self.assertEqual(f.call_count,1); self.assertFalse(report['page_inspected'])
        self.assertIn('Skipped',report['requests']['robots']['error'])

    def test_stop_on_rate_limit_in_robots(self):
        page=Response('https://example.com/',200,'text/html',b'<html lang="en"><h1>Demo</h1></html>')
        rate=Response('https://example.com/robots.txt',429,'text/plain')
        with patch('website_auditor.audit.fetch',side_effect=[page,rate]) as f:
            report=run_audit('https://example.com/')
        self.assertEqual(f.call_count,2); self.assertIn('Skipped',report['requests']['sitemap']['error'])

    def test_rendering_escapes_untrusted_values(self):
        report=run_audit(fixture_dir=ROOT/'fixtures/demo')
        report['requests']['page']['content_type']='<script>alert(1)</script>'
        self.assertNotIn('<script>alert(1)</script>',html_report(report))
        self.assertIn('&lt;script&gt;',html_report(report));self.assertIn('&lt;script&gt;',markdown(report))
