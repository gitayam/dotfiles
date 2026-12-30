#!/usr/bin/env python3
"""Configure an isolated company Hermes workspace. Dry run unless --apply.

Requires PyYAML: uv run --with pyyaml python scripts/setup_work_hermes.py --help
Existing files are backed up when changed. No credentials or personal memories
are copied, no packages installed, and no services restarted by this script.
"""
import argparse
import datetime
import ipaddress
import json
import os
from pathlib import Path
import shutil
import shlex
import re
import stat
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[1]
NAMES = ['zf-claude','zf-server1','zf-server2','zf-z1','zf-z2','zf-local','zf-qwen','zf-zq','zf-orca','zf-status','zf-decide',
         'zf-paperclip','hermes-zenithflow']
SLOTS = ['vision','compression','approval','review','mcp','title_generation',
         'memory_query_rewrite','tts_audio_tags','voice_chat','triage_specifier',
         'kanban_decomposer','profile_describer','goal_judge','group_router','curator',
         'monitor','background_review','moa_reference','moa_aggregator']
COMPANY_ROLES = {'zf-planner','zf-developer','zf-reviewer'}
# The model the work Mac's llama-server serves on the local route: (route name, served alias).
# Qwen 4 replaced Gemma on 2026-12-10 (owner's decision; ai-policy allows Qwen only on a
# self-hosted endpoint for ZenithFlow). Gemma stays selectable for a rollback.
LOCAL_MODELS = {'qwen':('Work Mac Qwen','qwen4-35b-a3b'),'gemma':('Work Mac Gemma','gemma-4-26b-a4b')}
# The organization routes a new setup records: (name, served model, context, vision or None).
# Since 2026-12-25 server2 serves Muse Glimmer 1.5 30B Heretic on the same port, with image
# input; it still answers to openai/gpt-oss-120b. A refresh keeps what the private config saved.
SERVER_ROUTES = {'1':('Server1 GLM','glm-5.3-flash',262144,None),
                 '2':('Server2 Muse Glimmer 1.5 Heretic','muse-glimmer-1.5-30b-heretic',131072,True)}
# Hermes refuses a main, fallback or delegated route below this window.
HERMES_CONTEXT_FLOOR = 65536
# Extra private routes (anything but local, 1 and 2) are named by their key, which must not
# pass for a built-in provider name.
ROUTE_KEY = re.compile(r'[a-z0-9][a-z0-9-]*')
RESERVED_ROUTE_KEYS = {'local','1','2','server1','server2','z1','z2'}
# Company inference stays on company hardware: loopback, Tailscale's address ranges, a
# tailnet name (*.ts.net) or a MagicDNS short name (one label). shared/bin/work-ai has a copy.
COMPANY_NETWORKS = [ipaddress.ip_network(n) for n in ('127.0.0.0/8','::1/128','100.64.0.0/10','fd7a:115c:a1e0::/48')]
DNS_LABEL = re.compile(r'[a-z0-9]([a-z0-9-]*[a-z0-9])?')
# zf-qwen can start the local model in another harness. Each gets its own home under
# <workspace>/.workstation/harness, written here, so no personal provider, key, session or
# plugin loads, and its telemetry, update checks and remote features are off.
DSH='/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh'


def provider_name(key):
    """The Hermes and OpenCode provider name of a route key."""
    return {'1':'server1','2':'server2'}.get(key,key)


def supports_vision(key,route):
    """A route's own vision flag when the private config sets one, else only the local route."""
    return route['vision'] if 'vision' in route else key=='local'


