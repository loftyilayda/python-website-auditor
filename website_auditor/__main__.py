"""Run with python -m website_auditor."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from . import __version__
from .fetch import FetchError
from .report import write_reports


def bounded_timeout(s: str) -> float:
    try:
        n=float(s)
    except ValueError:
        raise argparse.ArgumentTypeError('timeout must be a number between 1 and 20') from None
    if not 1 <= n <= 20:
        raise argparse.ArgumentTypeError('timeout must be between 1 and 20 seconds')
    return n


def overall_timeout(s: str) -> float:
    try:
        n=float(s)
    except ValueError:
        raise argparse.ArgumentTypeError('overall timeout must be between 5 and 120 seconds') from None
    if not 5 <= n <= 120:
        raise argparse.ArgumentTypeError('overall timeout must be between 5 and 120 seconds')
    return n


def _worker_command():
    return [sys.executable,'-B','-m','website_auditor._worker']


def run_audit_bounded(url, fixture_dir, timeout, deadline, include_url_paths=False):
    # A process can be killed even if DNS/TLS/header reads or parsing are stalled.
    # A thread timeout cannot offer that guarantee for blocking OS resolver calls.
    request=json.dumps({'url':url,'fixture_dir':str(fixture_dir) if fixture_dir is not None else None,
                        'timeout':timeout,'include_url_paths':include_url_paths})
    try:
        result=subprocess.run(_worker_command(),input=request,capture_output=True,
                              encoding='utf-8',timeout=deadline,check=False)
    except subprocess.TimeoutExpired:
        raise FetchError('Overall audit deadline exceeded; no reports were written.') from None
    if result.returncode != 0:
        raise FetchError('Audit worker failed; no reports were written.')
    try:
        reply=json.loads(result.stdout)
        if reply['ok'] is False:
            raise FetchError(reply['error'])
        if reply['ok'] is not True or not isinstance(reply['report'],dict):
            raise ValueError
        return reply['report']
    except (ValueError,KeyError,TypeError):
        raise FetchError('Audit worker returned invalid output; no reports were written.') from None


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description='Inspect a public web page and default crawl files using bounded, read-only GETs or an offline fixture.')
    parser.add_argument('url',nargs='?',help='absolute public HTTP(S) URL without credentials/query/fragment')
    parser.add_argument('--fixture-dir',type=Path,help='offline directory containing index.html, robots.txt, sitemap.xml (no network)')
    parser.add_argument('--output',type=Path,default=Path('audit-output'),help='destination for audit.json/.md/.html (safe non-overwrite default)')
    parser.add_argument('--timeout',type=bounded_timeout,default=10.0,help='connection/read timeout in seconds (default 10)')
    parser.add_argument('--overall-timeout',type=overall_timeout,default=60.0,help='hard worker deadline including DNS, TLS, parsing (5–120 seconds; default 60)')
    parser.add_argument('--overwrite',action='store_true',help='explicitly replace existing regular report files')
    parser.add_argument('--include-url-paths',action='store_true',help='PRIVATE reports only; include otherwise redacted arbitrary URL paths')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if (args.url is None)==(args.fixture_dir is None):
        parser.error('choose exactly one URL or --fixture-dir')
    try:
        report=run_audit_bounded(args.url,args.fixture_dir,args.timeout,args.overall_timeout,args.include_url_paths)
        paths=write_reports(report,args.output,overwrite=args.overwrite)
    except (FetchError,OSError,ValueError) as exc:
        detail=str(exc) if isinstance(exc,FetchError) else f'{type(exc).__name__}: could not complete operation.'
        print(f'Website Auditor: {detail}',file=sys.stderr)
        return 2
    if args.include_url_paths:
        print('Private report: full URL paths included; review before sharing.',file=sys.stderr)
    for path in paths:
        print(f'Wrote {path}')
    print(f"Findings: {len(report['findings'])}; medium {report['summary']['medium']}, low {report['summary']['low']}, info {report['summary']['info']}.")
    if not report['page_inspected']:
        print('Main page was not inspected; see report for limitations.',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
