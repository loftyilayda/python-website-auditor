"""Deterministic JSON, readable Markdown and self-contained HTML reports."""
from __future__ import annotations
import json
import os
import stat
import tempfile
import shutil
from html import escape
from pathlib import Path
from .fetch import FetchError


def _md(s):
    # Keep untrusted response headers/URLs from becoming raw Markdown or HTML.
    text=escape(str(s)).replace('\r',' ').replace('\n',' ')
    for char in ('\\','|','`','[',']','*','_'):
        text=text.replace(char,'\\'+char)
    return text


def _fmt(value):
    if value is None: return 'not measured'
    if isinstance(value,bool): return 'yes' if value else 'no'
    if isinstance(value,dict): return ', '.join(f'{k}: {v}' for k,v in value.items())
    if isinstance(value,list): return ', '.join(map(str,value)) or 'none'
    return str(value)


def markdown(report: dict) -> str:
    lines=['# Website quality audit','',f"**Target:** {_md(report['target'])}",
           f"**Mode:** {_md(report['mode'])}  ",f"**Generated:** {_md(report['generated_at'])} UTC",'',
           ('PRIVATE REPORT: full URL paths included; review before sharing.' if report.get('url_paths_in_report') else 'URL paths redacted by default; review hostnames and findings before sharing.'),'',
           '## Executive summary','',f"Medium priority: {report['summary']['medium']} · Low: {report['summary']['low']} · Info: {report['summary']['info']}",
           f"Observations: {report['summary']['observations']} · Heuristics: {report['summary']['heuristics']}",
           '', 'A priority indicates a suggested review order, not verified business impact or a ranking penalty.','',
           '## Fetch evidence','',('Fixture status codes and MIME types are synthetic and timing was not measured. No HTTP was performed.' if report['mode'].startswith('offline') else 'Status and MIME values reflect the bounded requests.'),'','| Resource | HTTP | Content type | Bytes | Elapsed ms | Notes |','|---|---:|---|---:|---:|---|']
    for name,req in report['requests'].items():
        lines.append('| '+' | '.join(_md(x) for x in (name,_fmt(req['status']),req['content_type'] or 'unknown',
                     req['bytes_read'],_fmt(req['elapsed_ms']),req['error'] or '—'))+' |')
    for name,req in report['requests'].items():
        lines.append(f"\n- {name}: {_md(req['url'])} (redirects: {req['redirects']})")
    lines+=['','## Findings','']
    if not report['findings']: lines.append('No findings under the selected static checks. This is not proof of full compliance.')
    for f in sorted(report['findings'],key=lambda x: {'medium':0,'low':1,'info':2}[x['severity']]):
        lines += [f"### {_md(f['title'])}",f"**{_md(f['severity'].upper())} · {_md(f['kind'])} · {_md(f['code'])}**",
                  f"- Evidence: {_md(f['evidence'])}",f"- Next step: {_md(f['recommendation'])}",'']
    lines+=['## Measured source counts','']
    for group,metrics in report['metrics'].items():
        lines+=[f'### {group.title()}','']
        if not metrics: lines.append('Not inspected.')
        lines += [f'- {_md(k.replace("_"," "))}: {_md(_fmt(v))}' for k,v in metrics.items()]
        lines.append('')
    lines+=['## Scope and limitations','']+[f'- {_md(v)}' for v in report['limitations']]
    return '\n'.join(lines)+'\n'


def html_report(report: dict) -> str:
    esc=lambda x:escape(str(x),quote=True)
    privacy_note = ('PRIVATE REPORT: full URL paths included; review before sharing.' if report.get('url_paths_in_report') else 'URL paths redacted by default; review hostnames and findings before sharing.')
    stats=''.join(f'<div class="metric"><strong>{report["summary"][k]}</strong><span>{esc(label)}</span></div>'
                  for k,label in [('medium','Medium priority'),('low','Low priority'),('info','Information'),('heuristics','Heuristics')])
    requests=''.join(f'<tr><th scope="row">{esc(k.title())}</th><td><code>{esc(v["url"])}</code><small>{esc(v["error"] or "—")}</small></td><td>{esc(_fmt(v["status"]))}</td><td>{esc(v["content_type"] or "unknown")}</td><td>{v["bytes_read"]:,}</td><td>{esc(_fmt(v["elapsed_ms"]))}</td><td>{v["redirects"]}</td></tr>' for k,v in report['requests'].items())
    cards=''.join(f'<article class="finding"><div class="tagrow"><span class="badge {esc(f["severity"])}">{esc(f["severity"].upper())}</span><span class="kind">{esc(f["kind"])} · {esc(f["category"])}</span><code>{esc(f["code"])}</code></div><h3>{esc(f["title"])}</h3><p><b>Evidence.</b> {esc(f["evidence"])}</p><p><b>Recommended next step.</b> {esc(f["recommendation"])}</p></article>'
                  for f in sorted(report['findings'],key=lambda x:{'medium':0,'low':1,'info':2}[x['severity']])) or '<p>No findings under these static checks. This does not prove full compliance.</p>'
    groups=''.join('<article class="counts"><h3>'+esc(group.title())+'</h3><dl>'+''.join(f'<dt>{esc(k.replace("_"," "))}</dt><dd>{esc(_fmt(v))}</dd>' for k,v in vals.items())+'</dl></article>' if vals else '<article class="counts"><h3>'+esc(group.title())+'</h3><p>Not inspected.</p></article>' for group,vals in report['metrics'].items())
    limits=''.join(f'<li>{esc(x)}</li>' for x in report['limitations'])
    fixture_note='<p class="note">Fixture status codes and MIME types are synthetic; timing was not measured. No HTTP was performed.</p>' if report['mode'].startswith('offline') else ''
    return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Website quality audit</title><style>
