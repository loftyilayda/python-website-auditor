"""Security regression tests: fixtures/mocks/local files only, no HTTP."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from website_auditor.__main__ import main, overall_timeout, run_audit_bounded
from website_auditor.analysis import check_page, check_sitemap
from website_auditor.audit import run_audit
from website_auditor.fetch import FetchError, Response
from website_auditor.report import html_report, markdown, write_reports

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/'fixtures/demo'


class ParserBudgetTests(unittest.TestCase):
    def test_html_depth(self):
        page=Response('https://demo.example/',200,'text/html',b'<div>'*257+b'</div>'*257)
        stats,findings=check_page(page)
        self.assertFalse(stats)
        self.assertEqual(findings[0]['code'],'HTML_LIMIT')
        self.assertEqual(findings[0]['severity'],'info')

    def test_html_events(self):
        page=Response('https://demo.example/',200,'text/html',b'<br>'*5)
        with patch('website_auditor.analysis.MAX_HTML_EVENTS',4):
            stats,findings=check_page(page)
        self.assertFalse(stats); self.assertEqual(findings[0]['code'],'HTML_LIMIT')

    def test_html_attributes(self):
        page=Response('https://demo.example/',200,'text/html',b'<div a="1" b="2" c="3"></div>')
        with patch('website_auditor.analysis.MAX_HTML_ATTRS',2):
            stats,findings=check_page(page)
        self.assertFalse(stats); self.assertEqual(findings[0]['code'],'HTML_LIMIT')

    def test_xml_depth(self):
        body=b'<urlset>'+b'<url>'*256+b'</url>'*256+b'</urlset>'
        stats,findings=check_sitemap(Response('https://demo.example/sitemap.xml',200,'application/xml',body))
        self.assertEqual(stats['loc_elements'],0)
        self.assertEqual(findings[0]['code'],'SITEMAP_LIMIT')
        self.assertEqual(findings[0]['severity'],'info')

    def test_xml_element_budget(self):
        body=b'<urlset><url/><url/><url/></urlset>'
        with patch('website_auditor.analysis.MAX_XML_NODES',3):
            stats,findings=check_sitemap(Response('https://demo.example/sitemap.xml',200,'application/xml',body))
        self.assertEqual(findings[0]['code'],'SITEMAP_LIMIT')
        self.assertEqual(stats['loc_elements'],0)


class PrivacyTests(unittest.TestCase):
    def test_redact_paths_and_header_params_all_formats(self):
        target='https://demo.example/private/synthetic-input-token'
        redirected='https://demo.example/private/synthetic-redirect-token'
        page=Response(redirected,200,'text/html; note=synthetic-header-token',b'<html lang="en"><h1>Hello</h1></html>')
        robots=Response('https://demo.example/robots.txt',200,'text/plain',b'User-agent: *')
        sitemap=Response('https://demo.example/sitemap.xml',200,'application/xml',b'<urlset><url><loc>https://demo.example/</loc></url></urlset>')
        with patch('website_auditor.audit.fetch',side_effect=[page,robots,sitemap]):
            report=run_audit(target)
        for content in (json.dumps(report),html_report(report),markdown(report)):
            self.assertNotIn('synthetic-input-token',content)
            self.assertNotIn('synthetic-redirect-token',content)
            self.assertNotIn('synthetic-header-token',content)
            self.assertIn('demo.example',content)
        self.assertEqual(report['target'],'https://demo.example/[path-redacted]')
        self.assertEqual(report['requests']['robots']['url'],'https://demo.example/robots.txt')
        self.assertEqual(report['requests']['page']['content_type'],'text/html')

    def test_private_optin(self):
        response=Response('https://demo.example/private/synthetic-path',200,'text/x-synthetic-secret')
        self.assertIn('synthetic-path',response.evidence(include_url_paths=True)['url'])
        self.assertNotIn('synthetic-secret',json.dumps(response.evidence(include_url_paths=True)))
        self.assertEqual(response.evidence()['content_type'],'other')

    def test_private_report_visible_warning(self):
        report=run_audit(fixture_dir=FIXTURE,include_url_paths=True)
        for content in (html_report(report),markdown(report)):
            self.assertIn('PRIVATE REPORT: full URL paths included; review before sharing.',content)

    def test_error_findings_hide_raw_header(self):
        _,findings=check_page(Response('https://demo.example/',200,'application/json; note=synthetic-secret',b'{}'))
        self.assertNotIn('synthetic-secret',json.dumps(findings))
        self.assertIn('application/json',json.dumps(findings))


class OutputSafetyTests(unittest.TestCase):
    def setUp(self):
        self.report=run_audit(fixture_dir=FIXTURE)

    def test_nonoverwrite_default_and_explicit_overwrite(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name)
            paths=write_reports(self.report,out)
            before={p.name:p.read_bytes() for p in paths}
            self.report['target']='https://changed.example/'
            with self.assertRaises(FetchError): write_reports(self.report,out)
            self.assertEqual(before,{p.name:p.read_bytes() for p in paths})
            write_reports(self.report,out,overwrite=True)
            self.assertIn('changed.example',(out/'audit.json').read_text())
            if os.name=='posix':
                self.assertTrue(all(not (stat.S_IMODE(p.stat().st_mode)&0o077) for p in paths))

    def test_symlink_target_refused_without_external_change(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); out=root/'out'; out.mkdir()
            external=root/'sentinel.txt'; external.write_text('private local sentinel')
            try: (out/'audit.json').symlink_to(external)
            except (OSError,NotImplementedError): self.skipTest('symlinks unsupported')
            with self.assertRaises(FetchError): write_reports(self.report,out,overwrite=True)
            self.assertEqual(external.read_text(),'private local sentinel')
            self.assertTrue((out/'audit.json').is_symlink())
            self.assertFalse((out/'audit.html').exists())

    def test_symlink_directory_refused(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); real=root/'real'; real.mkdir(); alias=root/'alias'
            try: alias.symlink_to(real,target_is_directory=True)
            except (OSError,NotImplementedError): self.skipTest('directory symlinks unsupported')
            with self.assertRaises(FetchError): write_reports(self.report,alias/'nested')
            self.assertFalse((real/'nested').exists())

    def test_rollback_existing_reports_if_publication_fails(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name); paths=write_reports(self.report,out)
            before={p.name:p.read_bytes() for p in paths}
            self.report['target']='https://changed.example/'
            replace=os.replace
            def fail_html(src,dst):
                if Path(src).name=='audit.html' and Path(dst).name=='audit.html':
                    raise OSError('synthetic write failure')
                return replace(src,dst)
            with patch('website_auditor.report.os.replace',side_effect=fail_html):
                with self.assertRaises(OSError): write_reports(self.report,out,overwrite=True)
            self.assertEqual(before,{p.name:p.read_bytes() for p in paths})
            self.assertEqual(set(p.name for p in out.iterdir()),set(before))

    def test_rollback_first_new_file_if_publication_fails(self):
        from website_auditor.report import _hardlink
        with tempfile.TemporaryDirectory() as name:
            out=Path(name)
            def fail_html(src,dst):
                if Path(dst).name=='audit.html':
                    raise OSError('synthetic link failure')
                return _hardlink(src,dst)
            with patch('website_auditor.report._hardlink',side_effect=fail_html):
                with self.assertRaises(OSError): write_reports(self.report,out)
            self.assertEqual(list(out.iterdir()),[])

    def test_symlinked_ancestor_with_nonempty_real_directory(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); real=root/'real'; real.mkdir(); target=real/'nested'; target.mkdir(); alias=root/'alias'
            try: alias.symlink_to(real,target_is_directory=True)
            except (OSError,NotImplementedError): self.skipTest('directory symlinks unsupported')
            with self.assertRaises(FetchError): write_reports(self.report,alias/'nested')
            self.assertEqual(list(target.iterdir()),[])


class WorkerDeadlineTests(unittest.TestCase):
    def test_hard_process_deadline_real_child(self):
        # A harmless synthetic worker parks without touching the network.
        with patch('website_auditor.__main__._worker_command',return_value=[sys.executable,'-c','import time; time.sleep(5)']):
            with self.assertRaisesRegex(FetchError,'Overall audit deadline exceeded'):
                run_audit_bounded(None,FIXTURE,10,0.15)

    def test_invalid_worker_output_is_sanitized(self):
        result=subprocess.CompletedProcess([],0,stdout='synthetic-secret invalid worker output',stderr='')
        with patch('website_auditor.__main__.subprocess.run',return_value=result):
            with self.assertRaises(FetchError) as error:
                run_audit_bounded(None,FIXTURE,10,60)
        self.assertNotIn('synthetic-secret',str(error.exception))

    def test_timeout_failure_writes_nothing(self):
        with tempfile.TemporaryDirectory() as name:
            out=Path(name)
            with patch('website_auditor.__main__.run_audit_bounded',side_effect=FetchError('Overall audit deadline exceeded')):
                self.assertEqual(main(['--fixture-dir',str(FIXTURE),'--output',str(out)]),2)
            self.assertEqual(list(out.iterdir()),[])

    def test_timeout_argument_bounded(self):
        for value in ('nan','inf','4','121','no'):
            with self.subTest(value=value),self.assertRaises(argparse.ArgumentTypeError): overall_timeout(value)
        self.assertEqual(overall_timeout('5'),5)
        self.assertEqual(overall_timeout('120'),120)


if __name__=='__main__':
    unittest.main()
