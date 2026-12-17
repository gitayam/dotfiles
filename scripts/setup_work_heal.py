#!/usr/bin/env python3
"""Install, or with --remove take away, a macOS job that runs heal_work_stack.py --apply every ten minutes.
Dry run by default. The job repairs two faults and, when config.json asks for it, holds new board work on low
battery, only as that script describes; read its report first.

The job runs copies kept in the private state folder, never files of this checkout. Run this again after a merge
that changes the repair script or the audit it imports; with the job loaded it replaces the copies only."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from setup_work_hermes import write
from setup_work_monitor import install_scripts

LABEL='io.zenithflow.stack-heal'
MARKER='Managed by dotfiles: idle-only company stack repair'
INTERVAL=600
# The repair script and the one module of this folder it imports.
SCRIPTS=('heal_work_stack.py','audit_work_paperclip.py')


def heal_plist(state, script, python):
    state=Path(state).resolve()
    return {'Label':LABEL,'Comment':MARKER,
            'ProgramArguments':[str(python),str(Path(script).resolve()),'--state',str(state),'--apply',
                                '--output',str(state/'monitor/heal-latest.json')],
            'EnvironmentVariables':{'PATH':'/usr/bin:/bin:/usr/sbin:/sbin'},
            'RunAtLoad':True,'StartInterval':INTERVAL,'ProcessType':'Background',
            'LowPriorityIO':True,'StandardOutPath':'/dev/null','StandardErrorPath':'/dev/null'}


def check_owned(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('Preserve an existing symlink; reconcile ownership of the heal job first.')
    if path.exists() and plistlib.loads(path.read_bytes()).get('Comment')!=MARKER:
        raise ValueError('Preserve the unmanaged LaunchAgent; reconcile ownership first.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path,default=Path.home()/'zenithflow/.workstation')
    p.add_argument('--apply',action='store_true');p.add_argument('--remove',action='store_true');a=p.parse_args()
    if sys.platform!='darwin':p.error('This LaunchAgent is for macOS; run heal_work_stack.py from a timer elsewhere.')
    state=a.state.expanduser().resolve()
    reg=json.loads((state/'paperclip-hermes.json').read_text())
    if reg.get('scope')!='device':raise ValueError('Install on the enrolled work Mac, not the personal relay.')
    target=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist'
    check_owned(target)
    domain='gui/'+str(os.getuid());loaded=subprocess.run(['launchctl','print',domain+'/'+LABEL],capture_output=True).returncode==0
    if a.remove:
        if a.apply:
            if loaded:subprocess.run(['launchctl','bootout',domain+'/'+LABEL],check=True)
            if target.exists():target.unlink()
        print(json.dumps({'applied':a.apply,'removed':a.apply and True,'was_loaded':loaded,'plist':str(target)}));return
    content=plistlib.dumps(heal_plist(state,state/'lib'/SCRIPTS[0],sys.executable))
    changed=not target.exists() or target.read_bytes()!=content
    if loaded and changed:raise ValueError('The managed heal job is loaded with different settings; remove it (--remove --apply) before updating.')
    install_scripts(state,SCRIPTS,a.apply)
    write(target,content,a.apply)
    if a.apply and not loaded:
        subprocess.run(['launchctl','bootstrap',domain,str(target)],check=True)
    print(json.dumps({'applied':a.apply,'interval_seconds':INTERVAL,'report':str(state/'monitor/heal-latest.json'),'log':str(state/'logs/stack-heal.log'),'runs':str(state/'lib'/SCRIPTS[0]),
                     'scope':'Restarts the Paperclip service only when its program file was removed and no run is live on the instance; repoints the CuaDriver.app link. '
                             'One attempt per fault in 30 minutes. With power_hold_below_percent in config.json, kanban.max_spawn 0 on battery under it, '
                             'restored on mains power. No models, tasks, profiles or gateway.'}))


if __name__=='__main__':main()
