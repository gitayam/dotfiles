"""Company route and configuration regression checks; no network or real home writes."""
import hashlib
import importlib.machinery
import importlib.util
import os
import sys
import io
from contextlib import redirect_stdout
import json
import subprocess
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

import setup_work_hermes as setup
import setup_work_desktop as desktop
from setup_work_hermes import hermes_config, SLOTS, write, paperclip_context, repair_paperclip_shim, company_shell_text, model_policy, existing_tailscale_cli
from setup_work_desktop import desktop_config, ui_readiness, worker_config

loader=importlib.machinery.SourceFileLoader('work_ai',str(Path(__file__).parents[1]/'shared/bin/work-ai'))
spec=importlib.util.spec_from_loader(loader.name,loader)
ai=importlib.util.module_from_spec(spec);loader.exec_module(ai)
ROUTES={key:dict(name=key,url=f'http://127.0.0.1:{port}/v1',model=model,context=ctx)
        for key,port,model,ctx in [('local',8080,'gemma-4-26b-a4b',131072),
          ('1',8001,'glm-5.3-flash',262144),('2',8002,'openai/gpt-oss-120b',49152)]}
CFG=dict(routes=ROUTES,scope='workspace',workspace='/tmp/company',enterprise_org='test-org')
PRIVATE='company/.workstation/config.json'
# A fallback entry carries its own address and key (Hermes's fallback resolver does not read providers:).
FB=lambda key:{'provider':{'1':'server1','2':'server2'}.get(key,key),'model':ROUTES[key]['model'],
               'base_url':ROUTES[key]['url'],'api_key':'selfhosted','api_mode':'chat_completions'}
ROOT='hermes/config.yaml'
DECOMPOSE=[('absent',{}),('on',{'kanban_auto_decompose':True}),('off',{'kanban_auto_decompose':False})]


def private_config(root,**extra):
    return dict(workspace=str(root/'company'),hermes_home=str(root/'hermes'),scope='device',
                enterprise_org='test-org',routes=ROUTES,decide_url='http://127.0.0.1:8137',**extra)


def planned_writes(script,root,private,args=(),which=lambda name:None):
    """Run a setup script's main() without --apply; return what it would write, by path under root."""
    source=root/'private.json';source.write_text(json.dumps(private));planned={}
    def record(path,content,apply,mode=0o600):
        planned[str(Path(path).relative_to(root))]=content.encode() if isinstance(content,str) else content
    # JSON is valid YAML: standing in for PyYAML keeps this suite on the standard library.
    serializer=types.SimpleNamespace(safe_load=json.loads,
        safe_dump=lambda data,sort_keys=True:json.dumps(data,sort_keys=sort_keys))
    with patch.dict(sys.modules,{'yaml':serializer}),patch.object(Path,'home',return_value=root/'home'),\
         patch.object(setup.shutil,'which',side_effect=which),patch.object(setup,'write',record),\
         patch.object(desktop,'write',record),patch.object(sys,'argv',['setup','--from-config',str(source),*args]),\
         redirect_stdout(io.StringIO()):
        script.main()
    return planned