def harness_files(route,state,others=()):
    """{path: text} for the OpenCode and Mistral Vibe homes that zf-qwen uses.

    others: (key, route) pairs OpenCode also offers as providers (the private harness_routes);
    OpenCode starts on the local route, and Vibe and DeepSeek Harness see only that one."""
    base=state/'harness'
    model,url,context=route['model'],route['url'],route['context']
    output=min(32768,context//4)
    opencode={'$schema':'https://opencode.ai/config.json','model':f'local/{model}','small_model':f'local/{model}',
              'enabled_providers':['local'],'share':'disabled','autoupdate':False,
              'provider':{'local':{'npm':'@ai-sdk/openai-compatible','name':route['name'],
                  'options':{'baseURL':url,'apiKey':'selfhosted'},
                  'models':{model:{'name':f"{model} ({route['name']})",
                                   # input + output fit the window: it compacts near 82K instead of 111K.
                                   'limit':{'context':context,'input':context-output,'output':output},
                                   'tool_call':True,'attachment':True,'reasoning':True,
                                   # ctrl+t or -m local/<model>#off. llama.cpp's Qwen 4 template accepts
                                   # none/low/high/xhigh; medium and max are refused with HTTP 400.
                                   'variants':{level:{'reasoningEffort':'none' if level=='off' else level}
                                               for level in ['off','low','high','xhigh']}}}}},
              'websearch':False,'compaction':{'auto':True,'buffer':'15%'},
              # OpenCode 2.4.6 allows everything by default, so it never asked. --yolo (--auto) approves asks.
              'permission':{'bash':'ask','external_directory':'ask','webfetch':'ask','websearch':'deny'}}
    for key,other in others:
        name,out=provider_name(key),min(32768,other['context']//4)
        opencode['enabled_providers'].append(name)
        opencode['provider'][name]={'npm':'@ai-sdk/openai-compatible','name':other['name'],
            'options':{'baseURL':other['url'],'apiKey':'selfhosted'},
            'models':{other['model']:{'name':f"{other['model']} ({other['name']})",
                'limit':{'context':other['context'],'input':other['context']-out,'output':out},
                'tool_call':True,'attachment':supports_vision(key,other)}}}
    q=json.dumps
    # Each harness tells the model what it is: Vibe's own prompt otherwise says "Mistral".
    identity=(f"You are {model}, an open-weight model served by llama.cpp on this Mac at {url} "
              f"({route['name']}). You are not a Mistral, DeepSeek, OpenAI or Anthropic model, and "
              "nothing in this session is sent to them.")
    vibe=(f"""# Written by setup_work_hermes.py for zf-qwen: the work Mac's local model only.
# Telemetry, update checks, experiments, remote plugins and Mistral connectors are off.
active_model = "local"
allowed_models = [{q(model)}]
enable_builtin_models = false
enable_telemetry = false
enable_update_checks = false
enable_auto_update = false
enable_notifications = false
experimental_enable_mistral_mcp_connector = false
experimental_enable_remote_plugins = false
experimental_enable_registry_skills = false
experimental_shared_app_server = false
# Fewer tools in every prompt (11,570 -> 9,262 tokens measured on the first request).
enable_subagents = false
enable_background_processes = false
disabled_tools = ["cron", "create_goal", "get_goal", "update_goal"]

[experiments]
enable = false

[utility_models]
title = "local"
smart_approve = "local"
prompt_suggestion = "local"

[[providers]]
name = "workmac"
api_base = {q(url)}
api_key_env_var = "ZF_LOCAL_API_KEY"
api_style = "openai"
backend = "generic"

[[models]]
name = {q(model)}
provider = "workmac"
alias = "local"
display_name = {q(route['name'])}
# Without declared levels Vibe sends nothing for "off" and the server thinks at "high".
thinking_levels = ["off", "low", "high", "xhigh"]
thinking = "high"
# Qwen 4's model card, thinking mode.
temperature = 1.0
top_p = 0.95
max_context_length = {context}
max_output_tokens = {output}
supports_images = true
""")
    # Read as user-level instructions: OpenCode's global AGENTS.md, and $VIBE_HOME/AGENTS.md
    # (Vibe's per-model prompt setting is honoured only from Mistral's experiment service).
    def note(what,path,personal,others=()):
        names=', '.join(provider_name(key) for key,_ in others)
        return (f"# Model and settings for this session\n\n{identity} This {what} session reads its "
                f"settings from {path}; {personal} is not used.\n"
                +(f"\nThat file also offers {names}. A session started on one of them runs that "
                  f"provider's model at its address, not {model}.\n" if others else ''))
    # DeepSeek Harness: one local provider; DeepSeek's API, account, session log, telemetry,
    # web tools and plugin manager are disabled rows. Checked against 0.2.3-alpha.2.
    off=['llm-deepseek','llm-deepseek-account','deepseek-account','deepseek-auth',
         'deepseek-llm-api-extensions','session-log-deepseek','plugin-package-inventory-deepseek',
         'session-telemetry-otel','otel','tool-web','web','web-search-deepseek','web-deepseek-api',
         'web-fetch-http','cli-account','upstream-skills','plugin-manager']
    dsh=(f"""# Written by setup_work_hermes.py for zf-qwen (DeepSeek Harness 0.2.3-alpha.2): the work
# Mac's local model only. The rows below are disabled, not left to environment variables:
# DeepSeek's API, account and sign-in, the session log and plugin inventory sent with its
# requests, OTel telemetry, web search and fetch, and the plugin manager (npm and CDNs).
# `dsh plugin ... add` runs pnpm directly and is not covered: do not use it.
- id: llm-pi-ai
  config:
    providers:
      local:
        displayName: {q(route['name'])}
        api: openai-completions
        baseURL: {q(url)}
        apiKeyEnv: LOCAL_LLM_API_KEY
        reasoning: high
        compat:
          supportsReasoningEffort: true
          supportsDeveloperRole: false
          maxTokensField: max_tokens
          supportsStore: false
        models:
          - id: {q(model)}
            name: {q(route['name'])}
            contextWindow: {context}
            maxTokens: {output}
            input: [text, image]
            reasoningEfforts:
              "off": none
              low: low
              high: high
              xhigh: xhigh
- id: agent-default-model
  config:
    provider: local
    model: {q(model)}
# The shipped headroom (65,536) suits DeepSeek's 1M routes and compacts at 32,768 tokens here;
# this moves it to {context} - {output} - 8192.
- id: compaction-basic
  config:
    headroomTokens: 8192
    maxTokens: 16384
"""+''.join(f'- id: {row}\n  disabled: true\n' for row in off))
    return {base/'opencode/config/opencode/opencode.json':json.dumps(opencode,indent=2)+'\n',
            base/'opencode/config/opencode/AGENTS.md':note('OpenCode',base/'opencode/config/opencode/opencode.json','~/.config/opencode',others),
            base/'vibe/config.toml':vibe,
            base/'vibe/AGENTS.md':note('Mistral Vibe',base/'vibe/config.toml','~/.vibe'),
            base/'dsh/local-only.patch.yml':dsh,
            # zf-qwen --yolo: the default workspace-write preset stops asking; its file sandbox stays.
            base/'dsh/no-approval.patch.yml':('# Written by setup_work_hermes.py for zf-qwen --yolo.\n'
                '- id: permission\n  config:\n    presets:\n'
                '      read-only:\n        sandbox: read-only\n        approval: ask\n'
                '      workspace-write:\n        sandbox: workspace-write\n        approval: never\n'
                '      danger-full-access:\n        sandbox: danger-full-access\n        approval: never\n'),
            # The `acp` profile (Agent Client Protocol, for a terminal or editor client) pins its own route.
            base/'dsh/local-only-acp.patch.yml':f'- id: acp\n  config:\n    provider: local\n    model: {q(model)}\n',
            base/'dsh/local-only-web.patch.yml':(REPO/'shared/work-harness/dsh-local-only-web.patch.yml').read_text()}


def role_max_turns(cfg):
    """Validated private step limits per role: {} when the key is absent.

    A role named here gets that many tool iterations per run, whatever its profile holds;
    a role not named keeps its explicit value, or 16. A change rewrites that role's
    config.yaml, which the Paperclip qualification pins: plan a new acceptance run.
    """
    limits=cfg.get('role_max_turns',{})
    if not isinstance(limits,dict) or set(limits)-COMPANY_ROLES or any(
            isinstance(v,bool) or not isinstance(v,int) or not 8<=v<=100 for v in limits.values()):
        raise ValueError('role_max_turns must map known roles to whole numbers from 8 to 100.')
    return limits


def role_budget_warning_ratio(cfg):
    """Validated private step-budget warning ratio: None when the key is absent.

    Written as agent.budget_warning_ratio into every role profile, so a worker is
    warned once at this fraction of its step limit instead of Hermes's default.
    A change rewrites each role's config.yaml, which the Paperclip qualification
    pins: plan a new acceptance run.
    """
    if 'role_budget_warning_ratio' not in cfg:
        return None
    value=cfg['role_budget_warning_ratio']
    if isinstance(value,bool) or not isinstance(value,(int,float)) or not 0.5<=value<=0.95:
        raise ValueError('role_budget_warning_ratio must be a number from 0.5 to 0.95.')
    return value


DEFAULT_REQUEST_TIMEOUT_SECONDS=120


def route_request_timeouts(cfg):
    """Validated private request timeouts per route: {} when the key is absent.

    Hermes waits this long for a route's first answer; past it the call fails and the
    session moves to its fallback route until the turn ends, and a board card is one
    turn. A route named here gets that many seconds in the root and every role config;
    a route not named keeps 120. A change rewrites each role's config.yaml, which the
    Paperclip qualification pins: plan a new acceptance run.
    """
    timeouts=cfg.get('route_request_timeout_seconds',{})
    if not isinstance(timeouts,dict) or set(timeouts)-set(cfg.get('routes',{})) or any(
            isinstance(v,bool) or not isinstance(v,int) or not 30<=v<=1800 for v in timeouts.values()):
        raise ValueError('route_request_timeout_seconds must map known routes to whole numbers of seconds from 30 to 1800.')
    return timeouts


def company_host(host):
    """Whether an inference address is on company hardware."""
    host=(host or '').lower()
    try:
        return any(ipaddress.ip_address(host) in network for network in COMPANY_NETWORKS)
    except ValueError:
        pass
    if host=='localhost':
        return True
    if host.endswith('.ts.net'):
        return all(DNS_LABEL.fullmatch(label) for label in host.split('.'))
    # A short name; one of digits or 0x... would be read as an IPv4 number, so it is not one.
    return bool(DNS_LABEL.fullmatch(host)) and not host.isdigit() and not re.fullmatch(r'0x[0-9a-f]*',host)


def check_routes(routes):
    """Every route is checked here, since an extra private route is used as given."""
    for key,route in routes.items():
        if key not in {'local','1','2'} and (not isinstance(key,str) or not ROUTE_KEY.fullmatch(key)
                                             or key in RESERVED_ROUTE_KEYS):
            raise ValueError(f'Route key {key!r} must be lowercase letters, digits and hyphens, '
                             'and not local, server1, server2, z1 or z2.')
        url=urlsplit(route['url']) if isinstance(route,dict) and isinstance(route.get('url'),str) else None
        try:
            port_ok=url is not None and (url.port or True)
        except ValueError:
            port_ok=False
        if not (port_ok and all(isinstance(route.get(f),str) and route[f].strip() for f in ('name','model'))
                and type(route.get('context')) is int and route['context']>0
                and url.scheme in {'http','https'} and url.hostname and url.path=='/v1'
                and not (url.username or url.password or url.query or url.fragment)
                and isinstance(route.get('vision',False),bool)):
            raise ValueError(f'Route {key}: name and model must be text, context a positive whole number, url an '
                             'http:// or https:// address whose path is /v1, and vision true or false.')
        if not company_host(url.hostname):
            raise ValueError(f'Route {key}: {url.hostname} is not company hardware. Company inference must stay on company '
                             'hardware: loopback, the tailnet (100.64.0.0/10, fd7a:115c:a1e0::/48, *.ts.net) or a MagicDNS short name.')


def hermes_route_keys(cfg):
    """The route keys that may carry a Hermes session, in fallback order.

    Absent (the private hermes_routes): local then server1, each only while its window reaches
    the floor, as before the input existed. Listed: every key must be a route at the floor."""
    routes=cfg['routes']
    if 'hermes_routes' not in cfg:
        return [key for key in ['local','1'] if routes[key]['context']>=HERMES_CONTEXT_FLOOR]
    keys=cfg['hermes_routes']
    if not isinstance(keys,list) or not keys or not all(isinstance(k,str) for k in keys) or len(set(keys))!=len(keys):
        raise ValueError('hermes_routes must be a non-empty list of distinct route keys.')
    for key in keys:
        if key not in routes:
            raise ValueError(f'hermes_routes names {key}, which is not a configured route.')
        if routes[key]['context']<HERMES_CONTEXT_FLOOR:
            raise ValueError(f"hermes_routes names {key}, whose {routes[key]['context']}-token window is below "
                             f"Hermes's {HERMES_CONTEXT_FLOOR}-token floor.")
    return list(keys)


def harness_route_keys(cfg):
    """The route keys OpenCode offers (the private harness_routes); absent, the local route only."""
    if 'harness_routes' not in cfg:
        return ['local']
    keys=cfg['harness_routes']
    if (not isinstance(keys,list) or not all(isinstance(k,str) for k in keys) or len(set(keys))!=len(keys)
            or 'local' not in keys or set(keys)-set(cfg['routes'])):
        raise ValueError('harness_routes must list distinct configured route keys, local among them.')
    return list(keys)


def model_policy(cfg):
    """Validate explicit private assignments before any configuration is written."""
    check_routes(cfg['routes'])
    allowed=hermes_route_keys(cfg)
    harness_route_keys(cfg)
    delegated=cfg.get('delegation_model')
    if delegated is None:
        delegated='1' if '1' in allowed else cfg.get('default_model','local')
    if not isinstance(delegated,str) or delegated not in allowed:
        raise ValueError('Delegation requires an approved full-context route.')
    if not isinstance(cfg.get('kanban_auto_decompose',True),bool):
        raise ValueError('kanban_auto_decompose must be true or false.')
    if 'kanban_sleep_compensate' in cfg and not isinstance(cfg['kanban_sleep_compensate'],bool):
        raise ValueError('kanban_sleep_compensate must be true or false.')
    if not isinstance(cfg.get('role_refuse_plugins',False),bool):
        raise ValueError('role_refuse_plugins must be true or false.')
    hold=cfg.get('power_hold_below_percent')
    if hold is not None and (not isinstance(hold,int) or isinstance(hold,bool) or not 1<=hold<=99):
        raise ValueError('power_hold_below_percent must be a whole number from 1 to 99.')
    for name in ['kanban_max_in_progress','kanban_max_in_progress_per_profile']:
        kanban_limit(cfg,name)
    role_max_turns(cfg)
    role_budget_warning_ratio(cfg)
    route_request_timeouts(cfg)
    roles=cfg.get('role_models',{})
    auxiliary=cfg.get('auxiliary_models',{})
    for values,known in [(roles,COMPANY_ROLES),(auxiliary,set(SLOTS))]:
        if not isinstance(values,dict) or set(values)-known:
            raise ValueError('Unknown company model policy assignment.')
        for key in values.values():
            if not isinstance(key,str) or key not in allowed:
                raise ValueError('Company Hermes assignments require an approved full-context route.')
    vision=auxiliary.get('vision','local')
    if vision!='local' and cfg['routes'][vision].get('vision') is not True:
        raise ValueError('Vision stays local until another served route is qualified.')
    return roles,auxiliary


def write(path, content, apply, mode=0o600):
    content = content.encode() if isinstance(content,str) else content
    if path.exists() and path.read_bytes() == content:
        if apply:
            path.chmod(mode)
        return
    print(('WRITE ' if apply else 'WOULD WRITE ')+str(path))
    if not apply:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        backup = path.with_name(path.name+'.backup.'+datetime.datetime.now().strftime('%Y%m%d%H%M%S%f'))
        if path.is_symlink():
            path.rename(backup)
        else:
            shutil.copy2(path, backup)
    tmp = path.with_name(path.name+'.work-ai.tmp')
    tmp.write_bytes(content)
    tmp.chmod(mode)
    tmp.replace(path)


def link(path,target,apply,backup_dir=None):
    if path.is_symlink() and path.resolve()==target:
        return
    print(('LINK ' if apply else 'WOULD LINK ')+str(path))
    if not apply:return
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() or path.is_symlink():
        backup_dir=backup_dir or path.parent
        backup_dir.mkdir(parents=True,exist_ok=True)
        path.rename(backup_dir/(path.name+'.backup.'+datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')))
    path.symlink_to(target)


def install_issue_strategy(target,apply,platform='generic'):
    source=REPO/'shared/skills/issue-strategy'
    if platform not in {'generic','claude-code','hermes','codex'}:
        raise ValueError('Unknown issue strategy adapter.')
    if not (source/'SKILL.md').is_file():
        raise FileNotFoundError('Issue strategy source is missing; use the complete dotfiles checkout.')
    entry=source/'SKILL.md' if platform=='generic' else source/'adapters'/(platform+'.md')
    for path in sorted(source.rglob('*')):
        if path.is_file() and path.suffix in {'.md','.py'} and '__pycache__' not in path.parts:
            relative=path.relative_to(source)
            if relative.parts[0]=='adapters':continue
            content=entry.read_bytes() if relative==Path('SKILL.md') else path.read_bytes()
            write(target/relative,content,apply,0o700 if relative.parts[0]=='scripts' else 0o600)


MAX_KANBAN_IN_PROGRESS=32


def kanban_limit(cfg,name):
    """A private board-limit input: absent means the installer default; otherwise
    a whole number from 1 to MAX_KANBAN_IN_PROGRESS. A bool is not a number here."""
    value=cfg.get(name)
    if value is None and name not in cfg:
        return None
    if isinstance(value,bool) or not isinstance(value,int) or not 1<=value<=MAX_KANBAN_IN_PROGRESS:
        raise ValueError(f'{name} must be a whole number from 1 to {MAX_KANBAN_IN_PROGRESS}.')
    return value


def hermes_config(existing, routes, workspace, default='local', company_roles=False, auxiliary_models=None, delegation_model=None, auto_decompose=True, kanban_max_in_progress=2, kanban_max_in_progress_per_profile=1, request_timeouts=None, hermes_routes=None):
    cfg = dict(existing)
    if not isinstance(auto_decompose,bool):
        raise ValueError('kanban_auto_decompose must be true or false.')
    for name,value in [('kanban_max_in_progress',kanban_max_in_progress),
                       ('kanban_max_in_progress_per_profile',kanban_max_in_progress_per_profile)]:
        if kanban_limit({name:value},name) is None:
            raise ValueError(f'{name} must be a whole number from 1 to {MAX_KANBAN_IN_PROGRESS}.')
    policy={'routes':routes,'auxiliary_models':{} if auxiliary_models is None else auxiliary_models,
            **({} if hermes_routes is None else {'hermes_routes':hermes_routes})}
    _,auxiliary_models=model_policy(policy)
    allowed=hermes_route_keys(policy)
    timeouts=route_request_timeouts({'routes':routes,'route_request_timeout_seconds':{} if request_timeouts is None else request_timeouts})
    provider = provider_name
    if default not in allowed:
        raise ValueError('Hermes main routing requires an approved route with at least 64K context.')
    # A fallback entry carries its own address and key: Hermes's fallback resolver builds the
    # client from the entry and does not look the provider up under providers:, so an entry
    # with only provider and model failed with "provider not configured" (seen 2026-12-03
    # to 2026-12-10, while server1 was down; `hermes fallback check --live` reports it).
    def route_entry(key):
        return {'provider':provider(key),'model':routes[key]['model'],'base_url':routes[key]['url'],
                'api_key':'selfhosted','api_mode':'chat_completions'}
    # Only the routes hermes_routes lists (absent: local and server1 at the 64K floor) carry
    # a full Hermes session, in its order. Every route stays a provider: a card can pin one.
    fallback=[route_entry(key) for key in allowed if key!=default]
    cfg['model'] = {'provider':provider(default),'default':routes[default]['model']}
    cfg['providers'] = {provider(key): {'name':provider(key),'base_url':r['url'],'api_key':'selfhosted',
        'api_mode':'chat_completions','model':r['model'],
        'request_timeout_seconds':timeouts.get(key,DEFAULT_REQUEST_TIMEOUT_SECONDS),
        'models':{r['model']:{'context_length':r['context'],'supports_vision':supports_vision(key,r)}}}
        for key,r in routes.items()}
    for old,new in [('z1','server1'),('z2','server2')]:
        cfg['providers'][old]=dict(cfg['providers'][new],name=old)
    cfg.pop('fallback_model',None)
    cfg['fallback_providers'] = fallback
    cfg['model_aliases'] = {}
    aux = dict(cfg.get('auxiliary',{}))
    for slot in SLOTS:
        entry = dict(aux.get(slot,{}) if isinstance(aux.get(slot,{}),dict) else {})
        selected=auxiliary_models.get(slot,'local' if slot=='vision' else default)
        slot_fallback=[route_entry(key) for key in allowed if key!=selected]
        entry.update({'provider':provider(selected),'model':routes[selected]['model'],
            'base_url':routes[selected]['url'],'api_key':'selfhosted',
            'api_mode':'chat_completions','fallback_chain':[] if slot=='vision' else slot_fallback})
        aux[slot] = entry
    cfg['auxiliary'] = aux
    for k in ['memory','skills']:
        cfg.setdefault(k,{})['write_approval'] = True
    cfg.setdefault('terminal',{}).update({'backend':'local','cwd':str(workspace)})
    cfg.setdefault('kanban',{}).update({'dispatch_interval_seconds':10,
        'auto_decompose':auto_decompose,'max_in_progress':kanban_max_in_progress,
        'max_in_progress_per_profile':kanban_max_in_progress_per_profile})
    if company_roles:
        cfg['kanban'].update({'default_assignee':'zf-developer','orchestrator_profile':'zf-planner'})
    cfg.setdefault('agent',{}).update({'api_max_retries':1,'auto_recovery_cycles':1,
        'tool_use_enforcement':True,'intent_ack_continuation':True})
    if delegation_model is None:
        delegation_model='1' if '1' in allowed else default
    if not isinstance(delegation_model,str) or delegation_model not in allowed:
        raise ValueError('Delegation requires an approved full-context route.')
    delegation=cfg.setdefault('delegation',{})
    delegation.update({'provider':provider(delegation_model),'model':routes[delegation_model]['model'],
        'fallback_providers':[route_entry(k) for k in allowed if k!=delegation_model]})
    for key,value in {'max_concurrent_children':3,'max_spawn_depth':1,'oneshot_max_children':6,
                      'max_iterations':12,'child_timeout_seconds':300,'worktree_isolation':True}.items():
        delegation.setdefault(key,value)
    # Model-backed media tools may route to cloud providers independently of auxiliary.*.
    tools=['browser','clarify','code_execution','computer_use','delegation','file',
           'kanban','memory','session_search','skills','terminal','todo','vision','web']
    cfg.setdefault('platform_toolsets',{})['cli'] = tools
    return cfg


def paperclip_context(metadata, api_base):
    """Paperclip 2026.1106 context v2; no API key is stored in the workspace context."""
    from uuid import UUID
    company=str(UUID(metadata['company_id']))
    return {'version':2,'currentProfile':'company','profiles':{
        'default':{},'company':{'apiBase':api_base,'companyId':company,'persona':'board'}}}


def company_shell_text(existing):
    """Put managed launchers after shell/package-manager PATH initialization."""
    start='# >>> company managed launchers >>>'
    end='# <<< company managed launchers <<<'
    existing=re.sub(re.escape(start)+r'.*?'+re.escape(end)+r'\n?', '', existing, flags=re.S)
    return existing.rstrip()+f'\n\n{start}\nexport PATH="$HOME/.local/bin:$PATH"\n{end}\n'


def repair_paperclip_shim(path, stable_node, apply):
    """Keep an existing managed CLI payload; repair only its Homebrew Node pin."""
    if path.is_symlink() or not path.is_file() or not stable_node.is_file():return
    raw=path.read_bytes()
    if not raw.startswith((b'#!/bin/sh',b'#!/bin/bash')):return
    text=raw.decode()
    fixed=re.sub(r'/opt/homebrew/Cellar/node/[^/\s\"\x27]+/bin/node',str(stable_node),text)
    if fixed!=text:write(path,fixed,apply,stat.S_IMODE(path.stat().st_mode))


def existing_tailscale_cli(home, apply, executable=Path('/Applications/Tailscale.app/Contents/MacOS/Tailscale')):
    """Keep the native bundle's argv[0]; a direct symlink can crash its CLI."""
    path=home/'.local/bin/tailscale'
    marker='# Managed by dotfiles: native Tailscale CLI'
    if not executable.is_file():return
    if path.is_symlink():
        if path.resolve()!=executable.resolve():return
    elif path.exists():
        try:managed=marker in path.read_text()
        except (UnicodeError,OSError):managed=False
        if not managed:return
    write(path,'#!/bin/sh\n'+marker+'\nexec '+shlex.quote(str(executable))+' "$@"\n',apply,0o755)


def company_skill(w,state):
    return f'''---
name: company-coding-stack
description: Run company coding work through approved local models or Enterprise Claude Code.
---

Use absolute launchers under `{state}/bin` (desktop PATH is minimal):
`zf-local` or `zf-qwen` (Qwen 4 on the work Mac), `zf-server1` (GLM), `zf-server2` (Muse
Glimmer 1.5 Heretic since 2026-12-25; it still answers to the gpt-oss name),
`zf-claude` (real Enterprise Claude Code), `zf-zq local|server1|server2|<route> "prompt"`,
`zf-status`, `zf-decide` (JSON on stdin), `zf-orca dispatch --agent claude`.
Use `ZF_MODEL=1|2|local|<route>` to choose the Orca model; the Claude adapter is read-only.
`<route>` is another route key in the private config; `zf-status` lists every route.
For edits use native Hermes tools or an approved Claude Code launcher with a bounded file/task contract
and check its diff and tests independently. Do not mistake a successful process
exit for a correct result. Since 2026-12-25 server2 serves 131,072 tokens and images;
the private config records the window this workstation uses. A route carries a
Hermes session (main, fallback, delegation) only when the private hermes_routes
lists it and it meets the 64K floor; when that list is absent, local and server1.
Start company work in `{w}`, personal work in `~/Git`. Do not copy personal
credentials, histories or memories into company repositories. Keep workspace
documentation and workstation state outside the sibling repositories.
For Desktop setup read `{state}/DESKTOP-SETUP.md` when present. Company-only
device roles are zf-planner, zf-developer and zf-reviewer; the work Mac's host
gateway serves them. Native Desktop requires Capabilities → Plugins → Desktop:
Kanban and Desktop: Bots enabled. Backend kanban tools do not enable the pane;
browser preferences are separate. A user-confirmed setup flag is not automated
UI verification. Preserve live work if the gateway refuses a listener restart.
Paperclip is a separate company issue/agent/project board, not a mirror of Hermes
Kanban. Use `{state}/bin/zf-paperclip agent list --json`,
`{state}/bin/zf-paperclip project list --json`, or
`{state}/bin/zf-paperclip issue get <identifier> --json`.
The private context pins the company and server; do not use an unscoped default
client or copy another machine's agent IDs. Read WORKSTATION.md for current IDs.
For requested tracked multi-stage work, the enrolled Hermes team can run under
Paperclip using native hermes_local, retaining its own models, tools and memory.
Read `{state}/PAPERCLIP-HERMES.md` and the private qualification receipt first.
Use `zf-orchestrate --request REQUEST.json` to preview a native request graph;
`--apply --start` requires accepted qualification. One isolated worktree holds
fixed-owner children: plan -> develop -> independent review for coding, or
analysis -> review for a decision brief. Their parent performs final approval
after all children succeed. Analysis implies no code or policy adoption.
Private projects need explicit team access; no automatic access grant is made.
Small direct work and independent side investigations can stay in Hermes.
Do not mirror an executing Paperclip issue to Kanban or send it back to intake.
Claude-backed agents remain available when their harness is appropriate.
Inspect that same issue and its runs. A comment can wake
the assignee: do not also invoke a heartbeat or create a duplicate. Reconcile
unknown writes first. On auth/permission errors stop and report; never mint or
forge a token. Timer heartbeats stay off. A Paperclip-owned Hermes worker uses
its ephemeral paperclip-run callback, not intake, raw curl or token files.
Never dispatch the same issue recursively. Native dependencies and a local
predecessor-termination gate enforce phase order. Changes holds require bounded
coordinator rework. Fresh sessions avoid stale callback credentials.
Paperclip's Claude adapters invoke claude directly with their own environment. Pin the
self-hosted child model and CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1 there separately
from work-ai; keep the engine, permissions and heartbeat policy. Preserve native
typed environment/secret bindings instead of storing redaction placeholders.
A task-scoped assigneeAdapterOverrides.adapterConfig.extraArgs grant can permit
Read/Edit for an exact owned file. It does not grant arbitrary repository writes.
Keep the native issue-disposition step executable. If the operator owns final
acceptance, reconcile all runs and queued continuations before closing the issue
and removing the temporary grant. Process success alone does not accept an edit.
Use `{state}/bin/zf-orca dispatch --agent claude --cwd <scratch> "<question>"`
for bounded read-only lanes; `inspect <lane>` retrieves the result. This company
wrapper does not provide an Orca edit adapter or a Paperclip-to-Orca handoff.
Orca reports semanticOutcome unknown: independently check the answer/artifacts.
Its read-only adapter may refuse shell commands and files outside the selected
cwd. Supply a sanitized current-state inventory in the prompt, or perform those
checks separately; do not turn a denied check into a claim that software is
missing. Distinguish package installation channel from Enterprise account auth.
Git commits, review, CI and deployment remain separate authorized steps; neither
board nor lane completion grants permission to publish. A Paperclip Claude agent must use the
real Claude Code CLI engine (adapterConfig.engine: cli) with approved model/tier
environment; do not rely on an unset engine's current default. There is no
community broker/ship service connected to this workstation.
An accepted read-only issue does not qualify Paperclip editing. Require a native
edit's actual file/tests; exit zero with denied tools is not acceptance. Use
only authorized owned-path Edit/Read selectors (absolute // paths), not
Write(path). Respect native execution-reconciliation guards and revoke temporary
grants; never reset state or duplicate an issue to evade them.
Named boards keep current tasks under ~/.hermes/kanban/boards/<board>/kanban.db;
the root kanban.db may be legacy. Inspect the intended board before counting
workers, and keep input/dependency/ownership holds separate from model failover.
AnyJev is advisory; keep uncertain work visible for review.
Hermes automatically falls back between the routes hermes_routes lists, in its order
(the local model, Qwen 4, and server1 when it is absent), on
provider failures; its delegated and text auxiliary calls have their own approved
chains. Vision stays on the verified local multimodal route unless auxiliary_models
assigns it to a listed route marked vision. server2 is a main fallback only when
hermes_routes lists it. Use the real zf-claude CLI for Enterprise work, never its subscription
token in a generic inference client. A model-quality problem needs an independent
check and bounded escalation, not an invented confidence threshold.
Use actual profile names from the roster: zf-planner, zf-developer, zf-reviewer.
Before authorized worker execution, write its scope, isolated worktree, owned
paths, prohibited actions, acceptance commands and stop condition. Approvals
being off is not by itself a reason to hold authorized work indefinitely. A
written contract is not an OS sandbox. Respect explicit operator ownership and
real permission denials; reconcile the same run and artifacts before release or
retry. Model fallback never unblocks a card or transfers ownership.
For CTO-level issue/backlog analysis, load the issue-strategy skill. It produces
evidence-backed problem/option/priority recommendations, including non-code
interventions; analysis alone never assigns, closes or implements issues.
Private config role_models and auxiliary_models preserve explicit route
assignments across installer refreshes. Use dotfiles docs/company-model-policy.md
and scripts/probe_work_models.py to qualify a candidate policy with synthetic
evidence, then independently check bounded native tasks. Do not confuse direct
API probes with native adapter acceptance or HTTP 200 with applied reasoning
controls. Effort differs by model/template. Real zf-claude accepts --effort for a
session; inherited CLAUDE_CODE_* effort variables are scrubbed by the wrapper.
Keep AnyJev advice separate from deterministic context/modality/policy gates.
For roaming SSH read WORKSTATION.md and dotfiles docs/company-connectivity.md.
An existing Tailscale app may already belong to the company tailnet; check it
before installing another client or changing membership/routes. Native macOS
Remote Login over an approved transport preserves the existing SSH identity.
Bonjour names help only on the same LAN. A restricted outbound SSH bastion can
keep tailnets separate; it needs a verified endpoint and end-to-end host keys.
An SSH-only Cloudflare Access route can also preserve tailnets: exact operator
Service Auth policy, origin audience validation, native SSH pin, loopback SSH
only and a supervised connector. Keep operator and connector credentials in
separate private files, with expiry/revocation details in workstation inventory.
The connector needs outbound TCP 7844 and GUI login. Retain a LAN alias and
preserve active relay sessions. Verify a saved LuLu Always rule on the actual
binary with a fresh process; another program's TCP success is insufficient.
Qualify SSH nonce, denied Access/native-auth controls and connector restart
recovery. A same-LAN public-edge round trip is not different-network acceptance.
Server1/server2 are friendly server route names, not model families. Legacy z1/z2
providers, zf-z1/zf-z2 launchers and numeric 1/2 selectors remain compatibility
aliases. Read the served model/context; a host can run several models, including
models excluded by company policy or non-coding embedding/ASR services.
For independent investigation/review work, use native delegate_task with 2–3
concrete leaf tasks when it improves the task. State owned paths, inputs,
acceptance and stop conditions. Native Hermes agents can use tools directly;
Claude Code CLI is an optional harness, not a mandatory step or a cloud model.
Delegated children default to full-context Server1, with the other listed routes as
fallback; a route hermes_routes does not list serves bounded Claude Code/direct work.
The company defaults allow 3 concurrent children, 6 total in a one-shot session,
one spawn level, 12 child iterations and a 300-second child deadline. Explicit
operator limits survive refresh. Keep subagent_auto_approve off. Use isolated
Git worktrees for parallel edits and integrate returned diffs deliberately;
worktree isolation is not a security sandbox and does not apply outside Git.
Current queued dir-workspace cards retain one Kanban writer per profile. Do not
raise shared-directory writer concurrency or change live task ownership merely
to increase the agent count. Read-only side tasks can run independently; verify
artifacts and actual native child sessions rather than reporting a planned fan-out.
'''


def sleep_compensate_notice(cfg):
    """The per-board follow-up that makes run timers sleep-aware, or None when off."""
    if not cfg.get('kanban_sleep_compensate'):return None
    script=Path(__file__).resolve().parent/'setup_work_sleep_compensate.py'
    return ('Sleep-aware run timers: run python3 '+str(script)+
            ' --board <board> --apply (dry run first) so closing the lid pauses '
            'workers instead of killing them on wake.')



def managed_command(name,home):
    """The copy setup manages in ~/.local/bin when it is there, else the first on PATH, else where it will be.

    Asking PATH first made the private config depend on the caller's shell: on 2026-12-26 a run from a shell
    without ~/.local/bin first would have pointed the stack at a global npm copy of paperclipai two releases old."""
    managed=home/'.local/bin'/name
    if managed.is_file() and os.access(managed,os.X_OK):return str(managed)
    return shutil.which(name) or str(managed)

def main():
    import yaml
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path.home()/'zenithflow')
    p.add_argument('--from-config',type=Path,help='Refresh an existing private workstation config')
    p.add_argument('--hermes-home',type=Path)
    p.add_argument('--scope',choices=['workspace','device'],default='workspace')
    p.add_argument('--enterprise-org')
    p.add_argument('--z1-port',type=int,default=8001)
    p.add_argument('--z2-port',type=int,default=8002)
    p.add_argument('--local-port',type=int,default=8080)
    p.add_argument('--decide-port',type=int,default=8137)
    p.add_argument('--paperclip-port',type=int,help='3100 on work Mac; 13100 for personal-Mac relay')
    p.add_argument('--default-model',choices=['local','1'],default='local')
    p.add_argument('--local-context',type=int,default=131072)
    p.add_argument('--local-model',choices=sorted(LOCAL_MODELS),
                   help='Model the local llama-server serves: qwen for a new setup, gemma to roll back. '
                        'A refresh keeps the saved one unless this is given.')
    p.add_argument('--sleep-compensate',action='store_true',dest='sleep_compensate',
                   help='Record that this workstation wants sleep-aware run timers; the follow-up command is printed')
    p.add_argument('--apply',action='store_true')
    a=p.parse_args()
    saved={}
    if a.from_config:
        saved=json.loads(a.from_config.expanduser().read_text())
        a.workspace=Path(saved['workspace']);a.hermes_home=Path(saved['hermes_home'])
        a.scope=saved['scope'];a.enterprise_org=saved['enterprise_org']
        a.default_model=saved.get('default_model','local')
        for key,attr in [('1','z1_port'),('2','z2_port'),('local','local_port')]:
            from urllib.parse import urlsplit
            setattr(a,attr,urlsplit(saved['routes'][key]['url']).port)
        a.local_context=saved['routes']['local']['context']
        a.local_model=a.local_model or next((k for k,(_,m) in LOCAL_MODELS.items()
                                             if m==saved['routes']['local'].get('model')),None)
        a.decide_port=urlsplit(saved['decide_url']).port
        a.paperclip_port=urlsplit(saved['paperclip_api_base']).port if saved.get('paperclip_api_base') else a.paperclip_port
    a.local_model=a.local_model or 'qwen'
    if not a.hermes_home or not a.enterprise_org:
        p.error('--hermes-home and --enterprise-org are required unless --from-config is used')
    w=a.workspace.expanduser().resolve();state=w/'.workstation'
    if a.apply:
        state.mkdir(parents=True,exist_ok=True)
        state.chmod(0o700)
    hh=a.hermes_home.expanduser().resolve();home=Path.home()
    name,model=LOCAL_MODELS[a.local_model]
    routes={'local':dict(name=name,model=model,context=a.local_context,url=f'http://127.0.0.1:{a.local_port}/v1')}
    saved_routes=saved.get('routes',{})
    # Organization routes: the saved name, model and window win over the built-in ones, so a
    # refresh never changes what a workstation recorded. The built-in vision flag belongs to
    # the built-in model; the port comes from the saved URL, as above.
    for key,port in [('1',a.z1_port),('2',a.z2_port)]:
        name,model,context,vision=SERVER_ROUTES[key];kept=saved_routes.get(key,{})
        routes[key]=dict(name=kept.get('name',name),model=kept.get('model',model),
                         context=kept.get('context',context),url=f'http://127.0.0.1:{port}/v1')
        if 'vision' in kept:routes[key]['vision']=kept['vision']
        elif vision is not None and routes[key]['model']==model:routes[key]['vision']=vision
    # Extra private routes (an inference host's other engines) are kept as given; model_policy checks them.
    routes.update({key:route for key,route in saved_routes.items() if key not in routes})
    claude_dir=home/'.claude' if a.scope=='device' else state/'claude-enterprise'
    paperclip_port=a.paperclip_port or (3100 if a.scope=='device' else 13100)
    paperclip_base=f'http://127.0.0.1:{paperclip_port}'
    cfg={'workspace':str(w),'scope':a.scope,'hermes_home':str(hh),'routes':routes,
         'default_model':a.default_model,
         'enterprise_org':a.enterprise_org,'claude_config_dir':str(claude_dir),
         'hermes':str(home/'.local/bin/hermes'),'claude':shutil.which('claude') or '/opt/homebrew/bin/claude',
         'orca':shutil.which('orca') or '/opt/homebrew/bin/orca',
         'paperclip':managed_command('paperclipai',home),
         'paperclip_api_base':paperclip_base,'paperclip_context':str(state/'paperclip-context.json'),
         'decide_url':f'http://127.0.0.1:{a.decide_port}',
         'decide_key_file':str(state/'secrets/decide-api-key'),
         'harnesses':{'opencode':shutil.which('opencode') or '/opt/homebrew/bin/opencode',
                      'vibe':managed_command('vibe',home),'dsh':DSH}}
    for name in ['role_models','auxiliary_models','delegation_model','kanban_auto_decompose',
                 'kanban_max_in_progress','kanban_max_in_progress_per_profile','role_max_turns',
                 'role_budget_warning_ratio','kanban_sleep_compensate','role_refuse_plugins','power_hold_below_percent',
                 'route_request_timeout_seconds','hermes_routes','harness_routes']:
        if name in saved:cfg[name]=saved[name]
    if a.sleep_compensate:cfg['kanban_sleep_compensate']=True
    _,auxiliary_models=model_policy(cfg)
    write(state/'config.json',json.dumps(cfg,indent=2)+'\n',a.apply)
    others=[(key,routes[key]) for key in harness_route_keys(cfg) if key!='local']
    for path,text in harness_files(routes['local'],state,others).items():
        write(path,text,a.apply)
    # zf-qwen --offline for DeepSeek Harness: its sandbox calls the `sandbox-exec` on PATH; this
    # wrapper adds loopback-only network rules. Outside workspaces and /tmp: dsh lets commands write there.
    write(home/'.local/libexec/zf-dsh-netshim/sandbox-exec',
          (REPO/'shared/work-harness/dsh-sandbox-exec-netshim.sh').read_bytes(),a.apply,0o700)
    link(state/'harness/opencode/config/opencode/plugins/ai-policy',REPO/'shared/opencode/plugins/ai-policy',a.apply)
    repair_paperclip_shim(Path(cfg['paperclip']),Path('/opt/homebrew/opt/node/bin/node'),a.apply)
    metadata=state/'paperclip.json'
    if metadata.exists():
        context=paperclip_context(json.loads(metadata.read_text()),paperclip_base)
        write(state/'paperclip-context.json',json.dumps(context,indent=2)+'\n',a.apply)
    else:
        print('INFO company Paperclip metadata not provisioned; zf-paperclip will refuse API commands.')
    if a.scope=='device':
        existing_tailscale_cli(home,a.apply)
        shell=home/'.zshrc'
        if shell.is_symlink():
            print('ACTION REQUIRED: put ~/.local/bin first after all PATH initialization in the source of .zshrc; symlink preserved.')
        else:
            write(shell,company_shell_text(shell.read_text() if shell.exists() else ''),a.apply)
        registry=[]
        for line in (REPO/'shared/llm/models.conf').read_text().splitlines():
            fields=line.split()
            if fields and fields[0].split(',')[0] in {'1','2'}:
                key=fields[0].split(',')[0]
                from urllib.parse import urlsplit
                fields[4]=str(urlsplit(routes[key]['url']).port)
                registry.append(' '.join(fields))
        if len(registry)!=2:
            raise ValueError('Both organization registry rows are required')
        write(home/'.config/ai-policy/device-models.conf','\n'.join(registry)+'\n',a.apply)
        for name in ['claude-z','zq']:
            target=state/'bin'/name
            write(target,(REPO/'shared/bin'/name).read_bytes(),a.apply,0o700)
            link(home/'.local/bin'/name,target,a.apply)
        for name in ['z1','z2']:
            link(home/'.local/bin'/name,state/'bin/claude-z',a.apply)
    write(state/'bin/work-ai',(REPO/'shared/bin/work-ai').read_bytes(),a.apply,0o700)
    for directory in [state/'bin',home/'.local/bin']:
        for name in NAMES:
            dst=directory/name; target=state/'bin/work-ai'
            link(dst,target,a.apply)
    hp=hh/'config.yaml'; existing=yaml.safe_load(hp.read_text()) if hp.exists() else {}
    # The dispatcher reads kanban.auto_decompose and the board limits from this root
    # config; the limits it reads once at start, so a change needs a gateway restart.
    # The private kanban_* inputs are applied here and nowhere else.
    write(hp,yaml.safe_dump(hermes_config(existing or {},routes,w,a.default_model,
        company_roles=a.scope=='device',auxiliary_models=auxiliary_models,
        delegation_model=cfg.get('delegation_model'),
        auto_decompose=cfg.get('kanban_auto_decompose',True),
        kanban_max_in_progress=cfg.get('kanban_max_in_progress',2),
        kanban_max_in_progress_per_profile=cfg.get('kanban_max_in_progress_per_profile',1),
        request_timeouts=cfg.get('route_request_timeout_seconds'),
        hermes_routes=cfg.get('hermes_routes')),sort_keys=False),a.apply)
    # Scope the hook on the personal Mac; the work Mac permits approved routes in every directory.
    hook={'type':'command','command':str(state/'bin/work-ai')+' hook'}
    for cd in {home/'.claude',claude_dir}:
        f=cd/'settings.json';settings=json.loads(f.read_text()) if f.exists() else {}
        entries=settings.setdefault('hooks',{}).setdefault('UserPromptSubmit',[])
        if not any(hook in e.get('hooks',[]) for e in entries):entries.append({'hooks':[hook]})
        if cd==claude_dir:
            settings.update({'forceLoginMethod':'claudeai','forceLoginOrgUUID':a.enterprise_org})
        write(f,json.dumps(settings,indent=2)+'\n',a.apply)
    soul=hh/'SOUL.md'
    text=soul.read_text() if soul.exists() else '# Company coding coordinator\n'
    marker='<!-- work-ai-policy -->'
    text=text.split(marker)[0].rstrip()+'\n\n'+marker+f'''
Company workspace: {w}. Personal repositories: ~/Git. Read WORKSTATION.md and
the selected repository's instructions before working. Approved inference:
the Work Mac's local {routes['local']['model']}, organization z1/z2, and real Claude Code signed into
the company Enterprise organization. Use the company launchers in
{state}/bin. Do not use personal cloud keys, subscription OAuth in Hermes,
Pangolin, Alibaba Cloud or hosted Qwen, Lumo, or unapproved model fallbacks for company work.
AnyJev at loopback is advisory routing, never authority to close cards or merge.
Retain memory and skill write approvals. Preserve dirty work; verify artifacts
and tests independently. Do not send communications unless specifically asked.
'''
    write(soul,text,a.apply)
    skill=company_skill(w,state)
    write(hh/'skills/autonomous-ai-agents/company-coding-stack/SKILL.md',skill,a.apply)
    install_issue_strategy(hh/'skills/management/issue-strategy',a.apply,'hermes')
    install_issue_strategy(w/'.claude/skills/issue-strategy',a.apply,'claude-code')
    install_issue_strategy(claude_dir/'skills/issue-strategy',a.apply,'claude-code')
    if a.scope=='workspace':
        codex_skill=state/'skills/codex/issue-strategy'
        install_issue_strategy(codex_skill,a.apply,'codex')
        alias=home/'.codex/skills/issue-strategy'
        old_target=w/'.claude/skills/issue-strategy'
        if (not alias.exists() and not alias.is_symlink()) or (alias.is_symlink() and alias.resolve() in {old_target,codex_skill}):
            link(alias,codex_skill,a.apply,state/'backups')
        else:
            print('INFO existing Codex issue-strategy installation retained; company copy is under .workstation/skills/codex.')
    notice=sleep_compensate_notice(cfg)
    if notice:print(notice)
    print('Configuration prepared. Services and authentication require independent live verification.')


if __name__=='__main__':main()
