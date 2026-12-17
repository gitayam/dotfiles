#!/usr/bin/env python3
"""Read-only company Paperclip drift checks; never upgrade or restart a service."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import subprocess
import tempfile
import time
import urllib.parse
import urllib.request


def digest(path):
    try:return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError:return None


CONFIG_VERSION=re.compile(rb'(?m)^_config_version:[ \t]*(\d+)[ \t]*\r?\n?')


def config_fingerprint(path):
    """A role config's exact hash, its hash without Hermes's schema counter, and the counter (None unless there is
    exactly one top-level `_config_version: <whole number>` line)."""
    data=Path(path).read_bytes();found=CONFIG_VERSION.findall(data)
    return (hashlib.sha256(data).hexdigest(),hashlib.sha256(CONFIG_VERSION.sub(b'',data)).hexdigest(),
            int(found[0]) if len(found)==1 else None)


def config_unchanged(path,enrolled):
    """The enrolled bytes exactly, or the same bytes after Hermes's own migration moved its schema counter forward.
    A Hermes update rewrites `_config_version` in every profile; that alone is no change to the role. Any other
    byte, a counter that went back, or an enrolment without the two extra fields keeps the exact-byte rule."""
    exact,core,version=config_fingerprint(path)
    if exact==enrolled.get('config_sha256'):return True
    was=enrolled.get('config_version')
    return (bool(enrolled.get('config_core_sha256')) and core==enrolled['config_core_sha256']
            and type(was) is int and type(version) is int and version>was)


def http_json(base,path):
    parsed=urllib.parse.urlsplit(base)
    if parsed.scheme!='http' or parsed.hostname not in {'localhost','127.0.0.1','::1'} or parsed.username or parsed.password:
        raise ValueError('The company service must be loopback.')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    req=urllib.request.Request(base.rstrip('/')+path,headers={'User-Agent':'Company-Paperclip-Audit/1.0'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect).open(req,timeout=10) as r:return json.load(r)


REVISION=re.compile(r'[0-9a-f]{40}(?:[0-9a-f]{24})?')
PLAIN=re.compile(r'[A-Za-z0-9][A-Za-z0-9._+:-]{0,39}')


def hermes_runtime(home):
    """Installed Hermes revision, when the checkout last moved to it and what moved it. Files only.

    The revision and the time are the checkout's own HEAD and reflog. The version and the
    initiator come from Hermes's update receipt for that exact revision, when one exists.
    """
    home=Path(home);git=home/'hermes-agent/.git'
    scope=('Read from the checkout and its update receipts; a version is shown only when a receipt matches '
           'the installed revision. Installed is not accepted: acceptance is what the qualification receipt names.')
    try:
        head=(git/'HEAD').read_text().strip()
        if head.startswith('ref: '):
            ref=head[5:]
            if not re.fullmatch(r'refs/[A-Za-z0-9._/-]+',ref) or '..' in ref:raise ValueError('Unknown HEAD reference.')
            head=(git/ref).read_text().strip() if (git/ref).is_file() else next(
                line.split()[0] for line in (git/'packed-refs').read_text().splitlines() if line.endswith(' '+ref))
        if not REVISION.fullmatch(head):raise ValueError('Unknown revision.')
    except (OSError,ValueError,StopIteration):
        return {'status':'unverified','scope':scope}
    moved=None
    try:
        for line in (git/'logs/HEAD').read_text().splitlines():
            fields=line.split('\t')[0].split()
            # A checkout of the revision already checked out is logged too; only a real move counts.
            if len(fields)>=4 and fields[0]!=fields[1] and fields[1]==head:moved=int(fields[-2])
    except (OSError,ValueError):moved=None
    plain=lambda value:value if isinstance(value,str) and PLAIN.fullmatch(value) else None
    runtime={'revision':head,'version':None,'last_update':None,'scope':scope,
             'changed_at':datetime.datetime.fromtimestamp(moved,datetime.timezone.utc).isoformat() if moved else None}
    for receipt in sorted((home/'logs/update_receipts').glob('update_*.json')):
        try:
            if receipt.stat().st_size>1<<20:continue
            update=json.loads(receipt.read_text())
            post=update.get('post_update') or {};pre=update.get('pre_update') or {}
            # A later run that found nothing to update has the same revision on both sides: not what moved it.
            if post.get('sha')!=head or pre.get('sha')==head or update.get('outcome')!='success':continue
            runtime['version']=plain(post.get('version'))
            runtime['last_update']={'finished_at':plain(update.get('finished_at')),'from_version':plain(pre.get('version')),
                                    'initiator':plain(update.get('initiator'))}
        except (OSError,ValueError,AttributeError):continue
    return runtime


def collect(state,api=None):
    state=Path(state);reg=json.loads((state/'paperclip-hermes.json').read_text())
    if reg.get('scope')!='device':raise ValueError('Run this on the enrolled company work Mac.')
    api=api or (lambda path:http_json(reg['api_base'],path))
    checks={};contract=reg.get('contract') or {}
    runtime=hermes_runtime(reg['hermes_home']);runtime['accepted_revision']=None
    paths={'runtime_sha256':state/'bin/work-paperclip','intake_sha256':state/'bin/work-orchestrate',
           'graph_module_sha256':state/'lib/work_paperclip_graph.py','native_stage_sha256':Path(contract.get('native_stage_file','/unconfigured-paperclip-source'))}
    for key,path in paths.items():checks[key]=bool(contract.get(key)) and digest(path)==contract[key]
    checks['qualified']=reg.get('qualified') is True
    q=reg.get('qualification') or {};checks['qualification_receipt']=bool(q.get('sha256')) and digest(q.get('file','/unconfigured-qualification'))==q['sha256']
    if checks['qualification_receipt']:
        accepted=json.loads(Path(q['file']).read_text());checks['qualification_contract']=accepted.get('accepted') is True and accepted.get('contract')==contract
        pins=accepted.get('profiles') or {}
        checks['qualification_profiles']=bool(pins) and set(pins)==set(reg['profiles']) and all(
            all(reg['profiles'][role].get(k)==v for k,v in fields.items()) for role,fields in pins.items())
        # A receipt that names the runtime it accepted is held to it; one that names none adds no check.
        named=accepted.get('hermes_runtime') if isinstance(accepted.get('hermes_runtime'),dict) else {}
        if named.get('revision'):
            valid=isinstance(named['revision'],str) and bool(REVISION.fullmatch(named['revision']))
            runtime['accepted_revision']=named['revision'] if valid else 'invalid'
            checks['hermes_runtime_accepted']=valid and named['revision']==runtime.get('revision')
    agents=[]
    for role,p in reg['profiles'].items():
        config=Path(reg['hermes_home'])/'profiles'/role/'config.yaml'
        try:checks[role+'_config']=config_unchanged(config,p);counter=config_fingerprint(config)[2]
        except OSError:checks[role+'_config']=False;counter=None
        checks[role+'_context']=p.get('context',0)>=65536
        a=api('/api/agents/'+p['agent_id']);cfg=a.get('adapterConfig') or {};heartbeat=(a.get('runtimeConfig') or {}).get('heartbeat') or {}
        checks[role+'_binding']=a.get('companyId')==reg['company_id'] and a.get('adapterType')=='hermes_local' and cfg.get('hermesCommand')==str(state/'bin/hermes-paperclip')
        checks[role+'_timers_off']=heartbeat.get('enabled') is False
        checks[role+'_one_run']=heartbeat.get('maxConcurrentRuns')==1
        checks[role+'_available']=a.get('status') in {'idle','running'}
        # What a Paperclip run of this role may take, beside what its profile allows: setup keeps a lower adapter limit.
        limit=cfg.get('maxTurnsPerRun')
        agents.append({'profile':role,'status':a.get('status'),'provider':p.get('provider'),'model':p.get('model'),'max_turns':p.get('max_turns'),
                       'run_turn_limit':limit if type(limit) is int else None,
                       # Hermes's schema counter at enrolment and now: a difference with a passing check is a migration, not drift.
                       'config_version':{'enrolled':p.get('config_version'),'now':counter}})
    live=api('/api/companies/'+reg['company_id']+'/live-runs');live=live.get('items',live) if isinstance(live,dict) else live
    active=[{'id':r['id'],'status':r['status']} for r in live if r['status'] in {'running','queued','scheduled_retry'}]
    package=paths['native_stage_sha256'].parent.parent.parent/'package.json'
    version=json.loads(package.read_text()).get('version') if package.is_file() else None
    return {'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'all_pass':all(checks.values()),'checks':checks,
            'paperclip_version':version,'hermes':runtime,'agents':agents,'active_runs':active,'company_run_queue_idle':not active,
            'scope':'configuration and company run metadata; not a new model/artifact/cancellation qualification or permission to restart; inspect other companies and gateway users separately'}


def latest_stable():
    request=urllib.request.Request('https://api.github.com/repos/paperclipai/paperclip/releases/latest',headers={'User-Agent':'Company-Paperclip-Audit/1.0','Accept':'application/vnd.github+json'})
    with urllib.request.urlopen(request,timeout=15) as r:v=json.load(r)
    if v.get('prerelease') or v.get('draft'):raise ValueError('Expected a stable public release.')
    return {'version':v['tag_name'].removeprefix('v'),'published_at':v['published_at'],'url':v['html_url']}


LSOF='/usr/sbin/lsof' if Path('/usr/sbin/lsof').exists() else 'lsof'


def listener_executable(api_base, run=subprocess.run):
    """The program file of the process that listens on the service's port, as the system names it. A removed file
    keeps its old name there, which is how a service running on an upgraded-away runtime is seen. None when the
    listener or its program cannot be read: that is 'not known', never 'missing'."""
    try:
        port=urllib.parse.urlsplit(api_base).port
        if not port:return None
        found=run([LSOF,'-nP','-iTCP:'+str(port),'-sTCP:LISTEN','-Fp'],capture_output=True,text=True,timeout=10).stdout
        pid=next((line[1:] for line in found.splitlines() if line.startswith('p') and line[1:].isdigit()),None)
        if not pid:return None
        proc=Path('/proc')/pid/'exe'
        if proc.is_symlink():
            name=os.readlink(proc);gone=name.endswith(' (deleted)')
            return {'pid':int(pid),'executable':name[:-len(' (deleted)')] if gone else name,'present':not gone}
        files=run([LSOF,'-a','-p',pid,'-d','txt','-Fn'],capture_output=True,text=True,timeout=10).stdout
        name=next((line[1:] for line in files.splitlines() if line.startswith('n/')),None)
        return {'pid':int(pid),'executable':name,'present':Path(name).exists()} if name else None
    except (OSError,ValueError,subprocess.SubprocessError):return None


def service_health(state, report, api=None, runtime=None):
    """Add service evidence without treating recovery counters as stuck workers."""
    reg=json.loads((Path(state)/'paperclip-hermes.json').read_text())
    served=(runtime or listener_executable)(reg.get('api_base') or '')
    api=api or (lambda path:http_json(reg['api_base'],path))
    health=api('/api/health')
    backup=health.get('databaseBackup') or {}
    report['checks']['service_ready']=health.get('status')=='ok' and (health.get('startupRecovery') or {}).get('phase')=='ready'
    report['checks']['service_version_matches_source']=bool(report['paperclip_version']) and health.get('version')==report['paperclip_version']
    report['checks']['database_backup_healthy']=backup.get('enabled') is True and backup.get('status')=='ok'
    if served:report['checks']['service_runtime_present']=served.get('present') is True
    report['service']={
        'version':health.get('version'),
        'startup_phase':(health.get('startupRecovery') or {}).get('phase'),
        'backup':{'enabled':backup.get('enabled'),'status':backup.get('status'),
                  'age_hours':(backup.get('latestBackup') or {}).get('ageHours')},
        'native_recovery_counts':{k:v for k,v in (health.get('nativeRecovery') or {}).items()
                                  if isinstance(v,int) and not isinstance(v,bool) and v>=0},
        'recovery_scope':'Instance-wide counters can describe historical or other-company work. Reconcile issue/run records before taking action.',
        # The file the running service was started from. An upgrade that removes it leaves the service answering
        # health checks and unable to start any run; a restart with nothing running repairs it.
        'runtime':{'executable':(served or {}).get('executable'),'present':(served or {}).get('present')},
    }
    report['all_pass']=all(report['checks'].values())
    report['scope']+='; running service version, startup and database backup health; recovery counters are advisory'
    return report


SERVICE_LABEL='ing.paperclip.paperclipai'
# A path that names one installed version of a Homebrew formula or cask. The next upgrade of it removes the folder.
VERSIONED_PATH=re.compile(r"[^\s'\":=]*/(?:Cellar|Caskroom)/[^/\s'\"]+/[^/\s'\"]+(?:/[^\s'\"]*)?")


def launcher_health(report, agents=None, label=SERVICE_LABEL):
    """What the service's launchd job starts, and whether that names a version folder an upgrade will remove.

    The managed updater rewrites its launcher with the resolved path of the interpreter that ran it, so an update
    run through a stable link leaves a launcher that names one version. `service_runtime_present` sees the loss
    only afterwards, and the restart that repairs a removed program file cannot work through such a launcher."""
    plist=(Path(agents) if agents else Path.home()/'Library/LaunchAgents')/(label+'.plist')
    try:job=plistlib.loads(plist.read_bytes())
    except (OSError,ValueError,plistlib.InvalidFileException):return report
    arguments=[str(a) for a in (job.get('ProgramArguments') or [])] if isinstance(job,dict) else []
    if not arguments:return report
    launcher=Path(arguments[0]);texts=[' '.join(arguments)]
    try:
        raw=launcher.read_bytes()[:65536]
        if raw.startswith(b'#!'):texts.append(raw.decode(errors='replace'))
    except OSError:pass
    versioned=sorted({m.group(0) for text in texts for m in VERSIONED_PATH.finditer(text)})
    report['checks']['service_launcher_unversioned']=not versioned
    report['launcher']={'job':label,'program':str(launcher),'present':launcher.is_file(),'versioned_paths':versioned}
    report['all_pass']=all(report['checks'].values())
    report['scope']+='; whether what the service job starts names a version folder that an upgrade removes'
    return report


def job_health(state, report, agents=None):
    """Say which script each scheduled job of this setup runs, and whether it is an installed copy that exists.

    A job that runs a file of a repository checkout runs whatever branch that checkout is on: one monitor ran an
    audit up to seven merged pull requests old for a day, without the check added that day, while a session worked on a
    branch there. A job that names a file that is gone runs nothing and, with its output discarded, says so nowhere.
    Read from the LaunchAgents this setup marks as its own; no check is added where there are none."""
    state=Path(state).expanduser().resolve();agents=Path(agents) if agents else Path.home()/'Library/LaunchAgents'
    jobs={}
    for plist in sorted(agents.glob('*.plist')):
        try:job=plistlib.loads(plist.read_bytes())
        except (OSError,ValueError,plistlib.InvalidFileException):continue
        if not isinstance(job,dict) or not str(job.get('Comment') or '').startswith('Managed by dotfiles: '):continue
        # An argument may be one script path or a whole shell line that names one.
        scripts=[word for argument in job.get('ProgramArguments') or [] for word in str(argument).split() if word.endswith('.py')]
        jobs[str(job.get('Label') or plist.stem)]=[
            {'script':script,'installed':Path(script).resolve().is_relative_to(state),'present':Path(script).is_file()} for script in scripts]
    if jobs:
        report['checks']['jobs_run_installed_scripts']=all(s['installed'] and s['present'] for found in jobs.values() for s in found)
        report['jobs']=jobs;report['all_pass']=all(report['checks'].values())
        report['scope']+='; the script each scheduled job runs, which must be a copy in the private state folder'
    return report


def list_models(url):
    """The model names a loopback route lists (GET <url>/models). It lists, never asks a model; it sends the same placeholder
    key zf-status sends and reads no secret. No proxy, no redirect, loopback only."""
    parsed=urllib.parse.urlsplit(url)
    if parsed.scheme!='http' or parsed.hostname not in {'localhost','127.0.0.1','::1'} or parsed.username or parsed.password:
        raise ValueError('A company model route must be loopback.')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    req=urllib.request.Request(url.rstrip('/')+'/models',headers={'User-Agent':'Company-Paperclip-Audit/1.0','Authorization':'Bearer selfhosted'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect).open(req,timeout=8) as r:data=json.load(r)
    return [m.get('id') for m in data.get('data') or [] if isinstance(m,dict)]


def route_health(state, report, fetch=None):
    """Say which model each approved route serves, and fail when one answers with a model other than the one configured.

    On 2026-12-11 server1's administrator replaced its model twice in three hours (the configured model, then another,
    then back). Every board card set to the configured model fell back to the local one, and up to sixteen workers shared
    its two slots on a laptop's battery; nothing reported it, since only zf-status, run by hand, says MODEL MISSING. A route
    that does not answer is listed and not failed: tunnels are off by design on some days. Read-only."""
    state=Path(state).expanduser();cfg=json.loads((state/'config.json').read_text())
    fetch=fetch or list_models;routes={}
    for key,route in sorted((cfg.get('routes') or {}).items()):
        entry={'name':route.get('name') or key,'expected':route.get('model'),'served':None}
        try:
            entry['served']=list(fetch(route['url']))
            entry['status']='serves the configured model' if route.get('model') in entry['served'] else 'serves another model'
        except (OSError,ValueError,KeyError,TypeError) as exc:
            entry['status']='unreachable';entry['error']=type(exc).__name__
        routes[key]=entry
    if routes:
        report['checks']['routes_serve_configured_models']=all(e['status']!='serves another model' for e in routes.values())
        report['routes']=routes;report['all_pass']=all(report['checks'].values())
        report['scope']+='; the model each approved route lists (never asked), failing only when one lists another model'
    return report


# Files the installers copy byte for byte out of this repository, outside the registry's pinned contract (the pinned
# launcher, intake and graph module are checked against the contract instead). Installed path, then its source.
COPIES=(('lib/audit_work_paperclip.py','scripts/audit_work_paperclip.py'),
        ('lib/heal_work_stack.py','scripts/heal_work_stack.py'),
        ('bin/guard_raw_cards.py','scripts/guard_raw_cards.py'),
        ('bin/work_sleep_compensate.py','scripts/work_sleep_compensate.py'),
        ('bin/work-ai','shared/bin/work-ai'),
        ('PAPERCLIP-HERMES.md','docs/company-paperclip.md'))
SKILL_SOURCE='shared/skills/company-orchestration/SKILL.md'
BLOB=re.compile(r'[0-9a-f]{40}')


def blob_id(path):
    """Git's id for a file's bytes, so a copy can be compared with any commit without running git on the copy."""
    data=Path(path).read_bytes();return hashlib.sha1(b'blob %d\0'%len(data)+data).hexdigest()


def copy_health(state, report, repo=None, home=None, run=subprocess.run):
    """Say whether each installed copy equals its source on the repository's default branch, as last fetched.

    A merge changes the source, not the copies: on 2026-12-17 the monitor had run the audit of 2026-12-04 for six days
    and its snapshot lacked the model-route check, and all six copies of the orchestration skill lacked the paragraph
    written after that route was swapped. One copy matched no commit on the default branch at all: the hook every
    Claude Code tool call runs had been installed from a branch nobody pushed, so a refresh from main would have put
    the old hook back. So a copy is `current`, `older` (an earlier version of the default branch: refresh it), or
    `not on the default branch` (a hand edit or another branch: land it before refreshing, or the refresh erases it).
    Git reads only; nothing is fetched, so the answer is as fresh as the last fetch, which the report gives."""
    state=Path(state).expanduser();home=Path(home).expanduser() if home else Path.home()
    reg=json.loads((state/'paperclip-hermes.json').read_text());cfg=json.loads((state/'config.json').read_text())
    repo=Path(repo or cfg.get('dotfiles') or home/'Git/dotfiles').expanduser()
    hh=Path(reg['hermes_home']);skill_homes=[hh,*[hh/'profiles'/role for role in sorted(reg.get('profiles') or {})]]
    pairs=[(state/inst,src) for inst,src in COPIES]
    pairs+=[(h/'skills/autonomous-ai-agents/company-orchestration/SKILL.md',SKILL_SOURCE) for h in skill_homes]
    if cfg.get('workspace'):pairs.append((Path(cfg['workspace'])/'.claude/skills/company-orchestration/SKILL.md',SKILL_SOURCE))
    pairs.append((home/'.claude/skills/company-orchestration/SKILL.md',SKILL_SOURCE))
    pairs=[(inst,src) for inst,src in pairs if inst.is_file()]  # A copy this machine never installed is not judged.
    if not pairs:return report
    env=dict(os.environ,GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
    def git(*args):
        return run(['git','-C',str(repo),*args],capture_output=True,text=True,timeout=20,check=True,
                   stdin=subprocess.DEVNULL,env=env).stdout
    try:
        ref='refs/remotes/origin/HEAD'
        try:commit=git('rev-parse','--verify','--quiet',ref+'^{commit}').strip()
        except subprocess.CalledProcessError:ref='refs/remotes/origin/main';commit=git('rev-parse','--verify','--quiet',ref+'^{commit}').strip()
        sources=sorted({src for _,src in pairs});current={}
        for line in git('ls-tree',commit,'--',*sources).splitlines():
            meta,_,path=line.partition('\t');fields=meta.split()
            if len(fields)==3 and BLOB.fullmatch(fields[2]):current[path]=fields[2]
        history={}
        for src in sources:
            seen={};at=None
            for line in git('log','--format=commit %H','--raw','--no-abbrev','--no-renames','-n','300',commit,'--',src).splitlines():
                if line.startswith('commit '):at=line[7:19]
                elif line.startswith(':') and at:
                    fields=line.split('\t')[0].split()
                    if len(fields)>=4 and BLOB.fullmatch(fields[3]):seen.setdefault(fields[3],at)
            history[src]=seen
        common=Path(git('rev-parse','--git-common-dir').strip())
        fetched=(repo/common if not common.is_absolute() else common)/'FETCH_HEAD'
        age=round((time.time()-fetched.stat().st_mtime)/3600,1) if fetched.is_file() else None
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        report['copies']={'status':'unverified','repository':str(repo),'error':type(exc).__name__}
        report['scope']+='; installed copies could not be compared with the repository'
        return report
    files={}
    for inst,src in pairs:
        blob=blob_id(inst)
        if blob==current.get(src):entry={'source':src,'status':'current'}
        elif blob in history.get(src,{}):entry={'source':src,'status':'older','equals':history[src][blob]}
        else:entry={'source':src,'status':'not on the default branch'}
        files[str(inst)]=entry
    report['copies']={'repository':str(repo),'ref':ref.replace('refs/remotes/',''),'commit':commit[:12],
                      'fetched_hours_ago':age,'files':files}
    report['checks']['installed_copies_current']=all(e['status']=='current' for e in files.values())
    report['all_pass']=all(report['checks'].values())
    report['scope']+='; each installed copy against its source on the default branch as last fetched (never fetches)'
    return report


def write_report(path, report):
    """Replace only the latest private snapshot, including incomplete checks."""
    path=Path(path).expanduser();path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    name=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,prefix='.'+path.name+'.',delete=False) as f:
            name=f.name
            json.dump(report,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
        os.replace(name,path)
    finally:
        if name and os.path.exists(name):os.unlink(name)


def failing_since(previous, report, now):
    """When each failing check began failing, carried forward from the last snapshot.

    The monitor wrote "three checks failing" every five minutes for about 28 hours before anyone read it (2026-12-08),
    and the next reader had to work out from file times how long they had failed. A check failing in the last snapshot
    keeps its start; one the last snapshot shows failing without a start (written before this field) began no later
    than that snapshot; one that passed there, or is new, starts now."""
    previous=previous if isinstance(previous,dict) else {}
    was=previous.get('checks') if isinstance(previous.get('checks'),dict) else {}
    since=previous.get('failing_since') if isinstance(previous.get('failing_since'),dict) else {}
    return {name:(since.get(name) or previous.get('observed_at') or now) if was.get(name) is False else now
            for name,ok in (report.get('checks') or {}).items() if not ok}


def local_time(stamp):
    try:return datetime.datetime.fromisoformat(stamp).astimezone().strftime('%Y-%m-%d %H:%M %Z')
    except (TypeError,ValueError):return 'an unknown time'


def summary(path, now=None):
    """One line for a person or a session start, read from a saved snapshot without running the audit: which checks
    fail and since when, or that the snapshot is missing, incomplete or stale. None when every check passes and the
    snapshot is fresh, so the line appears only when there is something to do."""
    path=Path(path).expanduser();now=now or datetime.datetime.now(datetime.timezone.utc)
    try:snap=json.loads(path.read_text())
    except (OSError,ValueError):return 'Company stack monitor: no readable snapshot at '+str(path)+'; is the audit job installed?'
    if not isinstance(snap,dict):return 'Company stack monitor: the snapshot at '+str(path)+' has an unknown shape.'
    if snap.get('incomplete'):return 'Company stack monitor: the last audit was incomplete ('+str(snap.get('error') or 'no reason given')+').'
    parts=[]
    try:stale=now>datetime.datetime.fromisoformat(snap['fresh_until'])
    except (KeyError,TypeError,ValueError):stale=True
    if stale:parts.append('snapshot stale since '+local_time(snap.get('fresh_until'))+', so the audit job may have stopped')
    checks=snap.get('checks') if isinstance(snap.get('checks'),dict) else {}
    since=snap.get('failing_since') if isinstance(snap.get('failing_since'),dict) else {}
    failing=sorted((k for k,v in checks.items() if not v),key=lambda k:(since.get(k) or '',k))
    if failing:
        parts.append('%d of %d checks failing: '%(len(failing),len(checks))+', '.join(
            k+(' (since '+local_time(since[k])+')' if since.get(k) else '') for k in failing))
    if not parts:return None
    return ('Company stack audit of '+local_time(snap.get('observed_at'))+': '+'; '.join(parts)+
            '. Details: '+str(path)+'; the upkeep notes say what each needs.')


def board_health(state, board, run=subprocess.run, now=None):
    """Use native JSON output; never infer that a held card should be released."""
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}',board):raise ValueError('Invalid board slug.')
    state=Path(state);reg=json.loads((state/'paperclip-hermes.json').read_text())
    cfg=json.loads((state/'config.json').read_text())
    if reg.get('scope')!='device' or cfg.get('scope')!='device' or cfg.get('hermes_home')!=reg.get('hermes_home'):
        raise ValueError('Board checks require the enrolled device profile.')
    if not (Path(reg['hermes_home'])/'kanban/boards'/board/'kanban.db').is_file():
        raise ValueError('The board must already exist; the audit does not create it.')
    env=dict(os.environ,HERMES_HOME=reg['hermes_home'])
    for key in ['HERMES_PROFILE','HERMES_PROFILE_NAME','HERMES_KANBAN_BOARD']:env.pop(key,None)
    result=run([cfg['hermes'],'--profile','default','kanban','--board',board,'list','--json'],
               capture_output=True,text=True,timeout=30,check=True,stdin=subprocess.DEVNULL,env=env)
    rows=json.loads(result.stdout)
    if not isinstance(rows,list):raise ValueError('Unknown native board output shape.')
    counts={};ready=[];now=time.time() if now is None else now
    for row in rows:
        status=row['status'];counts[status]=counts.get(status,0)+1
        if status=='ready' and isinstance(row.get('created_at'),(int,float)):
            ready.append(max(0,now-row['created_at']))
    return {'board':board,'status_counts':counts,
            'oldest_ready_card_age_seconds':round(max(ready),1) if ready else None,
            'scope':'Card age is since creation, not ready transition. Blocked/todo counts are advisory; inspect dependencies and owner decisions before recovery.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state',type=Path,default=Path.home()/'zenithflow/.workstation')
    p.add_argument('--check-releases',action='store_true',help='Read official GitHub stable release metadata; never install it.')
    p.add_argument('--health',action='store_true',help='Also check running version, startup and backup health; recovery counts remain advisory.')
    p.add_argument('--output',type=Path,help='Atomically write a mode-600 latest snapshot, including failed or incomplete checks.')
    p.add_argument('--board',action='append',default=[],help='Also summarize an existing enrolled Hermes board through its native read-only CLI.')
    p.add_argument('--summary',type=Path,metavar='SNAPSHOT',help='Print one line from a saved snapshot (failing checks and since when, '
                   'or that it is stale) and exit 0; runs no audit and prints nothing when all pass. For a session-start hook.')
    a=p.parse_args()
    if a.summary:
        line=summary(a.summary)
        if line:print(line)
        return 0
    try:
        report=collect(a.state)
        if a.health:
            service_health(a.state,report);job_health(a.state,report);launcher_health(report);route_health(a.state,report)
            copy_health(a.state,report)
        if a.board:report['boards']=[board_health(a.state,b) for b in a.board]
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
        report={'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'all_pass':False,
                'incomplete':True,'error':'Enrollment, configuration or service unavailable; inspect private state. No service or task changed.'}
    if a.check_releases:
        try:
            release=latest_stable();report['latest_stable']=release
            report['upgrade_review_needed']=release['version']!=report['paperclip_version']
            report['upgrade_action']='Separate canary, backup/restore and contract acceptance required before changing the live instance.'
        except Exception:report['latest_stable']={'status':'unverified'}
    if a.output:
        try:previous=json.loads(Path(a.output).expanduser().read_text())
        except (OSError,ValueError):previous=None
        report['failing_since']=failing_since(previous,report,report.get('observed_at') or
                                              datetime.datetime.now(datetime.timezone.utc).isoformat())
        report['fresh_until']=(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(minutes=15)).isoformat()
        write_report(a.output,report)
    print(json.dumps(report,indent=2));return 0 if report['all_pass'] else 2


if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,KeyError):raise SystemExit('Audit incomplete: inspect private enrollment/configuration and service availability; no changes made.')
