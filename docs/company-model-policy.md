# Company model and effort qualification

Use with [company Hermes setup](company-hermes.md). Qualify the deployed model
and native adapter on the work Mac. Model discovery, process completion and an
accepted artifact are different checks. Company source stays with approved
local/organization inference or real Enterprise Claude Code.

## Durable assignments

The private `.workstation/config.json` accepts optional `role_models` and
`auxiliary_models` maps. Route keys are those the private `hermes_routes` lists
(absent: `local` and `1`, server1); omitted entries retain the workspace default. This is a **candidate**, requiring acceptance on
the target before adoption:

```json
{
  "role_models": {
    "zf-planner": "1",
    "zf-developer": "local",
    "zf-reviewer": "1"
  },
  "auxiliary_models": {
    "title_generation": "local",
    "memory_query_rewrite": "local",
    "profile_describer": "local",
    "review": "1",
    "background_review": "1",
    "kanban_decomposer": "1",
    "goal_judge": "1"
  }
}
```

Both installers preserve explicit assignments on refresh. Each auxiliary gets
the other listed routes as fallback, in `hermes_routes` order. Vision stays local
without a fallback unless it is assigned to a listed route whose private entry says
`"vision": true`. Specialist main calls follow the role selection; delegation independently defaults
to the qualified Server1 route (or the private delegation_model override). A route
`hermes_routes` does not list is rejected here; it remains available for bounded
direct/Claude tasks and for a card's own model pin. `setup_work_desktop.py` applies
the list to the role profiles too, so a role may be assigned any listed route;
Paperclip enrollment still takes a role only on `local` or `1`.
Every route stays on company hardware: the installer and work-ai accept only loopback
and tailnet addresses, so a cloud provider's OpenAI-compatible endpoint cannot be added
as a route or used through one. How routes, `hermes_routes` and `harness_routes` are recorded:
[company Hermes setup](company-hermes.md#routes-in-the-private-config). Per-card pins and running
session snapshots are separate: inspect them before changing configuration.

Dry-run `setup_work_hermes.py --from-config <private-config>`, then
`setup_work_desktop.py --from-config <private-config>` on the company-only
device. Inspect changes before adding `--apply`. Preserve explicit turn/budget
overrides, active jobs and dirty work; do not restart an active gateway. These
installers neither benchmark models nor accept recommendations automatically.

## Effort

Effort names are specific to a model and adapter. Start a bounded Enterprise
task at its account/model default; compare lower effort for supervised
classification/formatting and higher effort for difficult diagnosis or review.
Reduce scope and supply relevant evidence before raising budgets. Avoid a
global maximum-effort setting.

- Enterprise Claude Code accepts session-scoped `--effort`. Verify the installed
  CLI and resolved model; organization limits apply. The managed wrapper scrubs
  inherited `CLAUDE_CODE_*` variables, including effort, so pass the flag
  explicitly. Do not restore personal routing environment.
- Gemma's and Qwen's thinking control belongs to the chat template, and the work
  Mac's server caps Qwen's thinking at 16,384 tokens (`--reasoning-budget`). A
  Claude effort flag does not establish that llama.cpp applied it.
- GPT-OSS supports low/medium/high reasoning; its deployed server must translate
  the request into its Harmony template. Advertised context does not enlarge
  the organization's served window.
- Inspect server1's actual server/template before assigning an effort control.
  HTTP 200 may mean an unknown option was ignored. Do not invent a Hermes YAML
  effort key or claim requested effort was effective without evidence.

Primary sources: [Claude Code model/effort configuration](https://code.claude.com/docs/en/model-config),
[Gemma thinking](https://ai.google.dev/gemma/docs/capabilities/thinking),
[GPT-OSS model card](https://huggingface.co/openai/gpt-oss-120b),
[GLM-5.3-Flash release](https://z.ai/blog/glm-5.3-flash).

## Synthetic probes

`scripts/probe_work_models.py` sends synthetic evidence serially to loopback
routes from the private config. It never executes returned tool calls or code.
Its JSON, unknown-preservation, decision, planted-defect and tool-argument
oracles run correct/incorrect controls first. Receipts include requested/served
model, context, fixture/harness hashes, wall time, numeric usage, outcomes and
requested controls. Dedicated reasoning fields are excluded; a malformed server
can mix reasoning into answer content, so keep receipts private. This direct-API smoke
test is not a general model ranking, native-agent qualification or calibration
of business judgment. It does not measure first-token latency or incremental
subscription expense.

```sh
python3 -B scripts/probe_work_models.py \
  --from-config ~/zenithflow/.workstation/config.json \
  --output ~/zenithflow/.workstation/acceptance/models/baseline.jsonl
```

The default is a dry run. Add `--run` to send inference. Existing output files
are never overwritten. Each result flushes immediately; no retries occur. The
full default sends 24 requests with a 120-second deadline each. Start with one
route and `--repeats 1` when the machine has active work. Options
`--reasoning-effort low|medium|high` and `--thinking on|off` record requested
controls, not proof they were honored. Size `--max-tokens` for reasoning;
output-limit results are separate from incorrect answers. Retain provider
errors/timeouts and compare the same cases under comparable conditions.

Then run bounded native tasks with independent acceptance in Hermes, real
Claude Code and each relevant integration. Record adapter/server revisions,
actual model, permissions, retries, context overhead and operator corrections.
Reconcile existing job IDs before retrying.

## Integrations

Qualify prompt and scorer agreement before ranking a route. For example, a
scorer expecting only evidence IDs must explicitly request an ID-only array;
expanded citations are not evidence that the underlying decision was wrong.
Retain the old cohort as underspecified and rerun under a new fixture hash.
Thinking-off controls can change formatting or judgment, even when latency
improves. Test each serving template and fallback destination; a local helper's
extra body may be carried into a different provider during failover. Keep
reasoning enabled for consequential decisions unless that task is qualified.

Paperclip's installed adapter schema is authoritative for runner selection.
Where an unset engine defaults to ACP, set `adapterConfig.engine: cli` explicitly
for the accepted native CLI workflow. Use its supported `effort` field for
Enterprise models and verify a new run's actual CLI/model; preserve environment,
instructions, heartbeats and permission policy when patching configuration.

| Component | Verify before changing assignments |
| --- | --- |
| Hermes | Effective main/auxiliary/delegation routes, card pins, isolated failover, Triage dispatch and independently checked output |
| Paperclip | Company context, adapter environment, actual session model/effort, artifacts and heartbeat/duplicate behavior; billing labels are insufficient |
| Orca | Installed adapter, forwarded model/options and lane artifacts; company Claude dispatch is read-only with no Paperclip/edit bridge |
| AnyJev | Actual backend, named distribution, descriptive levels and scoring; uncertainty stays advisory and logprob scores are not calibrated success probabilities |

AnyJev advises route/role selection and does not replace acceptance. Avoid an
extra model call when hard context/modality/policy constraints already decide
the route. Keep Paperclip heartbeats off unless a separate bounded recurring
workflow is authorized. Never assign Hermes a Paperclip task that calls itself.

## Refusal-removed models for single tasks

Muse Glimmer 1.5 30B Heretic (server2, and a bf16 build on inference-server-4) and
Qwen 4 Abliterated (on inference-server-4) are builds whose refusals were removed.
Use one for a single task a standard model refuses, such as analysing or drafting
adversary messaging for training and red-team work, by pinning that card's model and
provider ([how](company-hermes.md#one-task-on-a-refusal-removed-model)). Do not make
one a role's or the workspace's default for that reason.

- Their output may be unmoderated: review it before anyone uses or shares it, as you
  would review a worker's claim.
- Origin differs: Qwen 4 is a Chinese-origin model and Muse Glimmer a US-origin one.
  Check the project's `ai-policy` before sending its material to either.
- inference-server-4 is a test and coding host, not a production service: expect it
  to change or be down, and do not leave work that depends on it unattended.

## Native subagents and compatibility

Server1/server2 name servers, not model families. `zf-server1`, `zf-server2`,
`zf-zq server1|server2` and `ZF_MODEL=server1|server2` are the preferred labels;
legacy z1/z2 provider IDs, zf-z1/zf-z2 launchers and numeric 1/2 selectors still work.
Model menus do not authorize other models hosted on the same server.

Hermes can use native tools and `delegate_task` directly. Claude Code CLI is an
optional execution harness that can itself use agents on its approved pinned
model; its name does not imply Enterprise Claude inference. Paperclip/Orca's
current adapters use that CLI, while native Hermes children do not require it.

Delegation defaults to Server1's qualified full-context route with local fallback.
Set private `delegation_model: local` to select local as primary with approved
server1 fallback. Since 2026-12-25 server2 serves Muse Glimmer 1.5 Heretic with
131,072 tokens (it still answers to the gpt-oss name, which had 49,152); it joins
native Hermes main/child routing only when `hermes_routes` lists it and the private
config records its new window. Child
policy defaults are 3 concurrent, 6 total for a one-shot, one spawn level, 12
iterations and 300 seconds. Explicit native delegation limits survive refresh;
no dangerous-command auto-approval is enabled. These are per-process limits,
not a server-wide admission controller or measured optimal throughput.

The existing Kanban 2-total/1-per-profile writer limits are independent of child
delegation and remain. Queued `dir` jobs may share a working directory: additional
writers need isolated worktrees and explicit owned paths before increasing that
limit. Prefer bounded independent research/review fan-out, then accept artifacts.

For supported Claude Code versions (2.1.257+), the self-hosted launcher sets both
`CLAUDE_CODE_SUBAGENT_MODEL` and `CLAUDE_CODE_SUBAGENT_MODEL_FORCE=1`. The model
variable alone ranks below per-agent definitions and does not change every
built-in agent. The force flag keeps self-hosted child selection on the chosen
approved model. Enterprise launches retain their account's own model selection;
inherited personal route/force variables are scrubbed.
Source: [Claude Code subagent model precedence](https://code.claude.com/docs/en/sub-agents#run-every-subagent-on-one-model).

Paperclip agents launch `claude` directly and keep their own adapter environment;
refreshing `work-ai` does not update that stored environment. Set the same
self-hosted child model and force flag on those approved local/server agents.
Keep their explicit CLI engine, model, heartbeat and permission settings. With
Paperclip 2026.1106.0, native agent PATCH/test routes restore typed redacted env
bindings from the saved agent; preserve those bindings rather than replacing
credentials with display placeholders. All three installed company adapters
passed fresh native hello probes after the separate environment refresh.
