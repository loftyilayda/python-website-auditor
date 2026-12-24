"""Run with python -m website_auditor."""
import argparse
from pathlib import Path
import sys
from . import __version__
from .audit import run_audit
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


def main(argv: list[str] | None = None) -> int:
    parser=argparse.ArgumentParser(description='Inspect a public web page and default crawl files using bounded, read-only GETs or an offline fixture.')
    parser.add_argument('url',nargs='?',help='absolute public HTTP(S) URL without credentials/query/fragment')
    parser.add_argument('--fixture-dir',type=Path,help='offline directory containing index.html, robots.txt, sitemap.xml (no network)')
    parser.add_argument('--output',type=Path,default=Path('audit-output'),help='destination for audit.json/.md/.html (overwrites these filenames)')
    parser.add_argument('--timeout',type=bounded_timeout,default=10.0,help='connection/read timeout in seconds (default 10)')
    parser.add_argument('--version',action='version',version=__version__)
    args=parser.parse_args(argv)
    if (args.url is None)==(args.fixture_dir is None):
        parser.error('choose exactly one URL or --fixture-dir')
    try:
        report=run_audit(args.url,args.fixture_dir,args.timeout)
        paths=write_reports(report,args.output)
    except (FetchError,OSError,ValueError) as exc:
        detail=str(exc) if isinstance(exc,FetchError) else f'{type(exc).__name__}: could not complete operation.'
        print(f'Website Auditor: {detail}',file=sys.stderr)
        return 2
    for path in paths:
        print(f'Wrote {path}')
    print(f"Findings: {len(report['findings'])}; medium {report['summary']['medium']}, low {report['summary']['low']}, info {report['summary']['info']}.")
    if not report['page_inspected']:
        print('Main page was not inspected; see report for limitations.',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
