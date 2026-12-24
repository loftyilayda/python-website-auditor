"""Private subprocess entry point: bounded CLI worker; do not run as a service."""
import json
from pathlib import Path
import sys
from .audit import run_audit
from .fetch import FetchError


def main():
    try:
        data=json.load(sys.stdin)
        fixture=Path(data['fixture_dir']) if data['fixture_dir'] is not None else None
        report=run_audit(data['url'],fixture,data['timeout'],data['include_url_paths'])
        reply={'ok':True,'report':report}
    except (FetchError,OSError,ValueError,KeyError,TypeError) as exc:
        # No raw response, input URL, filesystem internals or traceback in output.
        detail=str(exc) if isinstance(exc,FetchError) else f'{type(exc).__name__}: audit could not complete.'
        reply={'ok':False,'error':detail}
    json.dump(reply,sys.stdout,ensure_ascii=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
