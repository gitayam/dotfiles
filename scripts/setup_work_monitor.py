#!/usr/bin/env python3
"""Install a read-only macOS company audit every five minutes. Dry run by default.

The job runs a copy of the audit kept in the private state folder, never a file of this checkout: a job that
runs a checkout's file runs whatever branch that checkout is on. Run this again after a merge that changes the
audit; with the job loaded it replaces the copy and leaves the job as it is."""
import argparse
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys

from setup_work_hermes import write

LABEL='io.zenithflow.agent-audit'
MARKER='Managed by dotfiles: read-only company agent audit'
SCRIPTS=('audit_work_paperclip.py',)


def install_scripts(state, names, apply):
    """Copy the scripts a scheduled job runs, and the modules of this folder they import, into <state>/lib."""
    source=Path(__file__).resolve().parent;lib=Path(state)/'lib'
    if apply:lib.mkdir(mode=0o700,parents=True,exist_ok=True)
    for name in names:write(lib/name,(source/name).read_bytes(),apply)
    return lib


def monitor_plist(state, script, python):
    state=Path(state).resolve()
    return {'Label':LABEL,'Comment':MARKER,
            'ProgramArguments':[str(python),str(Path(script).resolve()),'--state',str(state),
                                '--health','--board','zenithflow','--output',str(state/'monitor/paperclip-latest.json')],
            'RunAtLoad':True,'StartInterval':300,'ProcessType':'Background',
            'LowPriorityIO':True,'StandardOutPath':'/dev/null','StandardErrorPath':'/dev/null'}


def check_owned(path):
    path=Path(path)
    if path.is_symlink():raise ValueError('Preserve an existing symlink; reconcile monitor ownership first.')
    if path.exists() and plistlib.loads(path.read_bytes()).get('Comment')!=MARKER:
        raise ValueError('Preserve the unmanaged LaunchAgent; reconcile ownership first.')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',type=Path,default=Path.home()/'zenithflow/.workstation')
    p.add_argument('--apply',action='store_true');a=p.parse_args()
    if sys.platform!='darwin':p.error('This LaunchAgent is for macOS; run the audit directly elsewhere.')
    state=a.state.expanduser().resolve()
    reg=json.loads((state/'paperclip-hermes.json').read_text())
    if reg.get('scope')!='device':raise ValueError('Install on the enrolled work Mac, not the personal relay.')
    target=Path.home()/'Library/LaunchAgents'/f'{LABEL}.plist'
    check_owned(target)
    content=plistlib.dumps(monitor_plist(state,state/'lib'/SCRIPTS[0],sys.executable))
    changed=not target.exists() or target.read_bytes()!=content
    domain='gui/'+str(os.getuid());loaded=subprocess.run(['launchctl','print',domain+'/'+LABEL],capture_output=True).returncode==0
    if loaded and changed:raise ValueError('The managed monitor is loaded with different settings; stop only that monitor before updating.')
    install_scripts(state,SCRIPTS,a.apply)
    write(target,content,a.apply)
    if a.apply and not loaded:
        subprocess.run(['launchctl','bootstrap',domain,str(target)],check=True)
    print(json.dumps({'applied':a.apply,'interval_seconds':300,'report':str(state/'monitor/paperclip-latest.json'),'runs':str(state/'lib'/SCRIPTS[0]),
                     'scope':'Read-only configuration, service, backup and primary-board counts. No release polling, models, task dispatch, recovery or restarts.'}))


if __name__=='__main__':main()