class WorkRoutes(unittest.TestCase):
    def test_decomposition_input_defaults_on_and_off_changes_one_value(self):
        workspace=Path('/tmp/company');existing=lambda:{'kanban':{'max_in_progress':9},'approvals':{'mode':'off'}}
        default=hermes_config(existing(),ROUTES,workspace,company_roles=True)
        # Serialized, so a moved key counts as a change to the written file.
        self.assertEqual(json.dumps(hermes_config(existing(),ROUTES,workspace,company_roles=True,auto_decompose=True)),json.dumps(default))
        off=hermes_config(existing(),ROUTES,workspace,company_roles=True,auto_decompose=False)
        self.assertIs(default['kanban']['auto_decompose'],True)
        self.assertIs(off['kanban']['auto_decompose'],False)
        off['kanban']['auto_decompose']=True
        self.assertEqual(json.dumps(off),json.dumps(default))
        self.assertIs(desktop_config({'kanban':{'auto_decompose':False}})['kanban']['auto_decompose'],False)
        for bad in ['false','off',0,1,None,[]]:
            with self.assertRaisesRegex(ValueError,'kanban_auto_decompose must be true or false'):
                model_policy(dict(routes=ROUTES,kanban_auto_decompose=bad))
            with self.assertRaisesRegex(ValueError,'kanban_auto_decompose must be true or false'):
                hermes_config({},ROUTES,workspace,auto_decompose=bad)

    def test_sleep_compensate_input_validates_and_prints_the_per_board_follow_up(self):
        # Off by default and on refresh without the key: nothing is printed and nothing changes.
        for cfg in [{}, {'kanban_sleep_compensate': False}]:
            self.assertIsNone(setup.sleep_compensate_notice(cfg))
        notice = setup.sleep_compensate_notice({'kanban_sleep_compensate': True})
        self.assertIn('setup_work_sleep_compensate.py', notice)
        self.assertIn('--board <board> --apply', notice)
        for bad in ['true', 'yes', 1, None, []]:
            with self.assertRaisesRegex(ValueError, 'kanban_sleep_compensate must be true or false'):
                model_policy(dict(routes=ROUTES, kanban_sleep_compensate=bad))
        model_policy(dict(routes=ROUTES, kanban_sleep_compensate=True))   # accepted

    def test_local_model_switch_is_explicit_and_survives_a_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            local=lambda writes:json.loads(writes[PRIVATE])['routes']['local']
            kept=planned_writes(setup,root,private_config(root))   # saved Gemma, no flag: kept
            self.assertEqual(local(kept)['model'],'gemma-4-26b-a4b')
            switched=planned_writes(setup,root,private_config(root),['--local-model','qwen'])
            self.assertEqual((local(switched)['model'],local(switched)['name']),('qwen4-35b-a3b','Work Mac Qwen'))
            self.assertEqual(local(switched)['url'],'http://127.0.0.1:8080/v1')
            self.assertEqual(planned_writes(setup,root,json.loads(switched[PRIVATE])),switched)
            back=planned_writes(setup,root,json.loads(switched[PRIVATE]),['--local-model','gemma'])
            self.assertEqual(local(back)['model'],'gemma-4-26b-a4b')
            self.assertIn('qwen4-35b-a3b',switched[ROOT].decode())
        self.assertIn('zf-qwen',setup.NAMES)

    def test_decomposition_input_survives_a_refresh_and_changes_only_the_root_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            runs={key:planned_writes(setup,root,private_config(root,**extra)) for key,extra in DECOMPOSE}
            self.assertNotIn('kanban_auto_decompose',json.loads(runs['absent'][PRIVATE]))
            self.assertIs(json.loads(runs['off'][PRIVATE])['kanban_auto_decompose'],False)
            # A refresh starts from the private config the previous run saved.
            self.assertEqual(planned_writes(setup,root,json.loads(runs['off'][PRIVATE])),runs['off'])
            changed=lambda key:{path for path in set(runs[key])|set(runs['absent']) if runs[key].get(path)!=runs['absent'].get(path)}
            self.assertEqual(changed('on'),{PRIVATE})
            self.assertEqual(changed('off'),{PRIVATE,ROOT})
            off=json.loads(runs['off'][ROOT]);self.assertIs(off['kanban']['auto_decompose'],False)
            off['kanban']['auto_decompose']=True
            self.assertEqual(json.dumps(off).encode(),runs['absent'][ROOT])
            with self.assertRaisesRegex(ValueError,'kanban_auto_decompose must be true or false'):
                planned_writes(setup,root,private_config(root,kanban_auto_decompose='false'))

    def test_role_profiles_are_generated_identically_whatever_the_decomposition_input_says(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved={key:planned_writes(setup,root,private_config(root,**extra)) for key,extra in DECOMPOSE}
            # The Desktop step reads the root config and the skill the first step installed.
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved['off'][path])
            runs={key:planned_writes(desktop,root,json.loads(run[PRIVATE])) for key,run in saved.items()}
            self.assertEqual(runs['off'],runs['absent']);self.assertEqual(runs['on'],runs['absent'])
            for role in desktop.ROLES:
                self.assertIs(json.loads(runs['off'][f'hermes/profiles/{role}/config.yaml'])['kanban']['auto_decompose'],True)
            self.assertIs(json.loads(runs['off'][ROOT])['kanban']['auto_decompose'],False)

    def test_limit_inputs_default_to_today_and_raise_only_the_root_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            runs={key:planned_writes(setup,root,private_config(root,**extra))
                  for key,extra in [('absent',{}),
                                    ('raised',{'kanban_max_in_progress':16,'kanban_max_in_progress_per_profile':8})]}
            self.assertNotIn('kanban_max_in_progress',json.loads(runs['absent'][PRIVATE]))
            self.assertEqual(json.loads(runs['raised'][PRIVATE])['kanban_max_in_progress'],16)
            self.assertEqual(json.loads(runs['raised'][PRIVATE])['kanban_max_in_progress_per_profile'],8)
            # A refresh starts from the private config the previous run saved.
            self.assertEqual(planned_writes(setup,root,json.loads(runs['raised'][PRIVATE])),runs['raised'])
            changed=lambda key:{path for path in set(runs[key])|set(runs['absent'])
                                if runs[key].get(path)!=runs['absent'].get(path)}
            self.assertEqual(changed('raised'),{PRIVATE,ROOT})
            raised=json.loads(runs['raised'][ROOT])
            self.assertEqual(raised['kanban']['max_in_progress'],16)
            self.assertEqual(raised['kanban']['max_in_progress_per_profile'],8)
            raised['kanban']['max_in_progress']=2;raised['kanban']['max_in_progress_per_profile']=1
            self.assertEqual(json.dumps(raised).encode(),runs['absent'][ROOT])

    def test_limit_inputs_refuse_anything_but_a_whole_number_from_one_to_thirty_two(self):
        workspace=Path('/tmp/company')
        for bad in ['16',0,-1,33,True,False,2.5,None,[],{}]:
            for name in ['kanban_max_in_progress','kanban_max_in_progress_per_profile']:
                message=f'{name} must be a whole number from 1 to 32'
                with self.assertRaisesRegex(ValueError,message):
                    model_policy(dict(routes=ROUTES,**{name:bad}))
                with self.assertRaisesRegex(ValueError,message):
                    hermes_config({},ROUTES,workspace,**{name:bad})

    def test_role_profiles_are_generated_identically_whatever_the_limit_inputs_say(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved={key:planned_writes(setup,root,private_config(root,**extra))
                   for key,extra in [('absent',{}),
                                     ('raised',{'kanban_max_in_progress':16,'kanban_max_in_progress_per_profile':8})]}
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved['raised'][path])
            runs={key:planned_writes(desktop,root,json.loads(run[PRIVATE])) for key,run in saved.items()}
            self.assertEqual(runs['raised'],runs['absent'])
            for role in desktop.ROLES:
                role_cfg=json.loads(runs['raised'][f'hermes/profiles/{role}/config.yaml'])
                self.assertEqual(role_cfg['kanban']['max_in_progress'],2)
                self.assertEqual(role_cfg['kanban']['max_in_progress_per_profile'],1)

    def test_server_names_preserve_legacy_routes_and_explicit_child_limits(self):
        cfg=hermes_config({'delegation':{'max_iterations':7,'max_concurrent_children':2}},ROUTES,Path('/tmp/company'))
        for old,new in [('z1','server1'),('z2','server2')]:
            self.assertEqual(cfg['providers'][old]['base_url'],cfg['providers'][new]['base_url'])
            self.assertEqual(cfg['providers'][old]['models'],cfg['providers'][new]['models'])
        self.assertEqual(cfg['delegation']['max_iterations'],7)
        self.assertEqual(cfg['delegation']['max_concurrent_children'],2)
        self.assertEqual(cfg['delegation']['oneshot_max_children'],6)
        self.assertEqual(cfg['delegation']['max_spawn_depth'],1)
        self.assertTrue(cfg['delegation']['worktree_isolation'])
        self.assertNotIn('subagent_auto_approve',cfg['delegation'])
        local=hermes_config({},ROUTES,Path('/tmp/company'),delegation_model='local')
        self.assertEqual(local['delegation']['provider'],'local')
        for bad in ['2','unknown',[]]:
            with self.assertRaises(ValueError):model_policy(dict(routes=ROUTES,delegation_model=bad))

    def test_new_and_legacy_cli_aliases_pin_every_claude_model_tier(self):
        cfg=dict(CFG,claude='/approved/claude')
        for alias,key in [('zf-server1','1'),('zf-z1','1'),('zf-server2','2'),('zf-z2','2'),('zf-local','local'),('zf-qwen','local')]:
            # Not at a terminal, so zf-qwen keeps Claude Code without asking.
            with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',[alias]),patch.object(ai.os,'execve',side_effect=RuntimeError('captured')) as run,\
                 patch.object(ai.sys.stdin,'isatty',return_value=False),patch.dict(os.environ,{},clear=False):
                os.environ.pop('ZF_HARNESS',None)
                with self.assertRaisesRegex(RuntimeError,'captured'):ai.main()
            env=run.call_args.args[2]
            self.assertEqual(env['ANTHROPIC_BASE_URL'],ROUTES[key]['url'].removesuffix('/v1'))
            self.assertEqual(env['CLAUDE_CODE_SUBAGENT_MODEL'],ROUTES[key]['model'])
            self.assertEqual(env['CLAUDE_CODE_SUBAGENT_MODEL_FORCE'],'1')
            self.assertIsNone(ai.check_claude(cfg,env))
        for route,key in [('server1','1'),('server2','2'),('1','1'),('2','2')]:
            with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',['zf-zq',route,'synthetic']),patch.object(ai,'request',return_value={'choices':[{'message':{'content':'ok'}}]}) as req,redirect_stdout(io.StringIO()):
                self.assertEqual(ai.main(),0)
            self.assertEqual(req.call_args.args[1]['model'],ROUTES[key]['model'])

    def test_harness_homes_point_only_at_the_local_route(self):
        import tomllib
        route=dict(ROUTES['local'],name='Work Mac Qwen',model='qwen4-35b-a3b')
        files=setup.harness_files(route,Path('/w/.workstation'))
        oc=json.loads(files[Path('/w/.workstation/harness/opencode/config/opencode/opencode.json')])
        self.assertEqual((oc['model'],oc['small_model'],oc['enabled_providers']),('local/qwen4-35b-a3b','local/qwen4-35b-a3b',['local']))
        self.assertEqual(list(oc['provider']),['local'])
        self.assertEqual(oc['provider']['local']['options']['baseURL'],'http://127.0.0.1:8080/v1')
        self.assertEqual((oc['share'],oc['autoupdate']),('disabled',False))
        vibe=tomllib.loads(files[Path('/w/.workstation/harness/vibe/config.toml')])
        self.assertEqual([p['api_base'] for p in vibe['providers']],['http://127.0.0.1:8080/v1'])
        self.assertEqual((vibe['active_model'],vibe['allowed_models']),('local',['qwen4-35b-a3b']))
        for flag in ['enable_telemetry','enable_update_checks','enable_auto_update','enable_builtin_models',
                     'experimental_enable_remote_plugins','experimental_enable_mistral_mcp_connector']:
            self.assertIs(vibe[flag],False,flag)
        self.assertIs(vibe['experiments']['enable'],False)
        self.assertEqual(set(vibe['utility_models'].values()),{'local'})
        self.assertEqual(vibe['models'][0]['max_context_length'],131072)
        # The model is told what it is and where the session's settings live.
        self.assertIn('You are qwen4-35b-a3b',files[Path('/w/.workstation/harness/vibe/AGENTS.md')])
        self.assertIn('/w/.workstation/harness/vibe/config.toml',files[Path('/w/.workstation/harness/vibe/AGENTS.md')])
        self.assertIn('You are qwen4-35b-a3b',files[Path('/w/.workstation/harness/opencode/config/opencode/AGENTS.md')])
        dsh=files[Path('/w/.workstation/harness/dsh/local-only.patch.yml')]
        self.assertIn('baseURL: "http://127.0.0.1:8080/v1"',dsh)
        self.assertIn('    model: "qwen4-35b-a3b"',dsh)
        for row in ['session-telemetry-otel','otel','llm-deepseek','web-search-deepseek','plugin-manager','session-log-deepseek']:
            self.assertIn(f'- id: {row}\n  disabled: true\n',dsh)
        self.assertIn('desktop-product-telemetry',files[Path('/w/.workstation/harness/dsh/local-only-web.patch.yml')])
        # Thinking levels the server accepts, and compaction sized for the window.
        model=oc['provider']['local']['models']['qwen4-35b-a3b']
        self.assertEqual(model['variants']['off'],{'reasoningEffort':'none'})
        self.assertEqual(set(model['variants']),{'off','low','high','xhigh'})
        self.assertEqual(model['limit']['input']+model['limit']['output'],131072)
        self.assertEqual((vibe['models'][0]['thinking_levels'],vibe['models'][0]['temperature']),(['off','low','high','xhigh'],1.0))
        self.assertNotIn('medium',dsh);self.assertIn('supportsReasoningEffort: true',dsh);self.assertIn('headroomTokens: 8192',dsh)
        self.assertIn('provider: local',files[Path('/w/.workstation/harness/dsh/local-only-acp.patch.yml')])
        self.assertEqual(oc['permission'],{'bash':'ask','external_directory':'ask','webfetch':'ask','websearch':'deny'})

    def test_zf_qwen_harness_choice(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);bins={}
            for name in ['claude','opencode','vibe']:
                bins[name]=root/'bin'/name;bins[name].parent.mkdir(exist_ok=True);bins[name].write_text('');bins[name].chmod(0o700)
            for rel in ['opencode/config/opencode/opencode.json','vibe/config.toml','dsh/local-only.patch.yml','dsh/local-only-web.patch.yml']:
                f=root/'company/.workstation/harness'/rel;f.parent.mkdir(parents=True,exist_ok=True);f.write_text('x')
            cfg=dict(CFG,workspace=str(root/'company'),claude=str(bins['claude']),
                     harnesses={'opencode':str(bins['opencode']),'vibe':str(bins['vibe']),'dsh':str(root/'absent/dsh')})
            def launch(argv,tty=False,answers=(),env=None):
                # stdout is redirected first, so the isatty patch lands on the stream main() sees.
                with redirect_stdout(io.StringIO()),patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',argv),\
                     patch.object(ai.os,'execve',side_effect=RuntimeError('captured')) as run,\
                     patch.object(ai.sys.stdin,'isatty',return_value=tty),patch.object(ai.sys.stdout,'isatty',return_value=tty),\
                     patch('builtins.input',side_effect=list(answers)),\
                     patch.dict(os.environ,{'OPENAI_API_KEY':'personal','VIBE_HOME':'/personal','OPENCODE_CONFIG':'/personal',**(env or {})}):
                    os.environ.pop('ZF_HARNESS',None) if not env else None
                    with self.assertRaisesRegex(RuntimeError,'captured'):ai.main()
                return run.call_args.args
            # A person at a terminal picks from the menu; Enter keeps Claude Code.
            cmd,argv,env=launch(['zf-qwen'],tty=True,answers=['2'])
            self.assertEqual((cmd,argv),(str(bins['opencode']),[str(bins['opencode']),'--standalone']))
            self.assertEqual(env['XDG_CONFIG_HOME'],str(root/'company/.workstation/harness/opencode/config'))
            self.assertNotIn('OPENAI_API_KEY',env);self.assertNotIn('OPENCODE_CONFIG',env)
            cmd,argv,env=launch(['zf-qwen'],tty=True,answers=['nine','4'])
            self.assertEqual(cmd,str(bins['vibe']))
            self.assertEqual((env['VIBE_HOME'],env['ZF_LOCAL_API_KEY'],env['VIBE_TEST_DISABLE_KEYRING']),(str(root/'company/.workstation/harness/vibe'),'selfhosted','1'))
            cmd,argv,env=launch(['zf-qwen'],tty=True,answers=[''])
            self.assertEqual((cmd,env['ANTHROPIC_MODEL']),(str(bins['claude']),'gemma-4-26b-a4b'))
            trim='--disallowedTools='+','.join(ai.LOCAL_CLAUDE_DISALLOWED)
            self.assertEqual(argv,[str(bins['claude']),trim])
            self.assertIn('WebSearch',trim);self.assertNotIn('Agent,',trim)
            # Named on the command line or in ZF_HARNESS: no menu, arguments pass through.
            cmd,argv,env=launch(['zf-qwen','--harness','oc','/some/repo'])
            self.assertEqual(argv,[str(bins['opencode']),'--standalone','/some/repo'])
            cmd,argv,env=launch(['zf-qwen','-p','fix it'],env={'ZF_HARNESS':'mistral-vibe'})
            self.assertEqual(argv,[str(bins['vibe']),'-p','fix it'])
            # Scripts and agents keep Claude Code; zf-local never asks.
            cmd,argv,env=launch(['zf-qwen','-p','fix it'],tty=True)
            self.assertEqual(argv,[str(bins['claude']),trim,'-p','fix it'])
            cmd,argv,env=launch(['zf-local'],tty=True)
            self.assertEqual(cmd,str(bins['claude']))
            # DeepSeek Harness: the web page by default, headless when asked, its patches either way.
            bins['dsh']=root/'bin/dsh';bins['dsh'].write_text('');cfg['harnesses']['dsh']=str(bins['dsh'])
            home=root/'company/.workstation/harness/dsh'
            cmd,argv,env=launch(['zf-qwen'],tty=True,answers=['3'])
            self.assertEqual(argv,[str(bins['dsh']),'web','--patch',str(home/'local-only.patch.yml'),'--patch',str(home/'local-only-web.patch.yml')])
            self.assertEqual((env['DSH_HOME'],env['LOCAL_LLM_API_KEY'],env['DSH_TELEMETRY_MODE']),(str(home),'selfhosted','DISABLED'))
            cmd,argv,env=launch(['zf-qwen','--harness','deepseek','headless','fix it'])
            self.assertEqual(argv,[str(bins['dsh']),'headless','--patch',str(home/'local-only.patch.yml'),'fix it'])
            # --yolo: each harness's own no-prompt switch, wherever the flag sits, and the menu still asks which.
            (home/'no-approval.patch.yml').write_text('x')
            yolo={'claude':['--dangerously-skip-permissions',trim],'opencode':['--standalone','--auto'],'vibe':['--auto-approve'],
                  'dsh':['web','--patch',str(home/'local-only.patch.yml'),'--patch',str(home/'local-only-web.patch.yml'),
                         '--patch',str(home/'no-approval.patch.yml')]}
            for choice,name in [('1','claude'),('2','opencode'),('3','dsh'),('4','vibe')]:
                cmd,argv,env=launch(['zf-qwen','--yolo'],tty=True,answers=[choice])
                self.assertEqual(argv,[str(bins[name]),*yolo[name]],name)
            cmd,argv,env=launch(['zf-qwen','--harness','opencode','run','fix it','--yolo'])
            self.assertEqual(argv,[str(bins['opencode']),'--standalone','run','--auto','fix it'])
            cmd,argv,env=launch(['zf-qwen','--dangerously-skip-permissions','--harness','dsh','headless','fix it'])
            self.assertEqual(argv[-3:],['--patch',str(home/'no-approval.patch.yml'),'fix it'])
            cmd,argv,env=launch(['zf-local','--yolo','-p','x'])
            self.assertEqual(argv,[str(bins['claude']),'--dangerously-skip-permissions',trim,'-p','x'])
            # The organization servers keep every tool.
            cmd,argv,env=launch(['zf-server1','-p','x'])
            self.assertEqual(argv,[str(bins['claude']),'-p','x'])
            # DeepSeek Harness over Agent Client Protocol, for a terminal or editor client.
            (home/'local-only-acp.patch.yml').write_text('x')
            cmd,argv,env=launch(['zf-qwen','--harness','dsh','acp'])
            self.assertEqual(argv,[str(bins['dsh']),'acp','--patch',str(home/'local-only.patch.yml'),'--patch',str(home/'local-only-acp.patch.yml')])
            cmd,argv,env=launch(['zf-qwen','--harness','vibe','-p','--','--yolo'])   # after `--` it is text
            self.assertEqual(argv,[str(bins['vibe']),'-p','--','--yolo'])
            # --offline: Claude Code's own sandbox; OpenCode and Vibe wrapped whole; dsh's wrapper first on PATH.
            cmd,argv,env=launch(['zf-qwen','--offline','--harness','claude','-p','x'])
            self.assertEqual(argv[:2],[str(bins['claude']),trim])
            settings=json.loads(argv[2].split('=',1)[1])
            self.assertEqual(settings['sandbox']['network'],{'allowedDomains':[],'strictAllowlist':True})
            self.assertIs(settings['sandbox']['allowUnsandboxedCommands'],False)
            for name in ['opencode','vibe']:
                cmd,argv,env=launch(['zf-qwen','--offline','--harness',name])
                self.assertEqual((cmd,argv[:2],argv[3]),('/usr/bin/sandbox-exec',['sandbox-exec','-p'],str(bins[name])))
                self.assertIn('(deny network-outbound)',argv[2])
            shim=Path(tmp)/'home/.local/libexec/zf-dsh-netshim/sandbox-exec';shim.parent.mkdir(parents=True);shim.write_text('');shim.chmod(0o700)
            with patch.object(ai,'DSH_NET_SHIM',shim.parent):
                cmd,argv,env=launch(['zf-qwen','--offline','--harness','dsh','headless','x'])
            self.assertEqual(cmd,str(bins['dsh']));self.assertTrue(env['PATH'].startswith(str(shim.parent)+':'))
            cmd,argv,env=launch(['zf-qwen','--harness','vibe'])        # not asked for: unchanged
            self.assertEqual(cmd,str(bins['vibe']))
            cfg['harnesses']['dsh']=str(root/'absent/dsh')
            for bad,message in [(['zf-qwen','--harness','dsh'],'not installed'),(['zf-qwen','--harness','gemini'],'Unknown harness'),
                                (['zf-qwen','--harness'],'needs a name')]:
                with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',bad):
                    with self.assertRaisesRegex(ai.LauncherError,message):ai.main()

    def test_existing_tailscale_cli_is_opt_in_and_preserves_other_installations(self):
        with tempfile.TemporaryDirectory() as tmp:
            h=Path(tmp);app=h/'Tailscale App/Contents/MacOS/Tailscale';app.parent.mkdir(parents=True)
            app.write_text('#!/bin/sh\nprintf "%s\\n" "$0" "$@"\n');app.chmod(0o755)
            path=h/'.local/bin/tailscale'
            existing_tailscale_cli(h,False,app)
            self.assertFalse(path.exists())
            existing_tailscale_cli(h,True,app)
            self.assertFalse(path.is_symlink())
            self.assertEqual(subprocess.check_output([str(path),'status','--json'],text=True).splitlines(),[str(app),'status','--json'])
            existing_tailscale_cli(h,True,app)
            self.assertFalse(list(path.parent.glob('*.backup.*')))
            path.unlink();path.write_text('unmanaged CLI')
            existing_tailscale_cli(h,True,app)
            self.assertEqual(path.read_text(),'unmanaged CLI')
            path.unlink();path.symlink_to(h/'missing-executable')
            existing_tailscale_cli(h,True,app)
            self.assertEqual(path.readlink(),h/'missing-executable')

    def test_native_tailscale_symlink_is_repaired_with_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            h=Path(tmp);app=h/'Tailscale';app.write_text('native application stays unchanged')
            path=h/'.local/bin/tailscale';path.parent.mkdir(parents=True);path.symlink_to(app)
            existing_tailscale_cli(h,False,app);self.assertTrue(path.is_symlink())
            existing_tailscale_cli(h,True,app)
            self.assertFalse(path.is_symlink());self.assertEqual(app.read_text(),'native application stays unchanged')
            backups=list(path.parent.glob('tailscale.backup.*'));self.assertEqual(len(backups),1);self.assertTrue(backups[0].is_symlink())

    def test_role_step_limits_change_only_the_named_role_and_survive_a_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved={key:planned_writes(setup,root,private_config(root,**extra))
                   for key,extra in [('absent',{}),('raised',{'role_max_turns':{'zf-developer':40}})]}
            self.assertNotIn('role_max_turns',json.loads(saved['absent'][PRIVATE]))
            self.assertEqual(json.loads(saved['raised'][PRIVATE])['role_max_turns'],{'zf-developer':40})
            # A refresh starts from the private config the previous run saved.
            self.assertEqual(planned_writes(setup,root,json.loads(saved['raised'][PRIVATE])),saved['raised'])
            # The first step writes no role profile, so only the private config differs there.
            self.assertEqual({path for path in saved['raised'] if saved['raised'][path]!=saved['absent'].get(path)},{PRIVATE})
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved['raised'][path])
            runs={key:planned_writes(desktop,root,json.loads(run[PRIVATE])) for key,run in saved.items()}
            turns=lambda key,role:json.loads(runs[key][f'hermes/profiles/{role}/config.yaml'])['agent']['max_turns']
            self.assertEqual([turns('absent',role) for role in sorted(desktop.ROLES)],[16,16,16])
            self.assertEqual(turns('raised','zf-developer'),40)
            for role in ['zf-planner','zf-reviewer']:
                self.assertEqual(runs['raised'][f'hermes/profiles/{role}/config.yaml'],runs['absent'][f'hermes/profiles/{role}/config.yaml'])

    def test_role_budget_warning_ratio_writes_every_role_and_survives_a_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved={key:planned_writes(setup,root,private_config(root,**extra))
                   for key,extra in [('absent',{}),('early',{'role_budget_warning_ratio':0.75})]}
            self.assertNotIn('role_budget_warning_ratio',json.loads(saved['absent'][PRIVATE]))
            self.assertEqual(json.loads(saved['early'][PRIVATE])['role_budget_warning_ratio'],0.75)
            self.assertEqual(planned_writes(setup,root,json.loads(saved['early'][PRIVATE])),saved['early'])
            self.assertEqual({path for path in saved['early'] if saved['early'][path]!=saved['absent'].get(path)},{PRIVATE})
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved['early'][path])
            runs={key:planned_writes(desktop,root,json.loads(run[PRIVATE])) for key,run in saved.items()}
            for role in desktop.ROLES:
                absent=json.loads(runs['absent'][f'hermes/profiles/{role}/config.yaml'])
                early=json.loads(runs['early'][f'hermes/profiles/{role}/config.yaml'])
                self.assertNotIn('budget_warning_ratio',absent['agent'])
                self.assertEqual(early['agent']['budget_warning_ratio'],0.75)
                early['agent'].pop('budget_warning_ratio')
                self.assertEqual(early,absent)

    def test_role_budget_warning_ratio_refuses_bad_input(self):
        workspace=Path('/tmp/company')
        self.assertIsNone(setup.role_budget_warning_ratio({}))
        self.assertIsNone(desktop.role_budget_warning_ratio({}))
        self.assertEqual(setup.role_budget_warning_ratio({'role_budget_warning_ratio':0.75}),0.75)
        self.assertNotIn('budget_warning_ratio',worker_config({},ROUTES,workspace,'local')['agent'])
        self.assertEqual(worker_config({},ROUTES,workspace,'local',budget_warning_ratio=0.75)['agent']['budget_warning_ratio'],0.75)
        for bad in [True,0.3,1.0,'0.75',0.96]:
            with self.assertRaisesRegex(ValueError,'role_budget_warning_ratio must be a number from 0.5 to 0.95'):
                setup.role_budget_warning_ratio({'role_budget_warning_ratio':bad})
            with self.assertRaisesRegex(ValueError,'role_budget_warning_ratio must be a number from 0.5 to 0.95'):
                model_policy(dict(routes=ROUTES,role_budget_warning_ratio=bad))

    def test_route_request_timeouts_change_only_the_named_route_and_survive_a_refresh(self):
        # 2026-12-24: server1 queued requests for up to 118 s before its first byte; calls past the fixed 120 s
        # failed, and each card moved to the slower local model until it ended (a board card is one turn).
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved={key:planned_writes(setup,root,private_config(root,**extra))
                   for key,extra in [('absent',{}),('raised',{'route_request_timeout_seconds':{'1':300}})]}
            self.assertNotIn('route_request_timeout_seconds',json.loads(saved['absent'][PRIVATE]))
            self.assertEqual(json.loads(saved['raised'][PRIVATE])['route_request_timeout_seconds'],{'1':300})
            # A refresh starts from the private config the previous run saved.
            self.assertEqual(planned_writes(setup,root,json.loads(saved['raised'][PRIVATE])),saved['raised'])
            timeouts=lambda cfg:{name:p['request_timeout_seconds'] for name,p in cfg['providers'].items()}
            self.assertEqual(timeouts(json.loads(saved['absent'][ROOT])),
                             {'local':120,'server1':120,'server2':120,'z1':120,'z2':120})
            self.assertEqual(timeouts(json.loads(saved['raised'][ROOT])),
                             {'local':120,'server1':300,'server2':120,'z1':300,'z2':120})
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved['absent'][path])
            runs={key:planned_writes(desktop,root,json.loads(run[PRIVATE])) for key,run in saved.items()}
            for role in desktop.ROLES:
                role_cfg=lambda key:json.loads(runs[key][f'hermes/profiles/{role}/config.yaml'])
                self.assertEqual(timeouts(role_cfg('absent')),{'local':120,'server1':120,'server2':120,'z1':120,'z2':120})
                self.assertEqual(timeouts(role_cfg('raised')),{'local':120,'server1':300,'server2':120,'z1':300,'z2':120})
                # Nothing else in a role changes, so an absent input leaves the pinned bytes as they were.
                raised,absent=role_cfg('raised'),role_cfg('absent')
                for cfg in (raised,absent):
                    for p in cfg['providers'].values():p.pop('request_timeout_seconds')
                self.assertEqual(raised,absent)

    def test_managed_commands_win_over_another_copy_first_on_path(self):
        # 2026-12-26: PATH found a global npm paperclipai two releases older than the managed copy before
        # ~/.local/bin, so the private config depended on the shell setup was run from.
        stray=lambda name:'/stray/bin/'+name
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();managed=root/'home/.local/bin'
            commands=lambda run:(lambda cfg:(cfg['paperclip'],cfg['harnesses']['vibe']))(json.loads(run[PRIVATE]))
            # Without a managed copy, the first on PATH is still used.
            self.assertEqual(commands(planned_writes(setup,root,private_config(root),which=stray)),
                             ('/stray/bin/paperclipai','/stray/bin/vibe'))
            managed.mkdir(parents=True)
            for name in ['paperclipai','vibe']:
                (managed/name).write_text('#!/bin/sh\n');(managed/name).chmod(0o755)
            self.assertEqual(commands(planned_writes(setup,root,private_config(root),which=stray)),
                             (str(managed/'paperclipai'),str(managed/'vibe')))
            # A managed path that is not executable does not count.
            (managed/'vibe').chmod(0o644)
            self.assertEqual(commands(planned_writes(setup,root,private_config(root),which=stray))[1],'/stray/bin/vibe')

    def test_route_request_timeouts_refuse_anything_but_known_routes_and_whole_seconds(self):
        workspace=Path('/tmp/company')
        self.assertEqual(setup.route_request_timeouts(dict(routes=ROUTES)),{})
        self.assertEqual(json.dumps(hermes_config({},ROUTES,workspace)),json.dumps(hermes_config({},ROUTES,workspace,request_timeouts={})))
        for bad in [{'1':29},{'1':1801},{'1':'300'},{'1':True},{'1':300.0},{'1':None},{'z1':300},{'server1':300},[],'300',None]:
            with self.assertRaisesRegex(ValueError,'route_request_timeout_seconds must map known routes'):
                model_policy(dict(routes=ROUTES,route_request_timeout_seconds=bad))
            if isinstance(bad,dict):
                with self.assertRaisesRegex(ValueError,'route_request_timeout_seconds must map known routes'):
                    hermes_config({},ROUTES,workspace,request_timeouts=bad)
        self.assertEqual(worker_config({},ROUTES,workspace,'1',request_timeouts={'local':240})['providers']['local']['request_timeout_seconds'],240)

    def test_role_step_limits_win_over_a_profile_value_and_refuse_bad_input(self):
        workspace=Path('/tmp/company')
        kept=worker_config({'agent':{'max_turns':24}},ROUTES,workspace,'local')
        self.assertEqual(kept['agent']['max_turns'],24)
        self.assertEqual(worker_config({'agent':{'max_turns':24}},ROUTES,workspace,'local',max_turns=40)['agent']['max_turns'],40)
        self.assertEqual(desktop.role_max_turns(dict(routes=ROUTES)),{})
        for bad in [{'zf-developer':7},{'zf-developer':101},{'zf-developer':'40'},{'zf-developer':True},
                    {'zf-developer':40.0},{'developer':40},[],'40',None]:
            with self.assertRaisesRegex(ValueError,'role_max_turns must map known roles'):
                model_policy(dict(routes=ROUTES,role_max_turns=bad))

    def test_roles_can_refuse_catalog_default_plugins_and_lazy_installs(self):
        # 2026-12-07 to 12-17: Hermes enabled four catalog defaults in every role (a mobile connector, QQ and
        # Weixin gateways, a Gemini provider), none requested; each install changed the pinned role config.
        workspace=Path('/tmp/company')
        existing={'agent':{'max_turns':24},'_default_plugins_installed':['google','hermes-mobile-app-connector','qqbot','weixin'],
                  'plugins':{'enabled':['google','hermes-mobile-app-connector','qqbot','weixin'],'disabled':['spotify']},
                  'security':{'redact_secrets':True}}
        kept=worker_config(existing,ROUTES,workspace,'local')
        self.assertEqual(kept['plugins'],existing['plugins']);self.assertNotIn('allow_lazy_installs',kept['security'])
        refused=worker_config(existing,ROUTES,workspace,'local',refuse_plugins=True)
        self.assertIs(refused['security']['allow_lazy_installs'],False);self.assertIs(refused['security']['redact_secrets'],True)
        self.assertEqual(refused['plugins']['enabled'],[])
        self.assertEqual(refused['plugins']['disabled'],['google','hermes-mobile-app-connector','qqbot','spotify','weixin'])
        self.assertEqual(refused['_default_plugins_installed'],existing['_default_plugins_installed'])  # Hermes's own record stays
        self.assertEqual(existing['plugins']['enabled'][0],'google')  # the caller's dict is not changed
        # A second refresh writes the same bytes, so a re-enrolled role keeps its pin.
        again=worker_config(refused,ROUTES,workspace,'local',refuse_plugins=True)
        self.assertEqual(json.dumps(again),json.dumps(refused))
        for bad in ['true',1,None,[]]:
            with self.assertRaisesRegex(ValueError,'role_refuse_plugins must be true or false'):
                model_policy(dict(routes=ROUTES,role_refuse_plugins=bad))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved=planned_writes(setup,root,private_config(root,role_refuse_plugins=True))
            self.assertIs(json.loads(saved[PRIVATE])['role_refuse_plugins'],True)
            self.assertEqual(planned_writes(setup,root,json.loads(saved[PRIVATE])),saved)

    def test_the_low_battery_hold_setting_is_checked_and_kept_across_a_refresh(self):
        # Read by heal_work_stack.py: on battery under this charge the board starts nothing new.
        for bad in ['30',0,100,30.5,True,[]]:
            with self.assertRaisesRegex(ValueError,'power_hold_below_percent must be a whole number'):
                model_policy(dict(routes=ROUTES,power_hold_below_percent=bad))
        model_policy(dict(routes=ROUTES,power_hold_below_percent=30))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved=planned_writes(setup,root,private_config(root,power_hold_below_percent=30))
            self.assertEqual(json.loads(saved[PRIVATE])['power_hold_below_percent'],30)
            self.assertEqual(planned_writes(setup,root,json.loads(saved[PRIVATE])),saved)

    def test_role_prompt_names_personal_repositories_and_the_direction_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            saved=planned_writes(setup,root,private_config(root))
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved[path])
            runs=planned_writes(desktop,root,json.loads(saved[PRIVATE]))
            for role in desktop.ROLES:
                prompt=runs[f'hermes/profiles/{role}/SOUL.md'].decode()
                self.assertIn('Personal repositories: ~/Git.',prompt)
                self.assertIn('/.workstation/REPOSITORIES.md lists every checkout',prompt)
                self.assertIn('DIRECTION.md, AGENTS.md and CLAUDE.md',prompt)
                self.assertIn('settle a question from them and from the card before\nblocking',prompt)

    def test_task_assignments_keep_independent_fallbacks_and_worker_budgets(self):
        policy={'role_models':{'zf-planner':'1'},
                'auxiliary_models':{'title_generation':'local','review':'1'},'routes':ROUTES}
        roles,aux=model_policy(policy)
        cfg=worker_config({'agent':{'max_turns':24}},ROUTES,Path('/tmp/company'),roles['zf-planner'],aux)
        self.assertEqual(cfg['model']['provider'],'server1')
        self.assertEqual(cfg['agent']['max_turns'],24)
        self.assertEqual(cfg['auxiliary']['title_generation']['provider'],'local')
        self.assertEqual(cfg['auxiliary']['title_generation']['fallback_chain'],[FB('1')])
        self.assertEqual(cfg['auxiliary']['review']['provider'],'server1')
        self.assertEqual(cfg['auxiliary']['review']['fallback_chain'],[FB('local')])
        self.assertEqual(cfg['auxiliary']['vision']['fallback_chain'],[])
        self.assertEqual(cfg['delegation']['provider'],'server1')

    def test_task_policy_rejects_short_context_unverified_vision_and_typos(self):
        for policy in [{'role_models':{'zf-planner':'2'}},
                       {'role_models':{'zf-plannner':'1'}},
                       {'auxiliary_models':{'vision':'1'}},
                       {'auxiliary_models':{'review':'openrouter'}},
                       {'auxiliary_models':{'typo':'local'}},
                       {'auxiliary_models':[]},
                       {'role_models':{'zf-reviewer':[]}}]:
            with self.assertRaises(ValueError):model_policy(dict(routes=ROUTES,**policy))

    def test_unattended_roles_keep_approval_policy_and_usable_tools(self):
        policy={'mode':'off','single_query_mode':'ask','deny':['sentinel']}
        cfg=worker_config({'approvals':policy},ROUTES,Path('/tmp/company'),'local')
        self.assertEqual(cfg['approvals'],policy)
        self.assertNotIn('code_execution',cfg['platform_toolsets']['cli'])
        self.assertTrue({'terminal','file','kanban','skills'}.issubset(cfg['platform_toolsets']['cli']))
        self.assertIn('code_execution',hermes_config({},ROUTES,Path('/tmp/company'))['platform_toolsets']['cli'])
        self.assertEqual(cfg['fallback_providers'],[FB('1')])
        self.assertEqual(cfg['agent']['run_budget_seconds'],900)
        self.assertEqual(cfg['agent']['max_turns'],16)
        custom=worker_config({'agent':{'run_budget_seconds':300,'max_turns':8}},ROUTES,Path('/tmp/company'),'local')
        self.assertEqual(custom['agent']['run_budget_seconds'],300)
        self.assertEqual(custom['agent']['max_turns'],8)

    def test_company_shell_selects_managed_cli_after_brew_and_preserves_user_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp);managed=home/'.local/bin';managed.mkdir(parents=True)
            brew=home/'brew';brew.mkdir()
            for folder,result in [(managed,'managed'),(brew,'brew')]:
                exe=folder/'hermes';exe.write_text('#!/bin/sh\necho '+result+'\n');exe.chmod(0o700)
            original=f'export PATH="{brew}:$PATH"\n# user setting\n'
            configured=company_shell_text(original)
            shell=home/'shell.zsh';shell.write_text(configured)
            run=subprocess.run(['zsh','-f','-c','source "$1"; hermes','_',str(shell)],
                env=dict(os.environ,HOME=str(home)),capture_output=True,text=True)
            self.assertEqual(run.stdout.strip(),'managed')
            self.assertIn('# user setting',configured)
            self.assertEqual(company_shell_text(configured),configured)
            changed=company_shell_text(configured+'# later user setting\n')
            self.assertIn('# later user setting',changed)
            self.assertEqual(changed.count('# >>> company managed launchers >>>'),1)

    def test_backend_setup_does_not_imply_desktop_plugins_are_enabled(self):
        self.assertEqual(ui_readiness({})['desktop_plugins'],'action-required')
        confirmed=ui_readiness({},True)
        self.assertEqual(confirmed['desktop_plugins'],'user-confirmed')
        self.assertEqual(ui_readiness(confirmed)['desktop_plugins'],'user-confirmed')
        self.assertEqual(confirmed['browser_plugins'],'check-per-browser')

    def test_desktop_listener_is_private_and_keeps_gateway_settings(self):
        cfg=desktop_config({'webapp':{'host':'0.0.0.0','public_url':'https://example.invalid'},
                            'gateway':{'max_concurrent_sessions':2}})
        self.assertEqual(cfg['webapp'],{'enabled':True,'host':'127.0.0.1','port':9120,'public_url':''})
        self.assertEqual(cfg['gateway']['max_concurrent_sessions'],2)
        self.assertTrue(cfg['gateway']['multiplex_profiles'])

    def test_native_binary_is_not_treated_as_a_shell_shim(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'cli';path.write_bytes(b'\x00\xff\xfe\x80')
            repair_paperclip_shim(path,path,True)
            self.assertEqual(path.read_bytes(),b'\x00\xff\xfe\x80')

    def test_paperclip_stale_node_pin_repaired_without_replacing_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            h=Path(tmp);shim=h/'paperclip';node=h/'node'
            shim.write_text('#!/bin/sh\nexec /opt/homebrew/Cellar/node/0/bin/node company-cli "$@"\n');shim.chmod(0o700)
            node.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n');node.chmod(0o700)
            self.assertNotEqual(subprocess.run([str(shim),'--version'],capture_output=True).returncode,0)
            repair_paperclip_shim(shim,node,False)
            self.assertNotEqual(subprocess.run([str(shim),'--version'],capture_output=True).returncode,0)
            repair_paperclip_shim(shim,node,True)
            result=subprocess.run([str(shim),'--version'],capture_output=True,text=True)
            self.assertEqual(result.returncode,0)
            self.assertEqual(result.stdout.strip(),'company-cli --version')
            self.assertIn('Cellar/node/0',next(h.glob('paperclip.backup.*')).read_text())

    def test_paperclip_uses_company_context_and_refuses_route_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'context.json';p.write_text(json.dumps(paperclip_context(
                {'company_id':'12345678-1234-1234-1234-123456789abc'},'http://127.0.0.1:13100')))
            cfg=dict(CFG,paperclip='/private/cli',paperclip_context=str(p),
                     paperclip_api_base='http://127.0.0.1:13100')
            argv=ai.paperclip_args(cfg,['agent','list','--json'])
            self.assertEqual(argv[-6:],['--context',str(p),'--profile','company',
                                       '--api-base','http://127.0.0.1:13100'])
            self.assertIn('--company-id',argv)
            self.assertEqual(argv[argv.index('--company-id')+1],'12345678-1234-1234-1234-123456789abc')
            self.assertNotIn('--company-id',ai.paperclip_args(cfg,['issue','get','ZEN-1']))
            for extra in [['--profile','personal'],['--api-base=https://other.invalid'],
                          ['-C','other'],['-Cother'],['-c','personal.json'],['-cpersonal.json'],['-d/tmp/other']]:
                with self.assertRaises(ValueError):ai.paperclip_args(cfg,['agent','list',*extra])
            p.unlink()
            with self.assertRaises(ValueError):ai.paperclip_args(cfg,['agent','list'])

    def test_paperclip_context_keeps_company_identity_without_credentials(self):
        d=paperclip_context({'company_id':'12345678-1234-1234-1234-123456789abc'},'http://127.0.0.1:3100')
        self.assertEqual(d['profiles']['company']['companyId'],'12345678-1234-1234-1234-123456789abc')
        self.assertEqual(set(d['profiles']['company']),{'apiBase','companyId','persona'})
        self.assertEqual(d['currentProfile'],'company')
        with self.assertRaises(ValueError):paperclip_context({'company_id':'not-a-company'},'http://127.0.0.1:3100')

    def test_device_refresh_skips_personal_alias_installer(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            h=Path(tmp);cfg=h/'zenithflow/.workstation/config.json';cfg.parent.mkdir(parents=True)
            cfg.write_text(json.dumps({'scope':'device'}))
            b=h/'bin';b.mkdir();uv=b/'uv';uv.write_text('#!/bin/sh\nprintf "WORK_REFRESH %s\\n" "$*"\n');uv.chmod(0o700)
            env=dict(os.environ,HOME=str(h),DOTFILES=str(repo),PATH=str(b)+os.pathsep+os.environ['PATH'])
            r=subprocess.run(['bash',str(repo/'scripts/install-claude-aliases.sh')],env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertIn('--from-config',r.stdout)
            self.assertFalse((h/'.local/bin/claude-switch').exists())

    def test_device_registry_overrides_stale_personal_registry(self):
        repo=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            h=Path(tmp);cfg=h/'.config/ai-policy/device-models.conf';cfg.parent.mkdir(parents=True)
            cfg.write_text('2,gptoss chat dl 127.0.0.1:8008 8002 openai/gpt-oss-120b -\n')
            b=h/'bin';b.mkdir();autossh=b/'autossh'
            autossh.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n');autossh.chmod(0o700)
            env=dict(os.environ,HOME=str(h),ZMODELS_CONF=str(repo/'shared/llm/models.conf'),PATH=str(b)+os.pathsep+os.environ['PATH'])
            r=subprocess.run(['bash',str(repo/'shared/bin/claude-z'),'tunnel-run','dl'],env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertIn('8002:127.0.0.1:8008',r.stdout)
            self.assertNotIn('8003:',r.stdout)

    def test_approved_routes_and_tiers(self):
        for key in ROUTES:
            env=ai.model_env(CFG,key,{})
            self.assertIsNone(ai.check_claude(CFG,env))
            env['ANTHROPIC_DEFAULT_HAIKU_MODEL']='qwen3'
            self.assertIsNotNone(ai.check_claude(CFG,env))

    def test_no_arbitrary_localhost_or_cloud_vendor_route(self):
        for url in ['https://api.z.ai','https://api.anthropic.com',
                    'http://127.0.0.1:9999','http://127.0.0.1.evil.invalid:8001']:
            self.assertIsNotNone(ai.check_claude(CFG,dict(ANTHROPIC_BASE_URL=url,
                                                        ANTHROPIC_MODEL='glm-5.3-flash')))

    def test_api_and_alternate_cloud_modes_denied(self):
        for key in ['ANTHROPIC_API_KEY','CLAUDE_CODE_USE_VERTEX','CLAUDE_CODE_USE_BEDROCK']:
            env=ai.model_env(CFG,'1',{});env[key]='set'
            self.assertIsNotNone(ai.check_claude(CFG,env))

    def test_missing_enterprise_account_is_not_permission(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai.Path,'home',return_value=Path(tmp)):
            self.assertIsNotNone(ai.check_claude(CFG,{}))

    def test_enterprise_org_and_subscription_both_required(self):
        import json
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai.Path,'home',return_value=Path(tmp)):
            p=Path(tmp)/'.claude.json'
            for org,tier,allowed in [('other-org','claude_enterprise',False),
                                    ('test-org','claude_pro',False),('test-org','claude_enterprise',True)]:
                p.write_text(json.dumps({'oauthAccount':{'organizationUuid':org,'organizationType':tier}}))
                self.assertEqual(ai.check_claude(CFG,{}) is None,allowed)

    def test_desktop_app_enterprise_login_is_the_enterprise_route(self):
        # The Claude desktop app names Anthropic's endpoint and supplies its own login.
        desktop=dict(ANTHROPIC_BASE_URL='https://api.anthropic.com',CLAUDE_CODE_OAUTH_TOKEN='set',
                     CLAUDE_CODE_ORGANIZATION_UUID='test-org',CLAUDE_CODE_SUBSCRIPTION_TYPE='enterprise')
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai.Path,'home',return_value=Path(tmp)):
            self.assertIsNone(ai.check_claude(CFG,desktop))
            self.assertIsNone(ai.check_claude(CFG,dict(desktop,ANTHROPIC_BASE_URL='https://api.anthropic.com/')))
            self.assertIsNone(ai.check_claude(CFG,dict(desktop,ANTHROPIC_MODEL='claude-opus-5-5')))
            for change in [dict(CLAUDE_CODE_ORGANIZATION_UUID='other-org'),
                           dict(CLAUDE_CODE_SUBSCRIPTION_TYPE='pro'),
                           dict(CLAUDE_CODE_ORGANIZATION_UUID=''),
                           dict(ANTHROPIC_MODEL='glm-5.3-flash'),
                           dict(ANTHROPIC_BASE_URL='https://api.anthropic.com.evil.invalid'),
                           dict(ANTHROPIC_API_KEY='set')]:
                self.assertIsNotNone(ai.check_claude(CFG,dict(desktop,**change)),change)

    def test_host_login_decides_the_account_over_the_saved_one(self):
        import json
        with tempfile.TemporaryDirectory() as tmp,patch.object(ai.Path,'home',return_value=Path(tmp)):
            (Path(tmp)/'.claude.json').write_text(json.dumps(
                {'oauthAccount':{'organizationUuid':'test-org','organizationType':'claude_enterprise'}}))
            self.assertIsNone(ai.check_claude(CFG,{}))
            self.assertIsNotNone(ai.check_claude(CFG,dict(CLAUDE_CODE_OAUTH_TOKEN='set')))
            self.assertIsNotNone(ai.check_claude(CFG,dict(CLAUDE_CODE_OAUTH_TOKEN='set',
                CLAUDE_CODE_ORGANIZATION_UUID='personal-org',CLAUDE_CODE_SUBSCRIPTION_TYPE='max')))

    def test_scope_and_personal_default_separation(self):
        self.assertTrue(ai.in_scope(CFG,'/tmp/company/project'))
        self.assertTrue(ai.in_scope(dict(CFG,scope='device'),'/tmp/personal'))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(ai.in_scope(CFG,tmp))

    def test_launcher_scrubs_inherited_personal_routing(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':'test','ANTHROPIC_API_KEY':'test',
                                    'CLAUDE_CODE_USE_VERTEX':'1','HERMES_HOME':'/personal'}):
            env=ai.clean_env(CFG)
        for key in ['OPENAI_API_KEY','ANTHROPIC_API_KEY','CLAUDE_CODE_USE_VERTEX','HERMES_HOME']:
            self.assertNotIn(key,env)

    def test_main_auxiliary_and_delegation_fallback_stays_on_approved_routes(self):
        cfg=hermes_config({'delegation':{'provider':'llamacpp','model':'qwen'},
            'fallback_providers':[{'provider':'openrouter'}],
            'approvals':{'mode':'off','deny':['sentinel']}},ROUTES,Path('/tmp/company'),company_roles=True)
        self.assertEqual(cfg['model']['provider'],'local')
        self.assertEqual(cfg['delegation']['provider'],'server1')
        expected=[FB('1')]
        self.assertEqual(cfg['fallback_providers'],expected)
        self.assertNotIn('fallback_model',cfg)
        self.assertEqual(cfg['delegation']['fallback_providers'],[FB('local')])
        for slot in SLOTS:
            self.assertEqual(cfg['auxiliary'][slot]['base_url'],ROUTES['local']['url'])
            self.assertEqual(cfg['auxiliary'][slot]['fallback_chain'],[] if slot=='vision' else expected)
        self.assertEqual(cfg['providers']['z2']['models']['openai/gpt-oss-120b']['context_length'],49152)
        self.assertTrue(cfg['memory']['write_approval'])
        self.assertEqual(cfg['approvals'],{'mode':'off','deny':['sentinel']})
        self.assertEqual(cfg['agent']['api_max_retries'],1)
        self.assertEqual(cfg['agent']['auto_recovery_cycles'],1)
        self.assertEqual(cfg['kanban']['default_assignee'],'zf-developer')
        self.assertEqual(cfg['kanban']['orchestrator_profile'],'zf-planner')

    def test_fallback_uses_other_approved_route_and_rejects_short_main_context(self):
        cfg=hermes_config({},ROUTES,Path('/tmp/company'),'1')
        self.assertEqual(cfg['fallback_providers'],[FB('local')])
        self.assertEqual(cfg['auxiliary']['vision']['provider'],'local')
        self.assertEqual(cfg['auxiliary']['vision']['fallback_chain'],[])
        with self.assertRaises(ValueError):hermes_config({},ROUTES,Path('/tmp/company'),'2')
        routes={key:dict(value) for key,value in ROUTES.items()};routes['1']['context']=49152
        cfg=hermes_config({},routes,Path('/tmp/company'))
        self.assertEqual(cfg['fallback_providers'],[])

    def test_personal_workspace_does_not_invent_work_mac_assignees(self):
        cfg=hermes_config({},ROUTES,Path('/tmp/company'))
        self.assertNotIn('default_assignee',cfg['kanban'])
        self.assertNotIn('orchestrator_profile',cfg['kanban'])

    def test_dry_run_and_backup_preserve_user_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'config';f.write_text('original')
            write(f,'new',False);self.assertEqual(f.read_text(),'original')
            write(f,'new',True);self.assertEqual(f.read_text(),'new')
            self.assertEqual(next(Path(tmp).glob('config.backup.*')).read_text(),'original')
            write(f,'new',True)
            self.assertEqual(len(list(Path(tmp).glob('config.backup.*'))),1)


# server2 since 2026-12-25, and an engine on a second inference host (an extra private route).
MUSE=dict(name='Server2 Muse Glimmer 1.5 Heretic',url='http://127.0.0.1:8002/v1',
          model='muse-glimmer-1.5-30b-heretic',context=131072,vision=True)
IS4=dict(name='Inference server 4 Muse stock',url='http://100.64.0.4:8031/v1',
         model='muse-glimmer-1.5-30b-stock',context=1048576,vision=True)
OPENCODE=Path('/w/.workstation/harness/opencode/config/opencode/opencode.json')
# sha256 of what main (06018eb) wrote for these fixtures, before hermes_routes and harness_routes.
BEFORE={'root':'9c867f337ff1b2635feaf1422455f5bc85e2c3955c122ebe0d786533a1431264',
        'server1-main':'9fd1e2890e6137267e4b1aa5886f576ff8fb55e1037efb68a697456fbef67903',
        'assigned':'73015fd538640c735e1ca7361623ef4add9e733e771e06543868eab47d7206b6',
        'opencode.json':'4ca0a4f99bfbdcf044488db5aa654a38d825b62bf4a8edb21cce3a4276ea0915',
        'role-local':'1d4f298937d5bb9e2dbd0da4fe134d0ec502ebee9bed62dfe0c13e599e8bf396',
        'role-server1':'8bcf633d73f599028544e84646166d73ddfad96ee6bee1dfa7571ab7c4693da5'}


def entry(routes,key):
    return {'provider':{'1':'server1','2':'server2'}.get(key,key),'model':routes[key]['model'],
            'base_url':routes[key]['url'],'api_key':'selfhosted','api_mode':'chat_completions'}


class ConfiguredRoutes(unittest.TestCase):
    def test_saved_server_route_fields_survive_a_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            routes=dict(ROUTES,**{'1':dict(ROUTES['1'],name='Server1 renamed'),'2':MUSE})
            run=planned_writes(setup,root,dict(private_config(root),routes=routes))
            saved=json.loads(run[PRIVATE])['routes']
            self.assertEqual(saved['2'],MUSE)
            self.assertEqual(saved['1']['name'],'Server1 renamed')
            self.assertEqual(json.loads(run[ROOT])['providers']['server2']['models'],
                             {MUSE['model']:{'context_length':131072,'supports_vision':True}})
            self.assertEqual(planned_writes(setup,root,json.loads(run[PRIVATE])),run)
            # A config that still records gpt-oss keeps it, without a vision flag.
            kept=json.loads(planned_writes(setup,root,private_config(root))[PRIVATE])['routes']['2']
            self.assertEqual(kept,ROUTES['2'])
            # Only the address saved: the built-in route, which is what a new setup records.
            fresh=json.loads(planned_writes(setup,root,dict(private_config(root),
                routes=dict(ROUTES,**{'2':{'url':ROUTES['2']['url']}})))[PRIVATE])['routes']['2']
            self.assertEqual(fresh,MUSE)

    def test_absent_or_default_route_lists_reproduce_the_files_written_before_them(self):
        workspace=Path('/tmp/company');digest=lambda text:hashlib.sha256(text.encode()).hexdigest()
        aux={'triage_specifier':'1','kanban_decomposer':'1','compression':'1','review':'1','title_generation':'local'}
        cases={'root':lambda **kw:hermes_config({},ROUTES,workspace,company_roles=True,**kw),
               'server1-main':lambda **kw:hermes_config({},ROUTES,workspace,'1',**kw),
               'assigned':lambda **kw:hermes_config({},ROUTES,workspace,company_roles=True,auxiliary_models=aux,
                                                    delegation_model='local',**kw)}
        for name,make in cases.items():
            self.assertEqual(digest(json.dumps(make())),BEFORE[name],name)
            self.assertEqual(json.dumps(make(hermes_routes=['local','1'])),json.dumps(make()),name)
        route=dict(ROUTES['local'],name='Work Mac Qwen',model='qwen4-35b-a3b')
        self.assertEqual(digest(setup.harness_files(route,Path('/w/.workstation'))[OPENCODE]),BEFORE['opencode.json'])
        self.assertEqual(setup.harness_files(route,Path('/w/.workstation'),[]),setup.harness_files(route,Path('/w/.workstation')))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            absent=planned_writes(setup,root,private_config(root))
            listed=planned_writes(setup,root,private_config(root,hermes_routes=['local','1'],harness_routes=['local']))
            # Only the private config differs: it records the two lists.
            self.assertEqual({p for p in set(absent)|set(listed) if absent.get(p)!=listed.get(p)},{PRIVATE})
            self.assertEqual(json.loads(listed[PRIVATE])['hermes_routes'],['local','1'])
            self.assertEqual(planned_writes(setup,root,json.loads(listed[PRIVATE])),listed)

    def test_hermes_routes_order_is_the_fallback_order(self):
        workspace=Path('/tmp/company');routes=dict(ROUTES,**{'2':MUSE});order=['1','2','local']
        cfg=hermes_config({},routes,workspace,hermes_routes=order)
        self.assertEqual(cfg['model']['provider'],'local')
        self.assertEqual(cfg['fallback_providers'],[entry(routes,'1'),entry(routes,'2')])
        self.assertEqual(cfg['delegation']['provider'],'server1')
        self.assertEqual(cfg['delegation']['fallback_providers'],[entry(routes,'2'),entry(routes,'local')])
        self.assertEqual(cfg['auxiliary']['review']['fallback_chain'],[entry(routes,'1'),entry(routes,'2')])
        self.assertEqual(cfg['auxiliary']['vision']['fallback_chain'],[])
        main2=hermes_config({},routes,workspace,'2',hermes_routes=order)
        self.assertEqual((main2['model']['provider'],main2['fallback_providers']),('server2',[entry(routes,'1'),entry(routes,'local')]))
        policy=dict(routes=routes,role_models={'zf-developer':'2'},auxiliary_models={'review':'2'},delegation_model='2')
        self.assertEqual(model_policy(dict(policy,hermes_routes=order))[0],{'zf-developer':'2'})
        with self.assertRaises(ValueError):model_policy(policy)          # absent: local and server1 only
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            run=planned_writes(setup,root,dict(private_config(root,hermes_routes=order),routes=routes))
            self.assertEqual([e['provider'] for e in json.loads(run[ROOT])['fallback_providers']],['server1','server2'])
            self.assertEqual(json.loads(run[PRIVATE])['hermes_routes'],order)
            self.assertEqual(planned_writes(setup,root,json.loads(run[PRIVATE])),run)

    def test_a_listed_route_below_the_floor_or_unknown_is_refused(self):
        workspace=Path('/tmp/company')
        for bad,message in [(['local','2'],'49152-token window is below'),(['local','is4'],'is4, which is not a configured route'),
                            ([],'non-empty list'),(['local','local'],'distinct'),('local','list'),([1],'list')]:
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'hermes_routes'):
                model_policy(dict(routes=ROUTES,hermes_routes=bad))
            with self.assertRaisesRegex(ValueError,message):hermes_config({},ROUTES,workspace,hermes_routes=bad)
        with self.assertRaisesRegex(ValueError,'hermes_routes'):model_policy(dict(routes=ROUTES,hermes_routes=None))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with self.assertRaisesRegex(ValueError,'below'):
                planned_writes(setup,root,private_config(root,hermes_routes=['local','1','2']))

    def test_an_extra_route_is_kept_checked_and_offered_as_a_provider(self):
        routes=dict(ROUTES,**{'is4-muse':IS4})
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            run=planned_writes(setup,root,dict(private_config(root),routes=routes))
            self.assertEqual(json.loads(run[PRIVATE])['routes']['is4-muse'],IS4)
            cfg=json.loads(run[ROOT])
            self.assertEqual(cfg['providers']['is4-muse'],{'name':'is4-muse','base_url':IS4['url'],'api_key':'selfhosted',
                'api_mode':'chat_completions','model':IS4['model'],'request_timeout_seconds':120,
                'models':{IS4['model']:{'context_length':1048576,'supports_vision':True}}})
            self.assertEqual([e['provider'] for e in cfg['fallback_providers']],['server1'])   # not listed: no session
            self.assertEqual(planned_writes(setup,root,json.loads(run[PRIVATE])),run)
        listed=hermes_config({},routes,Path('/tmp/company'),hermes_routes=['local','1','is4-muse'])
        self.assertEqual(listed['fallback_providers'],[entry(routes,'1'),entry(routes,'is4-muse')])
        for key in ['server1','server2','z1','z2','Is4','-is4','is4_muse','is4 muse','']:
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'Route key'):
                model_policy(dict(routes=dict(ROUTES,**{key:IS4})))
        for change in [dict(url='ftp://100.64.0.4:8031/v1'),dict(url='http://100.64.0.4:8031/v2'),
                       dict(url='http://100.64.0.4:8031'),dict(url='http://user:secret@100.64.0.4:8031/v1'),
                       dict(url='http://100.64.0.4:port/v1'),dict(url='http:///v1'),dict(context=0),dict(context=True),
                       dict(context='1048576'),dict(vision='yes'),dict(name=''),dict(model=None)]:
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'Route is4-muse'):
                model_policy(dict(routes=dict(ROUTES,**{'is4-muse':dict(IS4,**change)})))
        model_policy(dict(routes=dict(ROUTES,**{'is4-muse':dict(IS4,url='https://is4.tail0000.ts.net/v1')})))

    def test_harness_routes_add_opencode_providers_and_leave_the_other_harnesses_local(self):
        state=Path('/w/.workstation');base=state/'harness'
        local=dict(ROUTES['local'],name='Work Mac Qwen',model='qwen4-35b-a3b')
        plain=setup.harness_files(local,state)
        files=setup.harness_files(local,state,[('2',MUSE),('is4-muse',IS4),('1',ROUTES['1'])])
        oc=json.loads(files[OPENCODE])
        self.assertEqual(oc['enabled_providers'],['local','server2','is4-muse','server1'])
        self.assertEqual((oc['model'],oc['small_model']),('local/qwen4-35b-a3b','local/qwen4-35b-a3b'))
        self.assertEqual(oc['provider']['local'],json.loads(plain[OPENCODE])['provider']['local'])
        self.assertEqual(oc['provider']['server2'],{'npm':'@ai-sdk/openai-compatible','name':MUSE['name'],
            'options':{'baseURL':MUSE['url'],'apiKey':'selfhosted'},
            'models':{MUSE['model']:{'name':f"{MUSE['model']} ({MUSE['name']})",
                'limit':{'context':131072,'input':131072-32768,'output':32768},'tool_call':True,'attachment':True}}})
        self.assertEqual(oc['provider']['is4-muse']['models'][IS4['model']]['limit'],
                         {'context':1048576,'input':1048576-32768,'output':32768})
        self.assertIs(oc['provider']['server1']['models']['glm-5.3-flash']['attachment'],False)
        for rel in ['vibe/config.toml','vibe/AGENTS.md','dsh/local-only.patch.yml','dsh/local-only-acp.patch.yml']:
            self.assertEqual(files[base/rel],plain[base/rel],rel)
        agents=files[base/'opencode/config/opencode/AGENTS.md']
        self.assertTrue(agents.startswith(plain[base/'opencode/config/opencode/AGENTS.md']))
        self.assertIn('also offers server2, is4-muse, server1',agents)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();routes=dict(ROUTES,**{'2':MUSE,'is4-muse':IS4})
            listed=planned_writes(setup,root,dict(private_config(root,harness_routes=['local','2','is4-muse']),routes=routes))
            absent=planned_writes(setup,root,dict(private_config(root),routes=routes))
            path='company/.workstation/harness/opencode/config/opencode/opencode.json'
            self.assertEqual(json.loads(listed[path])['enabled_providers'],['local','server2','is4-muse'])
            self.assertEqual({p for p in set(absent)|set(listed) if absent.get(p)!=listed.get(p)},
                             {PRIVATE,path,'company/.workstation/harness/opencode/config/opencode/AGENTS.md'})
            self.assertEqual(planned_writes(setup,root,json.loads(listed[PRIVATE])),listed)
        for bad in [['2'],['local','nine'],['local','local'],'local',None]:
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'harness_routes'):
                model_policy(dict(routes=ROUTES,harness_routes=bad))

    def test_the_vision_flag(self):
        workspace=Path('/tmp/company');routes=dict(ROUTES,**{'2':MUSE})
        cfg=hermes_config({},routes,workspace)
        self.assertEqual({name:next(iter(p['models'].values()))['supports_vision'] for name,p in cfg['providers'].items()},
                         {'local':True,'server1':False,'server2':True,'z1':False,'z2':True})
        self.assertIs(setup.supports_vision('local',ROUTES['local']),True)
        self.assertIs(setup.supports_vision('local',dict(ROUTES['local'],vision=False)),False)
        self.assertIs(setup.supports_vision('1',ROUTES['1']),False)
        self.assertIs(setup.supports_vision('2',MUSE),True)
        self.assertEqual(cfg['auxiliary']['vision']['provider'],'local')
        # The vision slot may leave the local route only for a listed route marked vision.
        moved=hermes_config({},routes,workspace,auxiliary_models={'vision':'2'},hermes_routes=['local','1','2'])
        self.assertEqual((moved['auxiliary']['vision']['provider'],moved['auxiliary']['vision']['fallback_chain']),('server2',[]))
        with self.assertRaisesRegex(ValueError,'Vision stays local'):
            model_policy(dict(routes=routes,auxiliary_models={'vision':'1'},hermes_routes=['local','1','2']))
        with self.assertRaisesRegex(ValueError,'approved full-context route'):
            model_policy(dict(routes=routes,auxiliary_models={'vision':'2'}))

    def test_role_profiles_follow_hermes_routes(self):
        workspace=Path('/tmp/company');digest=lambda cfg:hashlib.sha256(json.dumps(cfg).encode()).hexdigest()
        # Absent, a role profile is what main (06018eb) wrote.
        self.assertEqual(digest(worker_config({},ROUTES,workspace,'local')),BEFORE['role-local'])
        self.assertEqual(digest(worker_config({'agent':{'max_turns':24}},ROUTES,workspace,'1',{'review':'1','title_generation':'local'},
                                              'local',max_turns=40,request_timeouts={'1':300})),BEFORE['role-server1'])
        routes=dict(ROUTES,**{'2':MUSE});order=['1','2','local']
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            private=dict(private_config(root,hermes_routes=order,role_models={'zf-developer':'2'}),routes=routes)
            saved=planned_writes(setup,root,private)
            for path in [ROOT,'hermes/skills/autonomous-ai-agents/company-coding-stack/SKILL.md']:
                (root/path).parent.mkdir(parents=True,exist_ok=True);(root/path).write_bytes(saved[path])
            runs=planned_writes(desktop,root,json.loads(saved[PRIVATE]))
            role=lambda name:json.loads(runs[f'hermes/profiles/{name}/config.yaml'])
            developer,planner=role('zf-developer'),role('zf-planner')
            self.assertEqual((developer['model']['provider'],developer['model']['default']),('server2',MUSE['model']))
            self.assertEqual(developer['fallback_providers'],[entry(routes,'1'),entry(routes,'local')])
            self.assertEqual(planner['model']['provider'],'local')
            self.assertEqual(planner['fallback_providers'],[entry(routes,'1'),entry(routes,'2')])
            self.assertEqual(planner['delegation']['fallback_providers'],[entry(routes,'2'),entry(routes,'local')])
            self.assertEqual(developer['auxiliary']['review']['fallback_chain'],[entry(routes,'1'),entry(routes,'local')])

    # Company inference stays on company hardware: loopback, the tailnet, a *.ts.net or a MagicDNS short name.
    ON_COMPANY=['http://127.0.0.2:8000/v1','http://[::1]:8080/v1','http://localhost:8080/v1','http://100.64.0.4:8031/v1',
                'http://100.127.255.254/v1','http://[fd7a:115c:a1e0::4]:8031/v1','https://gpu-host.tail0000.ts.net/v1',
                'http://gpu-host-4:8031/v1','http://gpu-host-2:8000/v1']
    OFF_COMPANY=['https://example.com/v1','https://api.example.com/v1','http://192.0.2.4:8031/v1','http://8.8.8.8/v1',
                 'http://134744072:8031/v1','http://0x8080808/v1','http://[2001:db8::1]:8000/v1','http://100.128.0.1/v1',
                 'http://[::ffff:127.0.0.1]/v1','http://gpu-host.ts.net.example.com/v1','http://ts.net/v1']

    def test_every_route_stays_on_company_hardware(self):
        for url in self.ON_COMPANY:
            with self.subTest(url=url):model_policy(dict(routes=dict(ROUTES,**{'is4-muse':dict(IS4,url=url)})))
        for url in self.OFF_COMPANY:
            with self.subTest(url=url),self.assertRaisesRegex(ValueError,'Route is4-muse: .*Company inference must stay on company hardware'):
                model_policy(dict(routes=dict(ROUTES,**{'is4-muse':dict(IS4,url=url)})))
        # The built-in routes too, and through the installer itself.
        for key in ['local','1','2']:
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,f'Route {key}: example.com is not company hardware'):
                hermes_config({},dict(ROUTES,**{key:dict(ROUTES[key],url='https://example.com/v1')}),Path('/tmp/company'))
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with self.assertRaisesRegex(ValueError,'Route cloud: example.com is not company hardware'):
                planned_writes(setup,root,dict(private_config(root),routes=dict(ROUTES,cloud=dict(IS4,url='https://example.com/v1'))))

    def test_launchers_refuse_a_route_off_company_hardware(self):
        # A hand-edited private config: setup would refuse it, so the launcher checks again.
        routes=dict(ROUTES,cloud=dict(IS4,url='https://example.com/v1'),tailnet=IS4)
        cfg=dict(CFG,routes=routes,claude='/approved/claude',orca='/approved/orca')
        self.assertIn('Route cloud: example.com is not company hardware. Company inference must stay on company hardware',
                      ai.check_claude(cfg,ai.model_env(cfg,'cloud',{})))
        self.assertIsNone(ai.check_claude(cfg,ai.model_env(cfg,'tailnet',{})))
        for url in self.OFF_COMPANY:
            self.assertIsNotNone(ai.check_claude(cfg,dict(ai.model_env(cfg,'tailnet',{}),ANTHROPIC_BASE_URL=url.removesuffix('/v1'))),url)
        self.assertTrue(all(ai.company_host(setup.urlsplit(u).hostname) for u in self.ON_COMPANY))
        self.assertFalse(any(ai.company_host(setup.urlsplit(u).hostname) for u in self.OFF_COMPANY))
        for argv,env in [(['zf-zq','cloud','x'],{}),(['zf-orca','agents'],{'ZF_MODEL':'cloud'})]:
            with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',argv),patch.dict(os.environ,env),\
                 patch.object(ai,'request',side_effect=AssertionError('sent')),patch.object(ai.os,'execve',side_effect=AssertionError('ran')):
                with self.assertRaisesRegex(ai.LauncherError,'Route cloud: example.com is not company hardware'):ai.main()
        out=io.StringIO();asked=[]
        def served(url,timeout):
            asked.append(url);return {'data':[{'id':r['model']} for r in routes.values() if r['url']+'/models'==url]}
        with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',['zf-status']),\
             patch.object(ai,'request',side_effect=served),redirect_stdout(out):
            self.assertEqual(ai.main(),0)
        self.assertNotIn('https://example.com/v1/models',asked)
        self.assertIn('cloud REFUSED example.com',out.getvalue())
        with patch.dict(os.environ,{'OPENROUTER_API_KEY':'x','OPENROUTER_BASE_URL':'https://example.com/v1'}):
            self.assertFalse([k for k in ai.clean_env(cfg) if k.startswith('OPENROUTER_')])

    def test_launchers_take_every_configured_route_key(self):
        # server2 answers to its new and its old model name, here as two routes on one address.
        routes=dict(ROUTES,**{'2':MUSE,'is4-muse':IS4,'gptoss':dict(ROUTES['2'],name='Server2 old name')})
        cfg=dict(CFG,routes=routes,claude='/approved/claude',orca='/approved/orca')
        with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',['zf-zq','is4-muse','synthetic']),\
             patch.object(ai,'request',return_value={'choices':[{'message':{'content':'ok'}}]}) as req,redirect_stdout(io.StringIO()):
            self.assertEqual(ai.main(),0)
        self.assertEqual((req.call_args.args[0],req.call_args.args[1]['model']),(IS4['url']+'/chat/completions',IS4['model']))
        with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',['zf-orca','agents']),\
             patch.dict(os.environ,{'ZF_MODEL':'is4-muse'}),patch.object(ai.os,'execve',side_effect=RuntimeError('captured')) as run:
            with self.assertRaisesRegex(RuntimeError,'captured'):ai.main()
        env=run.call_args.args[2]
        self.assertEqual((env['ANTHROPIC_BASE_URL'],env['ANTHROPIC_MODEL']),('http://100.64.0.4:8031',IS4['model']))
        for key in routes:
            self.assertIsNone(ai.check_claude(cfg,ai.model_env(cfg,key,{})),key)
        self.assertIsNotNone(ai.check_claude(cfg,dict(ai.model_env(cfg,'gptoss',{}),ANTHROPIC_MODEL=MUSE['model'])))
        for argv,env in [(['zf-zq','nine','x'],{}),(['zf-orca','agents'],{'ZF_MODEL':'nine'})]:
            with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',argv),patch.dict(os.environ,env):
                with self.assertRaisesRegex(ai.LauncherError,'local, server1, server2, is4-muse, gptoss'):ai.main()
        served=lambda url,timeout:{'data':[{'id':r['model']} for r in routes.values() if r['url']+'/models'==url]}
        out=io.StringIO()
        with patch.object(ai,'config',return_value=cfg),patch.object(sys,'argv',['zf-status']),\
             patch.object(ai,'request',side_effect=served),redirect_stdout(out):
            self.assertEqual(ai.main(),0)
        self.assertEqual([line.split()[0] for line in out.getvalue().splitlines()],['local','server1','server2','is4-muse','gptoss'])
        self.assertNotIn('MISSING',out.getvalue())


if __name__=='__main__':unittest.main()
