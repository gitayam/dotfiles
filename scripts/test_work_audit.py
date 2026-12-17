"""Detect drift and preserve active work without exposing adapter environment."""
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest
from audit_work_paperclip import collect,digest,config_fingerprint,service_health,write_report,board_health,hermes_runtime,job_health,launcher_health,route_health,copy_health,blob_id,failing_since,summary,SERVICE_LABEL
from setup_work_monitor import monitor_plist,check_owned,install_scripts,MARKER,SCRIPTS

OLD='a'*40;NEW='b'*40

class Audit(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        files={'runtime_sha256':'bin/work-paperclip','intake_sha256':'bin/work-orchestrate','graph_module_sha256':'lib/work_paperclip_graph.py','native_stage_sha256':'server/dist/routes/issues.js'}
        contract={}
        for k,rel in files.items():
            f=self.root/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('frozen fixture');contract[k]=digest(f)
        contract['native_stage_file']=str(self.root/files['native_stage_sha256'])
        (self.root/'server/package.json').write_text(json.dumps({'version':'2026.1106.0'}))
        cfg=self.root/'hermes/profiles/zf-planner/config.yaml';cfg.parent.mkdir(parents=True);cfg.write_text('synthetic config')
        q=self.root/'qualification.json'
        self.reg={'scope':'device','qualified':True,'contract':contract,'qualification':{'file':str(q),'sha256':digest(q)},'hermes_home':str(self.root/'hermes'),'company_id':'company','profiles':{'zf-planner':{'agent_id':'agent','provider':'server1','model':'synthetic','max_turns':24,'context':262144,'config_sha256':digest(cfg)}}}
        q.write_text(json.dumps({'accepted':True,'contract':contract,'profiles':self.reg['profiles']}))
        self.reg['qualification']['sha256']=digest(q)
        (self.root/'paperclip-hermes.json').write_text(json.dumps(self.reg))
        self.agent={'companyId':'company','status':'idle','adapterType':'hermes_local','adapterConfig':{'hermesCommand':str(self.root/'bin/hermes-paperclip'),'env':{'SYNTHETIC_KEY':'must-not-appear'}},'runtimeConfig':{'heartbeat':{'enabled':False,'maxConcurrentRuns':1}}};self.live=[]
    def api(self,path):return self.live if path.endswith('/live-runs') else self.agent
    def test_active_work_is_reported_without_being_a_failure_or_mutation(self):
        self.live=[{'id':'owned-run','status':'running'}];r=collect(self.root,self.api)
        self.assertTrue(r['all_pass']);self.assertFalse(r['company_run_queue_idle']);self.assertEqual(r['active_runs'],self.live)
        self.assertNotIn('must-not-appear',json.dumps(r))
    def test_changed_runtime_or_profile_fails_the_drift_check(self):
        (self.root/'bin/work-paperclip').write_text('changed');r=collect(self.root,self.api)
        self.assertFalse(r['all_pass']);self.assertFalse(r['checks']['runtime_sha256'])
    def enrol(self,text):
        cfg=self.root/'hermes/profiles/zf-planner/config.yaml';cfg.write_text(text)
        self.reg['profiles']['zf-planner'].update(zip(('config_sha256','config_core_sha256','config_version'),config_fingerprint(cfg)))
        (self.root/'paperclip-hermes.json').write_text(json.dumps(self.reg));return cfg
    def role(self):return collect(self.root,self.api)['checks']['zf-planner_config']
    def test_a_hermes_migration_that_only_moves_the_counter_forward_is_not_a_changed_role(self):
        cfg=self.enrol('model:\n  default: m\n_config_version: 54\nagent:\n  max_turns: 24\n');self.assertTrue(self.role())
        cfg.write_text(cfg.read_text().replace('_config_version: 54','_config_version: 56'))
        self.assertTrue(self.role(),'the schema counter alone moved the role hash')
        agent=collect(self.root,self.api)['agents'][0];self.assertEqual(agent['config_version'],{'enrolled':54,'now':56})
        cfg.write_text(cfg.read_text().replace('max_turns: 24','max_turns: 40'));self.assertFalse(self.role(),'a real change must still fail')
    def test_a_counter_that_went_back_left_or_doubled_keeps_the_exact_byte_rule(self):
        text='model:\n  default: m\n_config_version: 54\nagent:\n  max_turns: 24\n'
        for changed in [text.replace(': 54',': 53'),text.replace('_config_version: 54\n',''),text.replace(': 54',': latest'),
                        text+'_config_version: 60\n',text.replace('_config_version: 54','  _config_version: 56')]:
            cfg=self.enrol(text);cfg.write_text(changed);self.assertFalse(self.role(),changed)
    def test_an_enrolment_from_before_the_counter_fields_stays_exact(self):
        cfg=self.enrol('_config_version: 54\nmodel: m\n')
        for key in ('config_core_sha256','config_version'):del self.reg['profiles']['zf-planner'][key]
        (self.root/'paperclip-hermes.json').write_text(json.dumps(self.reg));self.assertTrue(self.role())
        cfg.write_text('_config_version: 56\nmodel: m\n');self.assertFalse(self.role())
    def test_foreign_agent_and_invalid_gate_are_visible(self):
        self.agent['companyId']='another';self.agent['runtimeConfig']['heartbeat']['enabled']=True
        r=collect(self.root,self.api);self.assertFalse(r['checks']['zf-planner_binding']);self.assertFalse(r['checks']['zf-planner_timers_off'])
    def test_error_state_does_not_hide_behind_matching_fingerprints(self):
        self.agent['status']='error';r=collect(self.root,self.api)
        self.assertFalse(r['all_pass']);self.assertFalse(r['checks']['zf-planner_available'])
    def test_the_adapter_turn_limit_is_reported_beside_the_profile_limit_and_is_not_a_failure(self):
        self.agent['adapterConfig']['maxTurnsPerRun']=16;r=collect(self.root,self.api)
        self.assertEqual([(a['max_turns'],a['run_turn_limit']) for a in r['agents']],[(24,16)]);self.assertTrue(r['all_pass'])
        for unusable in ['16',True,None]:
            self.agent['adapterConfig']['maxTurnsPerRun']=unusable
            self.assertIsNone(collect(self.root,self.api)['agents'][0]['run_turn_limit'])
    def test_missing_registered_role_cannot_report_a_healthy_empty_team(self):
        self.reg['profiles']={};(self.root/'paperclip-hermes.json').write_text(json.dumps(self.reg))
        r=collect(self.root,self.api);self.assertFalse(r['all_pass']);self.assertFalse(r['checks']['qualification_profiles'])
    def install(self,head=NEW,moves=((OLD,NEW,1000),),receipts=()):
        """A synthetic Hermes checkout: HEAD, its reflog and any update receipts."""
        git=self.root/'hermes/hermes-agent/.git';(git/'logs').mkdir(parents=True,exist_ok=True)
        (git/'HEAD').write_text(head+'\n')
        (git/'logs/HEAD').write_text(''.join(f'{old} {new} Tester <t@example.invalid> {at} -0500\tcheckout: moving\n' for old,new,at in moves))
        folder=self.root/'hermes/logs/update_receipts';folder.mkdir(parents=True,exist_ok=True)
        for n,receipt in enumerate(receipts):(folder/f'update_2026010{n}_000000_1_x.json').write_text(json.dumps(receipt))
    def accept(self,**fields):
        q=Path(self.reg['qualification']['file']);q.write_text(json.dumps({**json.loads(q.read_text()),**fields}))
        self.reg['qualification']['sha256']=digest(q);(self.root/'paperclip-hermes.json').write_text(json.dumps(self.reg))
    def receipt(self,sha=NEW,**fields):
        return {'outcome':'success','finished_at':'2026-01-02T03:04:05.000000+00:00','initiator':'desktop',
                'pre_update':{'sha':OLD,'version':'1.2.2'},'post_update':{'sha':sha,'version':'1.2.3'},**fields}
    def test_installed_runtime_is_read_from_the_checkout_and_its_matching_receipt(self):
        # The second reflog line is a checkout of the revision already checked out: it must not move the time.
        # The third receipt is a later run that found nothing to update: it must not replace the real one.
        self.install(moves=((OLD,NEW,1000),(NEW,NEW,2000)),receipts=[self.receipt(sha=OLD,initiator='cli'),self.receipt(),
            self.receipt(initiator='cli',pre_update={'sha':NEW,'version':'1.2.3'})])
        r=collect(self.root,self.api);h=r['hermes']
        self.assertEqual((h['revision'],h['version'],h['changed_at']),(NEW,'1.2.3','1970-01-01T00:16:40+00:00'))
        self.assertEqual(h['last_update'],{'finished_at':'2026-01-02T03:04:05.000000+00:00','from_version':'1.2.2','initiator':'desktop'})
        # A receipt that names no runtime adds no check: the count and the result stay as they were.
        self.assertIsNone(h['accepted_revision']);self.assertNotIn('hermes_runtime_accepted',r['checks']);self.assertTrue(r['all_pass'])
    def test_a_receipt_that_names_its_runtime_fails_once_the_runtime_moves(self):
        self.install();self.accept(hermes_runtime={'revision':NEW})
        r=collect(self.root,self.api);self.assertTrue(r['checks']['hermes_runtime_accepted']);self.assertTrue(r['all_pass'])
        self.install(head=OLD,moves=((OLD,NEW,1000),(NEW,OLD,3000)))
        r=collect(self.root,self.api);self.assertFalse(r['checks']['hermes_runtime_accepted']);self.assertFalse(r['all_pass'])
        self.assertEqual((r['hermes']['revision'],r['hermes']['accepted_revision']),(OLD,NEW))
    def test_an_unreadable_runtime_is_unverified_and_never_satisfies_a_named_revision(self):
        self.assertEqual(collect(self.root,self.api)['hermes']['status'],'unverified')
        for head in ['not-a-revision','ref: refs/heads/../../outside','ref: refs/heads/missing']:
            with self.subTest(head=head):
                self.install(head=head);self.assertEqual(hermes_runtime(self.root/'hermes')['status'],'unverified')
        self.accept(hermes_runtime={'revision':NEW});r=collect(self.root,self.api)
        self.assertFalse(r['checks']['hermes_runtime_accepted']);self.assertFalse(r['all_pass'])
        self.install();self.accept(hermes_runtime={'revision':'PRIVATE'})
        r=collect(self.root,self.api);self.assertFalse(r['checks']['hermes_runtime_accepted'])
        self.assertEqual(r['hermes']['accepted_revision'],'invalid');self.assertNotIn('PRIVATE',json.dumps(r))
    def test_a_branch_checkout_resolves_and_receipt_text_is_never_copied_unchecked(self):
        self.install(head='ref: refs/heads/main',moves=((OLD,NEW,1000),),receipts=[
            self.receipt(initiator='PRIVATE VALUE',finished_at=['PRIVATE'],pre_update={'version':'x'*41}),
            self.receipt(outcome='failed',initiator='cli'),'PRIVATE'])
        git=self.root/'hermes/hermes-agent/.git';(git/'packed-refs').write_text(f'# pack-refs\n{NEW} refs/heads/main\n')
        h=hermes_runtime(self.root/'hermes');self.assertEqual((h['revision'],h['version']),(NEW,'1.2.3'))
        self.assertEqual(h['last_update'],{'finished_at':None,'from_version':None,'initiator':None})
        self.assertNotIn('PRIVATE',json.dumps(h))
        (git/'refs/heads').mkdir(parents=True);(git/'refs/heads/main').write_text(OLD+'\n')
        h=hermes_runtime(self.root/'hermes');self.assertEqual((h['revision'],h['version'],h['changed_at']),(OLD,None,None))
    def health(self):
        return {'status':'ok','version':'2026.1106.0','startupRecovery':{'phase':'ready'},
                'databaseBackup':{'enabled':True,'status':'ok','backupDir':'PRIVATE_PATH',
                                  'latestBackup':{'ageHours':0.5}},
                'nativeRecovery':{'blocked':1,'resuming_session':1,'private':'PRIVATE_VALUE'}}
    def test_historical_instance_recovery_does_not_imply_a_stuck_company_worker(self):
        r=service_health(self.root,collect(self.root,self.api),lambda _:self.health())
        self.assertTrue(r['all_pass']);self.assertTrue(r['company_run_queue_idle'])
        self.assertEqual(r['service']['native_recovery_counts'],{'blocked':1,'resuming_session':1})
        self.assertNotIn('PRIVATE',json.dumps(r))
    def test_a_service_running_on_a_removed_program_fails_while_its_health_endpoint_answers(self):
        gone=lambda _:{'pid':7,'executable':'/removed/by/an/upgrade/bin/node','present':False}
        r=service_health(self.root,collect(self.root,self.api),lambda _:self.health(),gone)
        self.assertTrue(r['checks']['service_ready']);self.assertFalse(r['checks']['service_runtime_present']);self.assertFalse(r['all_pass'])
        self.assertEqual(r['service']['runtime'],{'executable':'/removed/by/an/upgrade/bin/node','present':False})
        here=lambda _:{'pid':7,'executable':sys.executable,'present':True}
        r=service_health(self.root,collect(self.root,self.api),lambda _:self.health(),here)
        self.assertTrue(r['checks']['service_runtime_present']);self.assertTrue(r['all_pass'])
        r=service_health(self.root,collect(self.root,self.api),lambda _:self.health(),lambda _:None)
        self.assertNotIn('service_runtime_present',r['checks'],'an unreadable listener is not known, never missing')
        self.assertEqual(r['service']['runtime'],{'executable':None,'present':None});self.assertTrue(r['all_pass'])
    def test_the_listener_program_is_read_from_the_system_and_a_removed_file_keeps_its_name(self):
        from audit_work_paperclip import listener_executable
        class Out:
            def __init__(self,text):self.stdout=text
        def fake(listing):
            calls=[]
            def run(argv,**_):
                calls.append(argv);return Out('p99999999\nf9\n' if '-sTCP:LISTEN' in argv else listing)
            return run,calls
        run,calls=fake('p99999999\nftxt\nn/gone/bin/node\nftxt\nn/usr/lib/dyld\n')
        self.assertEqual(listener_executable('http://127.0.0.1:3100',run),{'pid':99999999,'executable':'/gone/bin/node','present':False})
        self.assertIn('-iTCP:3100',calls[0]);self.assertEqual(calls[1][-4:],['99999999','-d','txt','-Fn'])
        run,_=fake('p99999999\nftxt\nn'+sys.executable+'\n')
        self.assertTrue(listener_executable('http://127.0.0.1:3100',run)['present'])
        self.assertIsNone(listener_executable('http://127.0.0.1:3100',lambda *a,**k:Out('')))
        self.assertIsNone(listener_executable('http://127.0.0.1',run))
        def broken(*a,**k):raise OSError('no lsof here')
        self.assertIsNone(listener_executable('http://127.0.0.1:3100',broken))
    def test_service_mismatch_recovery_and_backup_fail_independently(self):
        for field,value,check in [('version','other','service_version_matches_source'),
                                  ('startupRecovery',{'phase':'recovering'},'service_ready'),
                                  ('databaseBackup',{'enabled':False},'database_backup_healthy')]:
            with self.subTest(field=field):
                h=self.health();h[field]=value
                r=service_health(self.root,collect(self.root,self.api),lambda _:h)
                self.assertFalse(r['all_pass']);self.assertFalse(r['checks'][check])
    def test_private_snapshot_replaces_symlink_without_touching_target(self):
        target=self.root/'unrelated';target.write_text('preserve')
        out=self.root/'latest.json';out.symlink_to(target)
        write_report(out,{'all_pass':False,'incomplete':True})
        self.assertEqual(target.read_text(),'preserve');self.assertFalse(out.is_symlink())
        self.assertEqual(os.stat(out).st_mode&0o777,0o600)
        self.assertFalse(json.loads(out.read_text())['all_pass'])
    def test_unavailable_enrollment_writes_a_failed_receipt_instead_of_leaving_stale_success(self):
        out=self.root/'latest.json';write_report(out,{'all_pass':True})
        r=subprocess.run([sys.executable,str(Path(__file__).with_name('audit_work_paperclip.py')),
                          '--state',str(self.root/'missing'),'--health','--output',str(out)],capture_output=True,text=True)
        self.assertEqual(r.returncode,2);report=json.loads(out.read_text())
        self.assertFalse(report['all_pass']);self.assertTrue(report['incomplete'])
        self.assertEqual(json.loads(r.stdout),report)
    def test_monitor_has_bounded_read_only_invocation_and_no_release_polling(self):
        p=monitor_plist(self.root,'audit.py',sys.executable)
        self.assertEqual(p['StartInterval'],300);self.assertNotIn('KeepAlive',p)
        self.assertIn('--health',p['ProgramArguments']);self.assertNotIn('--check-releases',p['ProgramArguments'])
        self.assertEqual(p['StandardOutPath'],'/dev/null')
    def test_monitor_preserves_unmanaged_plist_and_symlink(self):
        target=self.root/'monitor.plist';target.write_bytes(plistlib.dumps({'Label':'other'}))
        original=target.read_bytes()
        with self.assertRaises(ValueError):check_owned(target)
        self.assertEqual(target.read_bytes(),original)
        target.write_bytes(plistlib.dumps({'Comment':MARKER}));check_owned(target)
        link=self.root/'link';link.symlink_to(target)
        with self.assertRaises(ValueError):check_owned(link)
    def job(self,agents,label,arguments,comment=MARKER):
        (agents/(label+'.plist')).write_bytes(plistlib.dumps({'Label':label,'Comment':comment,'ProgramArguments':arguments}))
    def test_a_job_passes_only_when_every_script_it_runs_is_a_copy_in_the_state_folder_that_exists(self):
        agents=self.root/'LaunchAgents';agents.mkdir();copy=self.root/'lib/audit.py';copy.write_text('x')
        other=tempfile.TemporaryDirectory();self.addCleanup(other.cleanup);checkout=Path(other.name)/'scripts/audit.py'
        checkout.parent.mkdir();checkout.write_text('x')
        def read():return job_health(self.root,{'checks':{'earlier':True},'all_pass':True,'scope':'s'},agents)
        # Somebody else's job, and a file that is no job at all, are not this setup's to judge.
        self.job(agents,'other.job',['/usr/bin/python3',str(checkout)],comment='someone else');(agents/'broken.plist').write_text('not a plist')
        r=read();self.assertNotIn('jobs_run_installed_scripts',r['checks']);self.assertNotIn('jobs',r);self.assertTrue(r['all_pass'])
        self.job(agents,'ours.audit',['/usr/bin/python3',str(copy),'--state',str(self.root)])
        self.job(agents,'ours.intake',['/bin/sh','-c','/managed/hermes kanban specify --all; /usr/bin/python3 -I '+str(copy)+' --apply'],comment='Managed by dotfiles: company board intake')
        r=read();self.assertTrue(r['checks']['jobs_run_installed_scripts']);self.assertTrue(r['all_pass'])
        self.assertEqual(sorted(r['jobs']),['ours.audit','ours.intake'])
        self.assertEqual(r['jobs']['ours.intake'],[{'script':str(copy),'installed':True,'present':True}])
        # The file of a checkout: whatever branch is checked out there is what runs.
        self.job(agents,'ours.audit',['/usr/bin/python3',str(checkout),'--state',str(self.root)])
        r=read();self.assertFalse(r['checks']['jobs_run_installed_scripts']);self.assertFalse(r['all_pass'])
        self.assertEqual(r['jobs']['ours.audit'],[{'script':str(checkout),'installed':False,'present':True}])
        # A link in the state folder to that file is the same thing.
        link=self.root/'lib/linked.py';link.symlink_to(checkout);self.job(agents,'ours.audit',['/usr/bin/python3',str(link)])
        self.assertFalse(read()['checks']['jobs_run_installed_scripts'])
        # A copy that is gone: the job runs nothing and its output is discarded.
        self.job(agents,'ours.audit',['/usr/bin/python3',str(self.root/'lib/removed.py')])
        r=read();self.assertFalse(r['checks']['jobs_run_installed_scripts'])
        self.assertEqual(r['jobs']['ours.audit'][0]['present'],False)
    def test_a_route_that_serves_another_model_fails_and_one_that_does_not_answer_is_only_listed(self):
        # 2026-12-11: server1's administrator swapped its model twice; cards for the old model fell back to the local one.
        (self.root/'config.json').write_text(json.dumps({'routes':{
            '1':{'name':'Server1','model':'glm-5.3-flash','url':'http://127.0.0.1:1/v1'},
            '2':{'name':'Server2','model':'gpt-oss-120b','url':'http://127.0.0.1:2/v1'},
            'local':{'name':'Local','model':'qwen-local','url':'http://127.0.0.1:3/v1'}}}))
        served={'http://127.0.0.1:1/v1':['glm-5.3-flash'],'http://127.0.0.1:2/v1':['gpt-oss-120b']}
        asked=[]
        def fetch(url):
            asked.append(url)
            if url not in served:raise TimeoutError('the tunnel is off')
            return served[url]
        def read():return route_health(self.root,{'checks':{'earlier':True},'all_pass':True,'scope':'s'},fetch)
        r=read()
        self.assertTrue(r['checks']['routes_serve_configured_models']);self.assertTrue(r['all_pass'])
        self.assertEqual(r['routes']['local'],{'name':'Local','expected':'qwen-local','served':None,'status':'unreachable','error':'TimeoutError'})
        self.assertEqual(sorted(asked),['http://127.0.0.1:1/v1','http://127.0.0.1:2/v1','http://127.0.0.1:3/v1'])
        served['http://127.0.0.1:1/v1']=['qwen4-35b']
        r=read()
        self.assertFalse(r['checks']['routes_serve_configured_models']);self.assertFalse(r['all_pass'])
        self.assertEqual(r['routes']['1'],{'name':'Server1','expected':'glm-5.3-flash','served':['qwen4-35b'],'status':'serves another model'})
        self.assertEqual(r['routes']['2']['status'],'serves the configured model')
        # No routes configured: nothing to judge, no check added.
        (self.root/'config.json').write_text(json.dumps({'routes':{}}))
        r=read();self.assertNotIn('routes_serve_configured_models',r['checks']);self.assertNotIn('routes',r)
    def test_the_route_check_lists_models_from_a_real_loopback_server_and_sends_no_secret(self):
        import http.server,threading
        seen=[]
        class Models(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append((self.path,self.headers.get('Authorization')))
                body=json.dumps({'object':'list','data':[{'id':'qwen4-35b'}]}).encode()
                self.send_response(200);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(body)
            def log_message(self,*a):pass
        server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Models);self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever,daemon=True).start();self.addCleanup(server.shutdown)
        (self.root/'config.json').write_text(json.dumps({'routes':{'1':{'name':'Server1','model':'glm-5.3-flash','url':'http://127.0.0.1:%d/v1'%server.server_port}}}))
        r=route_health(self.root,{'checks':{},'all_pass':True,'scope':'s'})
        self.assertEqual(r['routes']['1']['served'],['qwen4-35b']);self.assertFalse(r['checks']['routes_serve_configured_models'])
        self.assertEqual(seen,[('/v1/models','Bearer selfhosted')])
        # Only loopback: a route elsewhere is not fetched by the audit.
        (self.root/'config.json').write_text(json.dumps({'routes':{'1':{'name':'Far','model':'m','url':'http://192.0.2.1/v1'}}}))
        r=route_health(self.root,{'checks':{},'all_pass':True,'scope':'s'})
        self.assertEqual(r['routes']['1']['status'],'unreachable');self.assertEqual(len(seen),1)
    def test_each_installed_copy_is_current_older_or_not_on_the_default_branch(self):
        # 2026-12-17: the monitor ran a six-day-old audit, six skill copies lacked a merged paragraph, and the installed
        # work-ai hook came from a branch nobody pushed, so a refresh from main would have reverted it.
        repo=self.root/'dotfiles';home=self.root/'home';ws=self.root/'ws'
        env=dict(os.environ,GIT_CONFIG_GLOBAL=os.devnull,GIT_CONFIG_NOSYSTEM='1',GIT_AUTHOR_NAME='t',GIT_AUTHOR_EMAIL='t@localhost',
                 GIT_COMMITTER_NAME='t',GIT_COMMITTER_EMAIL='t@localhost')
        def git(*a):return subprocess.run(['git','-C',str(repo),*a],check=True,capture_output=True,text=True,env=env).stdout.strip()
        def put(rel,text):f=repo/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(text)
        repo.mkdir();git('init','-q')
        for rel in ['scripts/audit_work_paperclip.py','shared/bin/work-ai','shared/skills/company-orchestration/SKILL.md']:put(rel,rel+' v1\n')
        git('add','-A');git('commit','-qm','one');first=git('rev-parse','HEAD')[:12]
        for rel in ['scripts/audit_work_paperclip.py','shared/skills/company-orchestration/SKILL.md']:put(rel,rel+' v2\n')
        git('add','-A');git('commit','-qm','two')
        git('update-ref','refs/remotes/origin/main','HEAD');git('symbolic-ref','refs/remotes/origin/HEAD','refs/remotes/origin/main')
        put('shared/bin/work-ai','pushed nowhere\n')  # the working tree is not the default branch
        (self.root/'config.json').write_text(json.dumps({'workspace':str(ws)}))
        def install(path,text):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text)
        install(self.root/'lib/audit_work_paperclip.py','scripts/audit_work_paperclip.py v1\n')
        install(self.root/'bin/work-ai','from an unpushed branch\n')
        skills=[self.root/'hermes/skills/autonomous-ai-agents/company-orchestration/SKILL.md',
                self.root/'hermes/profiles/zf-planner/skills/autonomous-ai-agents/company-orchestration/SKILL.md',
                ws/'.claude/skills/company-orchestration/SKILL.md',home/'.claude/skills/company-orchestration/SKILL.md']
        for s in skills:install(s,'shared/skills/company-orchestration/SKILL.md v2\n')
        def read():return copy_health(self.root,{'checks':{'earlier':True},'all_pass':True,'scope':'s'},repo=repo,home=home)
        r=read()
        self.assertFalse(r['checks']['installed_copies_current']);self.assertFalse(r['all_pass'])
        files=r['copies']['files'];self.assertEqual(r['copies']['ref'],'origin/HEAD')
        self.assertEqual(files[str(self.root/'lib/audit_work_paperclip.py')],{'source':'scripts/audit_work_paperclip.py','status':'older','equals':first})
        self.assertEqual(files[str(self.root/'bin/work-ai')]['status'],'not on the default branch')
        for s in skills:self.assertEqual(files[str(s)]['status'],'current')
        # Copies this machine never installed (the repair job, the intake guard) are not judged.
        self.assertNotIn(str(self.root/'lib/heal_work_stack.py'),files);self.assertEqual(len(files),2+len(skills))
        # Refreshed from the default branch: every copy current, the check passes.
        install(self.root/'lib/audit_work_paperclip.py','scripts/audit_work_paperclip.py v2\n')
        install(self.root/'bin/work-ai','shared/bin/work-ai v1\n')
        r=read();self.assertTrue(r['checks']['installed_copies_current']);self.assertTrue(r['all_pass'])
        self.assertEqual(blob_id(self.root/'bin/work-ai'),git('rev-parse','HEAD:shared/bin/work-ai'))
        # No repository to compare with: said so, and no check is added.
        r=copy_health(self.root,{'checks':{},'all_pass':True,'scope':'s'},repo=self.root/'missing',home=home)
        self.assertEqual(r['copies']['status'],'unverified');self.assertNotIn('installed_copies_current',r['checks'])
    def test_a_failing_check_keeps_the_time_it_began_failing(self):
        # 2026-12-08: the monitor wrote "three checks failing" for about 28 hours and the reader worked it out from file times.
        t0,t1,t2='2026-12-07T21:35:00+00:00','2026-12-08T02:00:00+00:00','2026-12-08T02:05:00+00:00'
        first={'observed_at':t0,'checks':{'a':False,'b':True}}
        self.assertEqual(failing_since(None,first,t0),{'a':t0})
        first['failing_since']=failing_since(None,first,t0)
        later={'observed_at':t1,'checks':{'a':False,'b':False,'c':True}}
        self.assertEqual(failing_since(first,later,t1),{'a':t0,'b':t1})
        # A snapshot written before this field: the check began failing no later than that snapshot.
        old={'observed_at':t1,'checks':{'a':False,'b':True}}
        self.assertEqual(failing_since(old,{'checks':{'a':False}},t2),{'a':t1})
        # Fixed, then failing again: a new start. An unreadable or incomplete previous snapshot starts everything now.
        self.assertEqual(failing_since({'checks':{'a':True},'failing_since':{'a':t0}},{'checks':{'a':False}},t2),{'a':t2})
        self.assertEqual(failing_since({'incomplete':True},{'checks':{'a':False}},t2),{'a':t2})
        self.assertEqual(failing_since('garbage',{'checks':{'a':False}},t2),{'a':t2})
    def test_the_summary_line_names_failing_checks_and_a_stale_snapshot_and_is_silent_when_all_pass(self):
        import datetime
        snap=self.root/'monitor/latest.json';snap.parent.mkdir()
        now=datetime.datetime(2026,12,17,21,0,tzinfo=datetime.timezone.utc)
        def save(**k):snap.write_text(json.dumps({'observed_at':'2026-12-17T20:55:00+00:00','fresh_until':'2026-12-17T21:10:00+00:00',**k}))
        save(checks={'a':True,'b':True});self.assertIsNone(summary(snap,now))
        save(checks={'a':True,'b':False,'c':False},failing_since={'b':'2026-12-07T21:35:00+00:00','c':'2026-12-17T20:40:00+00:00'})
        line=summary(snap,now)
        self.assertIn('2 of 3 checks failing',line);self.assertLess(line.index('b (since'),line.index('c (since'))
        self.assertNotIn('stale',line);self.assertIn(str(snap),line)
        later=now+datetime.timedelta(hours=2);self.assertIn('stale',summary(snap,later))
        save(checks={'a':True});self.assertIn('stale',summary(snap,later))
        snap.write_text(json.dumps({'incomplete':True,'error':'service unavailable'}));self.assertIn('incomplete',summary(snap,now))
        snap.unlink();self.assertIn('no readable snapshot',summary(snap,now))
        snap.write_text('[]');self.assertIn('unknown shape',summary(snap,now))
        # The command a session-start hook runs: one line, exit 0, no audit (the state folder here enrols nothing).
        save(checks={'a':False})
        script=Path(__file__).resolve().parent/'audit_work_paperclip.py'
        r=subprocess.run([sys.executable,str(script),'--summary',str(snap),'--state',str(self.root/'nowhere')],capture_output=True,text=True)
        self.assertEqual(r.returncode,0);self.assertEqual(len(r.stdout.splitlines()),1);self.assertIn('1 of 1 checks failing: a',r.stdout)
    def test_a_service_launcher_that_names_one_installed_version_fails_before_the_upgrade_that_removes_it(self):
        agents=self.root/'LaunchAgents';agents.mkdir();shim=self.root/'bin/paperclipai'
        def read():return launcher_health({'checks':{'earlier':True},'all_pass':True,'scope':'s'},agents)
        # No such job on this machine: nothing to judge.
        r=read();self.assertNotIn('service_launcher_unversioned',r['checks']);self.assertTrue(r['all_pass'])
        self.job(agents,SERVICE_LABEL,[str(shim),'run','--instance','default'])
        stable="#!/bin/sh\nexport PATH='/opt/homebrew/opt/node/bin':\"$PATH\"\nexec '/opt/homebrew/opt/node/bin/node' '/home/.paperclip/cli/current/node_modules/paperclipai/dist/index.js' \"$@\"\n"
        shim.write_text(stable)
        r=read();self.assertTrue(r['checks']['service_launcher_unversioned']);self.assertTrue(r['all_pass'])
        self.assertEqual(r['launcher'],{'job':SERVICE_LABEL,'program':str(shim),'present':True,'versioned_paths':[]})
        # What the managed updater wrote on 2026-12-04: the interpreter's resolved path, one version of the formula.
        shim.write_text(stable.replace('/opt/homebrew/opt/node/bin','/opt/homebrew/Cellar/node/26.14.0_1/bin'))
        r=read();self.assertFalse(r['checks']['service_launcher_unversioned']);self.assertFalse(r['all_pass'])
        self.assertEqual(r['launcher']['versioned_paths'],['/opt/homebrew/Cellar/node/26.14.0_1/bin','/opt/homebrew/Cellar/node/26.14.0_1/bin/node'])
        # The job itself may name the version, with no shim between.
        shim.write_text(stable);self.job(agents,SERVICE_LABEL,['/usr/local/Cellar/node/26.14.0/bin/node','/srv/index.js'])
        self.assertFalse(read()['checks']['service_launcher_unversioned'])
        # A compiled launcher is not read as text, and a launcher that is gone is reported, not guessed at.
        self.job(agents,SERVICE_LABEL,[str(shim)]);shim.write_bytes(b'\xcf\xfa\xed\xfe /opt/homebrew/Cellar/x/1/bin')
        self.assertTrue(read()['checks']['service_launcher_unversioned'])
        shim.unlink();r=read();self.assertTrue(r['checks']['service_launcher_unversioned']);self.assertFalse(r['launcher']['present'])
    def test_the_monitor_s_copy_is_written_only_on_apply_and_runs_with_no_checkout_beside_it(self):
        state=self.root/'state';state.mkdir()
        self.assertEqual(install_scripts(state,SCRIPTS,False),state/'lib');self.assertFalse((state/'lib').exists())
        lib=install_scripts(state,SCRIPTS,True);source=Path(__file__).resolve().parent
        for name in SCRIPTS:
            self.assertEqual((lib/name).read_bytes(),(source/name).read_bytes());self.assertEqual(os.stat(lib/name).st_mode&0o777,0o600)
        env={k:v for k,v in os.environ.items() if k!='PYTHONPATH'}
        r=subprocess.run([sys.executable,'-B',str(lib/SCRIPTS[0]),'--help'],capture_output=True,text=True,cwd=self.root,env=env)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(monitor_plist(state,lib/SCRIPTS[0],sys.executable)['ProgramArguments'][1],str((lib/SCRIPTS[0]).resolve()))
    def test_native_board_counts_do_not_emit_private_task_content_or_release_holds(self):
        home=self.root/'hermes';db=home/'kanban/boards/zenithflow/kanban.db';db.parent.mkdir(parents=True);db.touch()
        (self.root/'config.json').write_text(json.dumps({'scope':'device','hermes_home':str(home),'hermes':'/synthetic/hermes'}))
        def run(argv,**kwargs):
            self.assertEqual(argv[-3:],['zenithflow','list','--json']);self.assertEqual(kwargs['env']['HERMES_HOME'],str(home))
            return subprocess.CompletedProcess(argv,0,json.dumps([
                {'status':'blocked','body':'PRIVATE_BODY','title':'PRIVATE_TITLE','created_at':1},
                {'status':'ready','body':'PRIVATE_BODY','created_at':80}]))
        report=board_health(self.root,'zenithflow',run,now=100)
        self.assertEqual(report['status_counts'],{'blocked':1,'ready':1})
        self.assertEqual(report['oldest_ready_card_age_seconds'],20)
        self.assertNotIn('PRIVATE',json.dumps(report))
        for board in ['missing','../zenithflow']:
            with self.assertRaises(ValueError):board_health(self.root,board,run)

if __name__=='__main__':unittest.main()