:root{{--navy:#102a43;--blue:#1b526d;--teal:#00695c;--text:#243b53;--muted:#52667a;--line:#dce5ed;--bg:#eef3f7;--paper:#fff}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}header{{background:var(--navy);color:white;padding:3rem 1.25rem}}header .wrap,main{{max-width:1120px;margin:auto}}header p{{color:#cddbe7;margin:.25rem 0;overflow-wrap:anywhere}}header h1{{font-size:clamp(2rem,5vw,3.4rem);line-height:1.1;margin:1rem 0}}.eyebrow{{font-weight:700;letter-spacing:.12em;font-size:.78rem;color:#99e2de}}main{{padding:1.5rem 1.25rem 3rem}}h2{{color:var(--navy);font-size:1.55rem;margin:2rem 0 1rem}}h3{{color:var(--navy);font-size:1.15rem;line-height:1.35;margin:.7rem 0}}.metrics{{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:1rem}}.metric,.finding,.counts,.tablewrap,.note{{background:var(--paper);border:1px solid var(--line);border-radius:12px;padding:1.15rem}}.metric strong{{display:block;font-size:2.1rem;color:var(--blue);line-height:1.2}}.metric span,small,.kind{{color:var(--muted)}}.note{{font-size:.94rem;margin-top:1rem;border-left:4px solid var(--teal)}}.tablewrap{{padding:0;overflow-x:auto}}table{{width:100%;border-collapse:collapse;font-size:.88rem}}th,td{{text-align:left;padding:.85rem;vertical-align:top;border-bottom:1px solid var(--line)}}thead th{{background:var(--navy);color:white}}td small{{display:block}}code{{font-family:ui-monospace,Consolas,monospace;font-size:.82em;overflow-wrap:anywhere}}.finding{{margin:.65rem 0;border-left:4px solid #7c9caa}}.tagrow{{display:flex;gap:.65rem;flex-wrap:wrap;align-items:center}}.badge{{font-size:.75rem;font-weight:800;border-radius:4px;padding:.15rem .5rem}}.medium{{background:#fce4be;color:#713d00}}.low{{background:#dbeafe;color:#17436e}}.info{{background:#dcefe7;color:#1c5941}}.finding p{{margin:.5rem 0}}.countgrid{{display:grid;gap:1rem;grid-template-columns:repeat(auto-fit,minmax(250px,1fr))}}dl{{display:grid;grid-template-columns:1.2fr 1fr;gap:.35rem .75rem;margin:0}}dt{{font-size:.85rem;color:var(--muted)}}dd{{margin:0;font-weight:600;font-size:.85rem;overflow-wrap:anywhere}}footer{{font-size:.85rem;color:var(--muted);padding:1rem 0;text-align:center}}@media print{{body{{background:white;font-size:11pt}}header{{padding:1.5rem;background:#102a43!important;print-color-adjust:exact}}main{{padding:0}}.metric,.finding,.counts{{break-inside:avoid}}thead th,.badge{{print-color-adjust:exact}}}}@media(max-width:600px){{header{{padding:2rem 1rem}}main{{padding:1rem}}.tagrow{{gap:.35rem}}table{{min-width:680px}}}}
</style></head><body><header><div class="wrap"><div class="eyebrow">WEBSITE AUDITOR · TECHNICAL REVIEW</div><h1>Website quality audit</h1><p>{esc(report['target'])}</p><p>{esc(report['mode'])} · {esc(report['generated_at'])} UTC</p><p>{esc(privacy_note)}</p></div></header><main><section aria-labelledby="summary"><h2 id="summary">Executive summary</h2><div class="metrics">{stats}</div><div class="note"><b>Interpretation:</b> {report['summary']['observations']} direct observations and {report['summary']['heuristics']} heuristics. Priorities guide review order, not confirmed business impact. Static checks do not certify SEO ranking, performance or accessibility.</div></section><section><h2>Fetch evidence</h2>{fixture_note}<div class="tablewrap"><table><thead><tr><th scope="col">Resource</th><th scope="col">URL / note</th><th scope="col">HTTP</th><th scope="col">Content type</th><th scope="col">Bytes</th><th scope="col">ms</th><th scope="col">Redirects</th></tr></thead><tbody>{requests}</tbody></table></div></section><section><h2>Findings and recommendations</h2>{cards}</section><section><h2>Measured source counts</h2><div class="countgrid">{groups}</div></section><section><h2>Scope and limitations</h2><ul>{limits}</ul></section><footer>Website Auditor {esc(report['tool_version'])} · AI-assisted portfolio project · Read-only, source-based checks</footer></main></body></html>'''


def _reparse(info):
    return bool(getattr(info, 'st_file_attributes', 0) &
                getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0))


def _ensure_output_dir(path: Path) -> Path:
    # Local CLI only: require user-owned output, reject symlinks and junctions.
    path = Path(os.path.abspath(path))
    for component in reversed((path, *path.parents)):
        try:
            info = component.lstat()
        except FileNotFoundError:
            component.mkdir(mode=0o700)
            info = component.lstat()
        if not stat.S_ISDIR(info.st_mode) or _reparse(info):
            raise FetchError('Output directory or ancestor is not a regular directory.')
    info = path.lstat()
    if os.name == 'posix' and (info.st_uid != os.getuid() or
                              info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)):
        raise FetchError('Choose an output directory owned by you and not writable by other users.')
    return path


def _checked_target(path: Path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or _reparse(info):
        raise FetchError('A report target is a symlink, junction or non-regular file.')
    return info


def _hardlink(source, target):
    if os.link in os.supports_follow_symlinks:
        os.link(source,target,follow_symlinks=False)
    else:
        _checked_target(source)
        os.link(source,target)


def _same_inode(left, right):
    return left is not None and right is not None and (left.st_dev, left.st_ino) == (right.st_dev, right.st_ino)


def write_reports(report: dict, output_dir: Path, overwrite: bool = False) -> tuple[Path,Path,Path]:
    # Render completely before publishing any report. Stage privately on the same FS.
    contents = (json.dumps(report,ensure_ascii=False,indent=2)+'\n',markdown(report),html_report(report))
    output_dir = _ensure_output_dir(output_dir)
    paths = tuple(output_dir/name for name in ('audit.json','audit.md','audit.html'))
    initial = {path: _checked_target(path) for path in paths}
    if not overwrite and any(initial.values()):
        raise FetchError('Reports already exist; choose a new output directory or pass --overwrite explicitly.')
    stage=Path(tempfile.mkdtemp(prefix='.audit-stage-',dir=output_dir))
    cleanup=True
    try:
        staged={}; backups={}; committed=[]
        for path,content in zip(paths,contents):
            temp=stage/path.name
            fd=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w',encoding='utf-8',newline='\n') as handle:
                handle.write(content); handle.flush(); os.fsync(handle.fileno())
            staged[path]=temp
        # Keep the old inode until all new files are safely published.
        for path,old in initial.items():
            if old is not None:
                if not _same_inode(old,_checked_target(path)):
                    raise FetchError('A report target changed during preparation.')
                backup=stage/('previous-'+path.name)
                _hardlink(path,backup)
                if not _same_inode(old,_checked_target(backup)):
                    raise FetchError('A report target changed during backup.')
                backups[path]=backup
        try:
            # Commit JSON last so it can serve as the canonical generation marker.
            for path in (paths[1],paths[2],paths[0]):
                temp=staged[path]; new_info=temp.lstat()
                if initial[path] is None:
                    # Link creation is atomic and never overwrites a concurrent target.
                    _hardlink(temp,path)
                else:
                    if not _same_inode(initial[path],_checked_target(path)):
                        raise FetchError('A report target changed during publication.')
                    os.replace(temp,path)
                committed.append((path,new_info))
        except BaseException:
            rollback_failed=False
            for path,new_info in reversed(committed):
                try:
                    if not _same_inode(new_info,_checked_target(path)):
                        rollback_failed=True
                        continue
                    if path in backups:
                        os.replace(backups[path],path)
                    else:
                        path.unlink()
                except (OSError,FetchError):
                    rollback_failed=True
            if rollback_failed:
                # Preserve complete staging directory and remaining original backups.
                cleanup=False
                raise FetchError('Report publication failed; rollback was incomplete. Inspect .audit-stage-* in the output directory.') from None
            raise
    finally:
        if cleanup:
            shutil.rmtree(stage,ignore_errors=True)
    return paths
