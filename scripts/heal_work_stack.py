#!/usr/bin/env python3
"""Repair faults that leave the company stack looking healthy and unable to work. Report only by default.

Two faults, each seen on a real machine, each silent until someone needed the thing:

- The Paperclip service runs on a program file an upgrade removed (Homebrew replacing Node). It keeps answering
  its health endpoint and cannot start any run. Repair: restart that one service, only when no run is live in
  any company on the instance.
- macOS: /Applications/CuaDriver.app, where the computer-use driver starts its shared daemon, is missing or
  names a build other than the one Hermes selected. Repair: point the link at the selected build. A real app
  there is left alone.

With --apply a repair is attempted at most once in COOLDOWN_SECONDS for each fault, and every finding and
repair is written to the report. Nothing else is touched: no model, task, profile, gateway or configuration.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from audit_work_paperclip import http_json, listener_executable
from work_paperclip_graph import atomic_json

PAPERCLIP_LABEL='ing.paperclip.paperclipai'
DRIVER_LINK=Path('/Applications/CuaDriver.app')
COOLDOWN_SECONDS=1800
LIVE={'running','queued','scheduled_retry'}


def items(value):return value.get('items',value) if isinstance(value,dict) else value


def live_runs(api):
    """Runs that a restart would interrupt, over every company of the instance, not only the enrolled one."""
    return sum(1 for company in items(api('/api/companies')) for run in items(api('/api/companies/'+company['id']+'/live-runs'))
               if run.get('status') in LIVE)


def cooling(previous,name,now):
    last=((previous.get('attempts') or {}).get(name) or {}).get('at')
    return isinstance(last,(int,float)) and now-last<COOLDOWN_SECONDS


def heal_service(reg,apply,previous,now,api,runtime,run,wait=time.sleep,domain=None,platform=sys.platform):
    name='service_runtime_removed';served=runtime(reg['api_base'])
    if not served:return {'fault':name,'found':None,'detail':'the listener or its program file could not be read'}
    if served.get('present'):return {'fault':name,'found':False,'detail':served.get('executable')}
    finding={'fault':name,'found':True,'detail':served.get('executable'),'action':'none'}
    running=live_runs(api)
    if running:return {**finding,'result':f'waiting: {running} run(s) live on the instance; a restart would interrupt them'}
    if platform!='darwin':return {**finding,'result':'restart the service by hand: only the macOS launchd job is repaired here'}
    if not apply:return {**finding,'result':'would restart '+PAPERCLIP_LABEL+' (nothing is running)'}
    if cooling(previous,name,now):return {**finding,'result':'a restart was tried less than %d minutes ago; left for a person'%(COOLDOWN_SECONDS//60)}
    target=(domain or 'gui/'+str(os.getuid()))+'/'+PAPERCLIP_LABEL
    if run(['/bin/launchctl','print',target],capture_output=True).returncode:
        return {**finding,'result':'the launchd job '+PAPERCLIP_LABEL+' is not loaded; nothing was restarted'}
    started=run(['/bin/launchctl','kickstart','-k',target],capture_output=True)
    finding.update(action='restart',attempted_at=now)
    if started.returncode:return {**finding,'result':'launchctl kickstart failed with exit %d'%started.returncode}
    for _ in range(45):
        wait(2)
        try:
            if api('/api/health').get('status')=='ok':break
        except Exception:continue
    else:return {**finding,'result':'the service did not answer within 90 seconds of the restart'}
    after=runtime(reg['api_base'])
    ok=bool(after and after.get('present'))
    return {**finding,'result':'repaired: now running '+str(after.get('executable')) if ok else 'restarted, and its program file is still not there'}


def selected_driver_app(hermes,run):
    """The CuaDriver.app that carries the driver Hermes selected, from its own status line."""
    try:out=run([hermes,'computer-use','status'],capture_output=True,text=True,timeout=60).stdout
    except (OSError,subprocess.SubprocessError):return None
    for line in out.splitlines():
        if line.startswith('cua-driver: installed at ') and '.app/Contents/MacOS/cua-driver' in line:
            app=Path(line[len('cua-driver: installed at '):].split('.app/Contents/MacOS/cua-driver')[0]+'.app')
            return app if (app/'Contents/MacOS/cua-driver').is_file() else None
    return None


def heal_driver_link(reg,apply,previous,now,run,link=DRIVER_LINK,platform=sys.platform):
    name='driver_app_link'
    if platform!='darwin':return {'fault':name,'found':False,'detail':'not macOS'}
    app=selected_driver_app(reg['hermes'],run)
    if not app:return {'fault':name,'found':None,'detail':'Hermes names no driver app (computer use not installed, or its status could not be read)'}
    link=Path(link)
    if link.is_symlink() and os.readlink(link)==str(app):return {'fault':name,'found':False,'detail':str(app)}
    if link.exists() and not link.is_symlink():
        return {'fault':name,'found':False,'detail':'a real app is installed at '+str(link)+'; left alone'}
    finding={'fault':name,'found':True,'detail':('names '+os.readlink(link)) if link.is_symlink() else 'missing','action':'none'}
    if not apply:return {**finding,'result':'would link '+str(link)+' to '+str(app)}
    if cooling(previous,name,now):return {**finding,'result':'a relink was tried less than %d minutes ago; left for a person'%(COOLDOWN_SECONDS//60)}
    finding.update(action='relink',attempted_at=now)
    temporary=link.with_name(link.name+'.heal-'+str(os.getpid()))
    try:
        if temporary.is_symlink():temporary.unlink()
        os.symlink(app,temporary);os.replace(temporary,link)
    except OSError as error:return {**finding,'result':'could not link: '+error.__class__.__name__}
    return {**finding,'result':'repaired: '+str(link)+' now names '+str(app)}


def heal(state,apply,now=None,api=None,runtime=listener_executable,run=subprocess.run,wait=time.sleep,link=DRIVER_LINK,platform=sys.platform):
    state=Path(state);now=time.time() if now is None else now
    reg=json.loads((state/'paperclip-hermes.json').read_text())
    if reg.get('scope')!='device':raise ValueError('Run on the enrolled work Mac.')
    api=api or (lambda path:http_json(reg['api_base'],path))
    report_file=state/'monitor/heal-latest.json'
    try:previous=json.loads(report_file.read_text())
    except (OSError,ValueError):previous={}
    faults=[]
    for check in (lambda:heal_service(reg,apply,previous,now,api,runtime,run,wait,None,platform),
                  lambda:heal_driver_link(reg,apply,previous,now,run,link,platform)):
        try:faults.append(check())
        except Exception as error:   # one unreadable check must not hide the other
            faults.append({'fault':'check_failed','found':None,'detail':error.__class__.__name__})
    attempts=dict(previous.get('attempts') or {})
    for f in faults:
        if f.get('attempted_at'):attempts[f['fault']]={'at':f['attempted_at'],'result':f.get('result')}
    open_faults=[f for f in faults if f.get('found') and not str(f.get('result','')).startswith('repaired')]
    return {'observed_at':datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(),'applied':bool(apply),
            'healthy':not open_faults,'faults':faults,'attempts':attempts,
            'scope':'Two repairs only: restart the Paperclip service when its program file was removed and no run is live on the instance; '
                    'repoint the macOS CuaDriver.app link at the driver Hermes selected. At most one attempt per fault in %d minutes.'%(COOLDOWN_SECONDS//60)}


def main():
    p=argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--state',type=Path,default=Path.home()/'zenithflow/.workstation')
    p.add_argument('--apply',action='store_true',help='attempt the repairs; without it, only report')
    p.add_argument('--output',type=Path,help='also write the report here (the scheduled job uses monitor/heal-latest.json)')
    a=p.parse_args();state=a.state.expanduser().resolve()
    report=heal(state,a.apply)
    if a.output:
        atomic_json(a.output.expanduser(),report)
        acted=[f for f in report['faults'] if f.get('found')]
        if acted:   # one line per tick that found something; a healthy tick writes no log
            log=state/'logs/stack-heal.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as handle:
                for f in acted:handle.write(report['observed_at']+' '+f['fault']+' '+str(f.get('result'))+'\n')
            log.chmod(0o600)
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['healthy'] else 1)


if __name__=='__main__':main()
