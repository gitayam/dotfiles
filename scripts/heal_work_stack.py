#!/usr/bin/env python3
"""Repair faults that leave the company stack looking healthy and unable to work. Report only by default.

Two faults, each seen on a real machine, each silent until someone needed the thing, and one hold:

- The Paperclip service runs on a program file an upgrade removed (Homebrew replacing Node). It keeps answering
  its health endpoint and cannot start any run. Repair: restart that one service, only when no run is live in
  any company on the instance.
- macOS: /Applications/CuaDriver.app, where the computer-use driver starts its shared daemon, is missing or
  names a build other than the one Hermes selected. Repair: point the link at the selected build. A real app
  there is left alone.
- Hold on low battery, only when the private config.json sets power_hold_below_percent: a Mac on battery under
  that charge sets kanban.max_spawn to 0 in the root Hermes config, which the board's dispatcher reads every
  tick. Running workers finish and nothing new starts; chats are not held (hermes pause would hold those too).
  Back on mains power the previous value is restored. On 2026-12-13 a wave started on mains ran the battery
  down after the charger came off and 18 workers ended "crashed" at 1%.

With --apply a repair is attempted at most once in COOLDOWN_SECONDS for each fault, the hold is re-checked every
run, and every finding and change is written to the report. Nothing else is touched: no model, task, profile or
gateway, and no configuration but that one key.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

from audit_work_paperclip import http_json, listener_executable, write_report

PAPERCLIP_LABEL='ing.paperclip.paperclipai'
DRIVER_LINK=Path('/Applications/CuaDriver.app')
COOLDOWN_SECONDS=1800
LIVE={'running','queued','scheduled_retry'}
POWER_HOLD='monitor/power-hold.json'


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


def power_source(run):
    """The power source and charge that pmset reports, or None when they cannot be read."""
    try:out=run(['/usr/bin/pmset','-g','batt'],capture_output=True,text=True,timeout=10).stdout or ''
    except (OSError,subprocess.SubprocessError):return None
    source=re.search(r"drawing from '([^']+)'",out);charge=re.search(r'(\d{1,3})%',out)
    if not source or not charge:return None
    return {'source':source.group(1),'percent':int(charge.group(1))}


def spawn_cap(hermes,run):
    """kanban.max_spawn of the root Hermes config: an int, None when it is not set, or 'unreadable'."""
    try:r=run([hermes,'config','get','kanban.max_spawn'],capture_output=True,text=True,timeout=60)
    except (OSError,subprocess.SubprocessError):return 'unreadable'
    text=(r.stdout or '').strip()
    if r.returncode:return None if 'not set' in text+(r.stderr or '') else 'unreadable'
    try:return int(text)
    except ValueError:return 'unreadable'


def hold_power(state,reg,apply,run,threshold,now,platform=sys.platform):
    """Hold new board work while the Mac runs on battery under threshold percent; release it on mains power."""
    name='power_low';marker=Path(state)/POWER_HOLD;hermes=reg['hermes']
    try:held=json.loads(marker.read_text())
    except (OSError,ValueError):held=None
    if threshold is None and not held:return {'fault':name,'found':False,'detail':'off: config.json sets no power_hold_below_percent'}
    if platform!='darwin':return {'fault':name,'found':False,'detail':'not macOS'}
    power=power_source(run)
    if not power:
        if held:return {'fault':name,'found':True,'detail':'pmset could not be read','action':'none','result':'holding since '+str(held.get('held_at'))+'; released only once mains power is seen'}
        return {'fault':name,'found':None,'detail':'pmset could not be read'}
    detail='%s, %d%%'%(power['source'],power['percent']);mains=power['source']=='AC Power'
    if held:
        finding={'fault':name,'found':True,'detail':detail,'action':'none'}
        if not mains:return {**finding,'result':'holding since '+str(held.get('held_at'))+': running workers finish, the board starts nothing new'}
        if not apply:return {**finding,'result':'would release the hold: back on mains power'}
        finding['action']='release';current=spawn_cap(hermes,run)
        if current=='unreadable':return {**finding,'result':'could not read kanban.max_spawn; the hold stays'}
        if current!=0:
            marker.unlink()
            return {**finding,'result':'repaired: hold ended; kanban.max_spawn is %s, set by someone during the hold, and left as it is'%current}
        previous=held.get('previous_max_spawn')
        command=[hermes,'config','unset','kanban.max_spawn'] if previous is None else [hermes,'config','set','kanban.max_spawn',str(previous)]
        try:code=run(command,capture_output=True,text=True,timeout=60).returncode
        except (OSError,subprocess.SubprocessError):code=-1
        if code:return {**finding,'result':'could not restore kanban.max_spawn (exit %d); the hold stays'%code}
        marker.unlink()
        return {**finding,'result':'repaired: back on mains power; kanban.max_spawn '+('unset again' if previous is None else 'restored to %s'%previous)}
    if mains or power['percent']>=threshold:return {'fault':name,'found':False,'detail':detail}
    finding={'fault':name,'found':True,'detail':detail+'; holds under %d%%'%threshold,'action':'none'}
    if not apply:return {**finding,'result':'would set kanban.max_spawn to 0: running workers finish, nothing new starts'}
    previous=spawn_cap(hermes,run)
    if previous=='unreadable':return {**finding,'result':'could not read kanban.max_spawn; nothing is held'}
    if previous==0:return {'fault':name,'found':False,'detail':detail+'; kanban.max_spawn is already 0, set by someone else'}
    finding['action']='hold';marker.parent.mkdir(parents=True,exist_ok=True)
    # The record goes first: a hold whose record was lost would never be released.
    write_report(marker,{'held_at':datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(),'percent':power['percent'],
                         'source':power['source'],'previous_max_spawn':previous})
    try:code=run([hermes,'config','set','kanban.max_spawn','0'],capture_output=True,text=True,timeout=60).returncode
    except (OSError,subprocess.SubprocessError):code=-1
    if code:
        marker.unlink()
        return {**finding,'result':'could not set kanban.max_spawn (exit %d); nothing is held'%code}
    return {**finding,'result':'holding: kanban.max_spawn set to 0; running workers finish, nothing new starts until mains power'}


def power_threshold(state):
    try:value=json.loads((Path(state)/'config.json').read_text()).get('power_hold_below_percent')
    except (OSError,ValueError,AttributeError):return None
    return value if isinstance(value,int) and not isinstance(value,bool) and 1<=value<=99 else None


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
                  lambda:heal_driver_link(reg,apply,previous,now,run,link,platform),
                  lambda:hold_power(state,reg,apply,run,power_threshold(state),now,platform)):
        try:faults.append(check())
        except Exception as error:   # one unreadable check must not hide the other
            faults.append({'fault':'check_failed','found':None,'detail':error.__class__.__name__})
    attempts=dict(previous.get('attempts') or {})
    for f in faults:
        if f.get('attempted_at'):attempts[f['fault']]={'at':f['attempted_at'],'result':f.get('result')}
    open_faults=[f for f in faults if f.get('found') and not str(f.get('result','')).startswith('repaired')]
    return {'observed_at':datetime.datetime.fromtimestamp(now,datetime.timezone.utc).isoformat(),'applied':bool(apply),
            'healthy':not open_faults,'faults':faults,'attempts':attempts,
            'scope':'Two repairs and one hold: restart the Paperclip service when its program file was removed and no run is live on the instance; '
                    'repoint the macOS CuaDriver.app link at the driver Hermes selected (at most one attempt per fault in %d minutes); '
                    'when config.json sets power_hold_below_percent, kanban.max_spawn 0 while on battery under it, restored on mains power.'%(COOLDOWN_SECONDS//60)}


def main():
    p=argparse.ArgumentParser(description=__doc__.split('\n')[0])
    p.add_argument('--state',type=Path,default=Path.home()/'zenithflow/.workstation')
    p.add_argument('--apply',action='store_true',help='attempt the repairs; without it, only report')
    p.add_argument('--output',type=Path,help='also write the report here (the scheduled job uses monitor/heal-latest.json)')
    a=p.parse_args();state=a.state.expanduser().resolve()
    report=heal(state,a.apply)
    if a.output:
        write_report(a.output,report)
        acted=[f for f in report['faults'] if f.get('found')]
        if acted:   # one line per tick that found something; a healthy tick writes no log
            log=state/'logs/stack-heal.log';log.parent.mkdir(parents=True,exist_ok=True)
            with log.open('a') as handle:
                for f in acted:handle.write(report['observed_at']+' '+f['fault']+' '+str(f.get('result'))+'\n')
            log.chmod(0o600)
    print(json.dumps(report,indent=2))
    raise SystemExit(0 if report['healthy'] else 1)


if __name__=='__main__':main()
