# Company Hermes workspace

For durable per-role/auxiliary assignments and reproducible model/effort checks,
see [company model policy](company-model-policy.md).
For roaming SSH, separate tailnets and a restricted bastion design, see
[company connectivity](company-connectivity.md).

Company repositories live under `~/zenithflow`; personal repositories remain in
`~/Git`. The workspace root is intentionally not a Git repository. Keep device
inventory, private service settings, model weights, logs and memory in
`~/zenithflow/.workstation`, outside every company checkout.

`scripts/setup_work_hermes.py` installs company launchers, a route guard, an
approved-provider Hermes configuration and a company coding skill. It defaults
to a dry run; use `--apply` after inspecting it. Device addresses, Enterprise
organization UUID and credentials are supplied locally, never checked in here.

```sh
uv run --with pyyaml python scripts/setup_work_hermes.py \
  --hermes-home ~/.hermes/profiles/zenithflow --enterprise-org YOUR_ORG_UUID
# Work-only Mac: --scope device --hermes-home ~/.hermes
# Apply the same arguments with --apply after reviewing the proposed paths.
```

The personal Mac gets a separate Hermes profile and Enterprise Claude config
directory. Its ordinary Hermes profile and personal Claude account remain
available. The work-only Mac uses its existing Hermes home and Enterprise
account, with an organization pin. Configuration changes retain timestamped
backups and existing unrelated Claude hooks.

For a workstation that moves networks, point the SSH relay at a stable private
SSH alias and update that alias's `HostName` when its address changes. Verify the
new address against the previous host key first. Loopback model/decision URLs
remain unchanged. After reconnecting, reconcile existing issues and runs before
retrying: a run can be cancelled while a later controller retry finishes the
same issue. Verify inference and a decision through the relay, not just its port.

On a work-only device the ordinary alias installer detects the private device
configuration and refreshes just that setup. It does not install the personal
provider catalog. `~/.config/ai-policy/device-models.conf` also restricts the
ordinary `claude-z` / `zq` registry to server1/server2, including from stale shells.
Refresh directly with `--from-config ~/zenithflow/.workstation/config.json --apply`.

| Launcher | Purpose |
| --- | --- |
| `hermes-zenithflow` | Company Hermes coordinator; the local model (Qwen 4) by default |
| `zf-local` | Real Claude Code using the work Mac's local Qwen 4 |
| `zf-qwen` | The local Qwen 4 in a harness you pick: at a terminal with no arguments it asks (Claude Code, OpenCode, DeepSeek Harness, Mistral Vibe; Enter keeps Claude Code). `--harness NAME` or `ZF_HARNESS` picks without asking; with arguments and no choice it is Claude Code, as scripts expect |
| `zf-server1`, `zf-server2` | Real Claude Code on organization GLM / Muse Glimmer 1.5 Heretic servers (server2 served gpt-oss until 2026-12-25) |
| `zf-claude` | Real Claude Code using the company Enterprise login |
| `zf-zq local\|1\|2\|<route> "prompt"` | Direct model request; `<route>` is any route key in the private config |
| `zf-decide` | AnyJev decision JSON on stdin; reads its credential file |
| `zf-paperclip` | Company-scoped Paperclip issue, agent and project commands |
| `zf-status` | Check model inventory at the configured endpoints |
| `zf-orca dispatch --agent claude ...` | Read-only Orca lane; `ZF_MODEL` selects local/1/2 or another route key |

Hermes Kanban, Paperclip issues and Orca lanes are separate records. Hermes calls
Paperclip/Orca through the terminal. Paperclip can orchestrate the actual Hermes
profiles through its native adapter; its Claude-backed agents are a separate
harness choice. See [Hermes under Paperclip](company-paperclip.md) for the
comparison, accepted qualification, release audit and request-graph review workflow.
The company wrapper supports direct editing and read-only Orca dispatch; no
Paperclip-to-Orca handoff, Orca edit adapter or community shipping service is
configured. Board/lane completion does not authorize publication.

Provision `.workstation/paperclip.json` with the actual `company_id` and approved
agent metadata before refreshing setup. `zf-paperclip` uses a private context,
with explicit company arguments where the native CLI requires them. A personal
Mac uses a separate SSH forward on loopback port 13100 to the work Mac's 3100;
its ordinary Paperclip client/context remains separate. No API credential is
stored in the generated context. Missing metadata fails rather than selecting
another company. Company refreshes also repair a managed Paperclip CLI shim's
stale Homebrew Node pin to the stable `opt/node` path, retaining its pinned CLI
payload and a backup.

```sh
zf-paperclip agent list --json
zf-paperclip project list --json
zf-paperclip issue get ISSUE_ID --json
zf-orca inspect LANE_ID
```

Every model tier and subagent in a self-hosted Claude Code launch uses that
endpoint's served model. Since 2026-12-25 server2 serves Muse Glimmer 1.5 30B Heretic
(`muse-glimmer-1.5-30b-heretic`) with 131,072 tokens and image input; it still answers
to `openai/gpt-oss-120b`, which it served before with 49,152 tokens. Do not inflate a
route's advertised context. [Routes in the private config](#routes-in-the-private-config)
says how a workstation records it.

For CTO-level issue and backlog research, use the installed `issue-strategy`
skill: `/issue-strategy Review OWNER/REPO and recommend decisions`. It evaluates
problems, evidence, business/system tradeoffs, non-code alternatives and proposed
next steps. It does not automatically create cards, mutate issues or implement
fixes. See the [workflow, collector and installation guide](issue-strategy.md).

## Routes in the private config

`routes` in `.workstation/config.json` holds `local` (the work Mac), `1` (server1),
`2` (server2) and any extra route added there. A refresh (`--from-config`) keeps the
saved `name`, `model`, `context` and `vision` of routes 1 and 2, and takes only their
port from the saved URL; a built-in value fills only a field the config lacks. A new
setup records server2 as Muse Glimmer 1.5 Heretic with 131,072 tokens and
`"vision": true`. A workstation set up before December 25 still records
`openai/gpt-oss-120b` with 49,152 tokens, and keeps it until its config changes: to
move it, set route 2's `name`, `model` (`muse-glimmer-1.5-30b-heretic`), `context`
(`131072`) and `"vision": true`, then dry-run the installer before `--apply`.

An extra route is any other key: lowercase letters, digits and hyphens, and not
`server1`, `server2`, `z1`, `z2` or `local`. It needs `name`, `model`, a positive
whole `context` and an `http://` or `https://` `url` whose path is `/v1`; `vision`
(true or false) is optional, so set it only for an engine whose image input has been
checked. The installer keeps an extra route as given and stops with an error when a
field is wrong. gpu-host-4 is a test and coding host on the tailnet (no
tunnel, no key) whose engines have 1,048,576 tokens; beside `local`, `1` and `2`:

```json
"is4-muse":    {"name": "gpu-host-4 Muse Glimmer stock", "model": "muse-glimmer-1.5-30b-stock",
                "context": 1048576, "url": "http://<gpu-host-4>:8031/v1"},
"is4-heretic": {"name": "gpu-host-4 Muse Glimmer Heretic bf16", "model": "muse-glimmer-1.5-30b-heretic-bf16",
                "context": 1048576, "url": "http://<gpu-host-4>:8030/v1"},
"is4-qwen":    {"name": "gpu-host-4 Qwen 4 Abliterated", "model": "qwen4-35b",
                "context": 1048576, "url": "http://<gpu-host-4>:8025/v1"}
```

Every route's address, built-in or extra, must be on company hardware: loopback
(`127.0.0.0/8`, `::1`, `localhost`), Tailscale's ranges (`100.64.0.0/10`,
`fd7a:115c:a1e0::/48`), a name ending in `.ts.net`, or a MagicDNS short name with no
dot. The installer stops on any other address and names the route; in a config edited
by hand, work-ai's route guard, `zf-zq`, `ZF_MODEL` and `zf-status` refuse it. A cloud
provider's endpoint cannot become a route.

Every route is a Hermes provider in the root config, named `server1`, `server2`
(with the `z1` and `z2` copies) or by its key; `setup_work_desktop.py` writes the same
providers into each role's `config.yaml`, which the Paperclip qualification pins, so
plan an acceptance run with a new route. `zf-status` lists every route, and `zf-zq`
and `ZF_MODEL` take any route key.

`hermes_routes` is the ordered list of route keys that may carry a Hermes session:
the root config's main model and `fallback_providers`, the auxiliary slots and their
fallback chains, and delegation with its fallbacks. Absent, it is `["local", "1"]`,
each only while its window reaches 65,536 tokens, which is what the installer did
before the list existed. Every listed key must be a route of at least 65,536 tokens,
or the installer stops. The order is the fallback order: each route falls back to the
other listed routes, in list order. `default_model`, `role_models`,
`auxiliary_models` and `delegation_model` must name listed routes, and the vision
slot stays on the local route unless `auxiliary_models` puts it on a listed route with
`"vision": true`. For example, with server2 recorded at 131,072 tokens:

```json
"hermes_routes": ["local", "1", "2"]
```

`setup_work_desktop.py` applies the same list to the role profiles: a `role_models`
entry may name any listed route, and each role falls back to the other listed routes in
list order. Without the list, role profiles are written as before. A changed list
rewrites each role's `config.yaml`, which the Paperclip qualification pins, and
Paperclip's enrollment still accepts a role only on the local model or server1.

`harness_routes` (default `["local"]`; it must include `local`) lists the routes
OpenCode offers under `zf-qwen`: one provider per route, named as in Hermes, with its
own address, window and image input. OpenCode still starts on the local model; pick
another provider from its model list. Its `ai-policy` plugin still checks each
provider and model against the project's policy. Mistral Vibe and DeepSeek Harness
stay on the local model.

### One task on a refusal-removed model

A single card can run on another route without changing a profile: give the model and
the provider when the card is created, or pin a queued card (`set-model` on a running
card ends its worker):

```bash
hermes kanban --board <board> create "<title>" --body-file contract.md \
  --assignee <profile> --model muse-glimmer-1.5-30b-heretic --provider server2 ...
hermes kanban --board <board> set-model <card id> qwen4-35b --provider is4-qwen
```

The provider must be in the assignee profile's config, which for a role means
`setup_work_desktop.py` has run since the route was added, and the route needs at least
65,536 tokens for Hermes to carry the card. This is the way to send one task to Muse
Glimmer 1.5 Heretic or Qwen 4 Abliterated, models whose refusals were removed; when to
do it, and what to check in the result, is in
[company model policy](company-model-policy.md#refusal-removed-models-for-single-tasks).

## Make the Desktop usable

On a configured machine, review any organization bootstrap before rerunning it.
An alias-only `~/.gitconfig` template can erase scoped identity, signing and
credential includes; back up and preserve/merge those settings. A model menu is
not approval to use every model. Preserve an already-working Claude install and
its company login: package channel and Enterprise authentication are separate.
Tags that install npm packages also need Node/npm prerequisites.

Check `zsh -lic 'command -v hermes'` as well as an absolute launcher. The device
installer puts `~/.local/bin` first at the end of `.zshrc`, after Homebrew/shell
initialization, with backup and an idempotent managed block. An earlier PATH
entry can be shadowed later. A symlinked `.zshrc` is preserved and reported for
an explicit source-file fix. Workspace-only setup does not change personal
shell precedence. A model/version string alone does not distinguish two Hermes
installs; inspect `hermes --version`'s install directory and runtime too.

The private config names the commands the stack starts. For `paperclipai` and
`vibe`, setup writes the managed copy in `~/.local/bin` whenever it exists, and
asks `PATH` only when it does not; before December 26 it asked `PATH` first, so
a run from a shell without the managed block found a global npm `paperclipai`
two releases older than the managed one. If the block is missing (check with
`zsh -ic 'command -v hermes'`), the main installer's dry run lists it as a
`.zshrc` write: apply it with a backup rather than adding the line by hand.

On the company-only work Mac, provision specialist profiles and project boards:

```sh
python3 scripts/setup_work_desktop.py --from-config ~/zenithflow/.workstation/config.json --apply
hermes webapp --build-only
hermes gateway install --no-start-now --if-missing
hermes gateway restart --detach
```

Use the same PyYAML-capable Python as the main setup. This adds `zf-planner`,
`zf-developer` and `zf-reviewer`, pins their main/auxiliary/delegated inference to
approved routes, and gives each its own memory and company skill. The host
gateway serves the profiles. It preserves the default board and existing work.
Company project boards get a repository default workdir; select a project/worktree
for source edits. Use the work Mac's Desktop/relay from a personal machine rather
than creating these device-wide roles in a personal default Hermes installation.

**Required UI step:** in Hermes Desktop, open **Capabilities → Plugins** and
enable **Desktop: Kanban** and **Desktop: Bots**. Hermes 0.23.2 and 0.23.3 ship
Kanban's Desktop pane off by default. Backend `kanban` tools and a running dispatcher do
not enable that pane. This script cannot change renderer-local preferences: it
prints the required switches and writes `.workstation/DESKTOP-SETUP.md` plus
`desktop-readiness.json`, initially `action-required`. After the user enables
them, rerun with `--confirm-desktop-plugins` to record `user-confirmed`; that is
not an automated UI observation or proof of task acceptance. New browser
profiles/origins need their own plugin switches, separate from Electron Desktop.

In Desktop, select the local work-Mac connection, open Bots for the three roles,
then Kanban for the intended board. `hermes profile list`, `hermes kanban boards
list` and `hermes kanban --board <slug> stats` verify backend state. Test a fresh
Triage card and independently check its artifact before declaring readiness.

The optional browser workspace listens only on `127.0.0.1:9120`; `hermes webapp`
opens a private one-use sign-in. Do not publish this listener on the LAN. Enabling
it requires a gateway restart. A live-work refusal means preserve the active
turn/process and wait; do not force a restart. The installed login service and
the currently running gateway are separate states: verify both after a safe
restart. Native Desktop can use the existing gateway while that restart waits.
Hermes uses an approved fallback chain between the local model (Qwen 4) and organization server1.
Each fallback entry carries its own `base_url`, `api_key` and `api_mode`: Hermes's fallback
resolver builds the client from the entry and does not read `providers:`, so entries with only
provider and model failed with "Fallback to local failed: provider not configured" from at
least December 3 to December 10, 2026. `hermes -p <role> fallback check --live` tests each entry.
The selected primary is omitted from its own chain; only the routes the private
`hermes_routes` lists are in it (absent: the local model and server1, each at the
64K main context floor). Other routes remain available for bounded CLI work. Text
auxiliary and explicitly pinned delegated calls have their own approved chains;
vision stays on the verified local multimodal route. Media tools using other cloud
providers are excluded from this profile's toolsets. Memory/skill write approvals
stay on; board intake and dispatch are enabled with a ten-second tick and bounded
worker concurrency.

### Computer use on the work Mac

The `computer_use` toolset is on for the root profile and the three roles
(`setup_work_hermes.py`). After the Desktop app updates Hermes, run `hermes-setup`
(report only) with the managed launcher first on `PATH`: it checks the driver, the
`/Applications/CuaDriver.app` link the driver's shared daemon starts from, and the two
macOS grants. `hermes-setup --apply` repoints the link and changes nothing the company
installer owns: on a work-only device it leaves vision and providers alone. The roles'
model reads no images and their runs are unattended, so desktop work belongs in an
attended session of the root profile. Use, checks and a fix per symptom:
[hermes-computer-use.md](hermes-computer-use.md).

### Faults that look healthy, and the job that repairs two of them and holds the board on low battery

Some faults leave every status green and stop the work. Two have been seen on
a work Mac, each silent until someone needed the thing:

- **The Paperclip service on a removed program file.** Homebrew upgraded Node
  and removed the build the service had been started from. The service went
  on answering its health endpoint for about thirty hours, the audit passed,
  and every run it was asked to start failed at once (`spawn … ENOENT`). The
  audit now reads the program file of the process listening on the service's
  port and fails `service_runtime_present` when that file is gone; its report
  carries the path under `service.runtime`. A removed file keeps its old name
  in the system's listing, which is what makes this readable. The same loss
  can be read ahead of time: `service_launcher_unversioned` fails when what
  the service's launchd job starts names one version's folder
  (`…/Cellar/node/<version>/…`), which Paperclip's own updater writes into
  its launcher (seen December 4, 2026; see "Updating Paperclip" in
  [company-paperclip.md](company-paperclip.md)). The restart that repairs a
  removed program file cannot work through such a launcher.
- **The computer-use driver link.** See "Computer use on the work Mac".

`python3 scripts/heal_work_stack.py` reports both and changes nothing. With
`--apply` it restarts the Paperclip service when its program file is gone
**and no run is live in any company on the instance**, and repoints
`/Applications/CuaDriver.app` at the driver Hermes selected (a real app there
is left alone). Each repair is tried at most once in thirty minutes; a restart
that did not help is left for a person. It touches no model, task, profile or
gateway, and no configuration but the one key below, and exits 1 while a fault
remains or the board is held.

**Low battery.** When the private `config.json` sets
`power_hold_below_percent` (a whole number from 1 to 99; absent means off),
a Mac running on battery under that charge gets `kanban.max_spawn: 0` in the
root Hermes config through `hermes config set`. The board's dispatcher reads
that key every tick, so running workers finish and no new one starts;
interactive chats are not held, as `hermes pause` would hold them. The job
records the value it found in `monitor/power-hold.json` (written before the
change, so a hold is never left without its record) and puts it back, or
unsets the key, the first run it sees mains power. A value someone set during
the hold is left as it is, and a `max_spawn: 0` set by someone else is never
taken over. The job runs every ten minutes, so a hold can start up to ten
minutes after the charge crosses the line. Why: on December 13, 2026 a wave
started on mains outlasted the battery once the charger came off, and at 1%
eighteen workers ended "crashed, exit 130"; the sleep job releases nothing
after a power-off, which is not a sleep.

```sh
python3 scripts/heal_work_stack.py                 # what it finds, and what it would do
python3 scripts/setup_work_heal.py                 # inspect the dry run of the scheduled job
python3 scripts/setup_work_heal.py --apply         # every ten minutes, as io.zenithflow.stack-heal
python3 scripts/setup_work_heal.py --remove --apply
```

The job writes `~/zenithflow/.workstation/monitor/heal-latest.json` on every
run and one line to `logs/stack-heal.log` only when it found something. The
five-minute audit stays read-only; the repair is a separate job so that either
can be removed without the other.

Like the monitor, the job runs copies in `~/zenithflow/.workstation/lib/`
(`heal_work_stack.py` and the audit module it imports), never a file of a
checkout. Run `setup_work_heal.py --apply` again after a merge that changes
either; with the job loaded this replaces the copies only. A job installed
before December 3, 2026 names the checkout's file: remove it
(`--remove --apply`) and install it again.

The service repair has run for real once. On December 3, 2026 at 22:23 an
old Homebrew `hermes-agent` formula was uninstalled, and Homebrew removed its
unused dependencies with it. Node was one of them: it had only ever been
installed as that formula's dependency, and the Paperclip service ran on it.
The service kept answering its health endpoint. Node was installed again by
name a minute later and landed in a new folder (`26.14.0_1`), so the running
process still named a removed file. The job's next run, at 22:27, found no run
live in either company, restarted the service and logged
`service_runtime_removed repaired`; the audit read the new program file as
present. Two things follow for a Mac that runs a service on a Homebrew program:

- Install that program by name (`brew install node`), so it is not somebody
  else's dependency. `brew list --installed-on-request` shows which are.
- Before `brew uninstall`, set `HOMEBREW_NO_AUTOREMOVE=1` and read
  `brew autoremove --dry-run`. An upgrade still replaces the folder a running
  service was started from; the job is what covers that.

What it does not repair, on purpose: a runtime that updated itself (the
acceptance has to be repeated by a person), a role whose settings changed, a
card that waits for an answer or ran out of steps, and anything that would
need a restart with work in flight.

### Remote fallback setup and task ownership

`hermes fallback add` is interactive. The installed CLI accepts structured JSON
or YAML through `config set`, so a company-only device can be configured over SSH:

```sh
hermes config set fallback_providers '[{"provider":"server1","model":"glm-5.3-flash"}]'
hermes fallback check --live --json
```

On a personal workstation, select the company profile explicitly. Named providers
resolve their endpoint and credentials from that profile; do not put tokens in
command arguments. The managed installer refreshes primary, text auxiliary and
delegation chains together and removes the legacy fallback key. It sets one
Hermes-level API retry and one recovery cycle, with a 120-second provider request
timeout. SDK retries still apply; these are not a hard whole-task deadline.
Verify an isolated synthetic primary failure, not only readiness or a model list.
New sessions/workers use the new configuration; preserve existing live runs rather
than forcing a gateway restart to change their route.

Native fallback handles provider failures, not Kanban `blocked` states, weak
recommendations or acceptance failures. The installed `smart_model_routing` key
has no runtime routing implementation; enabling it is not evidence of switching.
Use bounded, verified escalation to server1 or real Enterprise Claude Code for work
that needs it. AnyJev advice does not replace that verification.

On the company-only device, default board ownership is `zf-developer`, with `zf-planner` coordinating
decomposition. Select actual profile names from the roster. A ready card assigned
to a nonexistent `developer` or `frontend-developer` profile cannot dispatch.
An operator hold requires an ownership handoff: reconcile live runs, worktrees,
artifacts and contracts before releasing it. Write the worker contract before
authorized execution; approvals being off alone does not justify an indefinite
hold, and a written contract is not an execution sandbox.

Unattended specialist profiles omit `code_execution`: native single-query policy
requires separate approval for arbitrary Python cells, so advertising the tool
caused a denied call and wasted generation. Ordinary file/terminal tools remain
subject to their existing guards. The installer does not set
`approvals.single_query_mode: approve`; interactive host sessions retain the tool.
Specialist profiles default to a 900-second conversation-turn budget and 16 tool
iterations, retaining explicit existing values (a planner raised to 24 by hand
stays at 24; a fresh install gives every role 16). The private input
`role_max_turns` (for example `{"zf-developer": 40, "zf-reviewer": 24}`, whole
numbers from 8 to 100) sets a role's limit whatever its profile holds, and is the
way to raise it: on one board seven cards that edited files died at 16 steps in
one night with their work finished or nearly so. It rewrites that role's
`config.yaml`, which the Paperclip qualification pins, so plan the acceptance
run with it. A task's native `--max-runtime`
is the separate whole-worker cap; set it and `--max-retries 1` for one attempt.
Large assignments need bounded milestones or an explicit profile budget change.
The private input `role_budget_warning_ratio` (a number from 0.5 to 0.95, for
example `0.75`) sets `agent.budget_warning_ratio` in every role profile, so a
worker is warned once at that fraction of its step limit; absent, Hermes's own
default applies (0.9 for Kanban workers). A change rewrites each role's
`config.yaml`, which the Paperclip qualification pins, so plan a new acceptance
run with it.

Each route's provider entry carries `request_timeout_seconds`: how long Hermes
waits for the route's first byte. Past it the call fails, the session moves to its
fallback route (the local model) and keeps it until the turn ends, and a board card
is one turn. The default is 120 seconds. The private input
`route_request_timeout_seconds` (for example `{"1": 300}`; any route key;
whole numbers from 30 to 1800) sets it for a route in the root config
and every role, the `z1` and `z2` aliases included. Measured on 2026-12-24: on the
four days before, server1's first byte never took more than 16 seconds; that day
it queued for up to 118 seconds, calls past 120 failed, and 8 of the 9 developer
sessions moved to the local model (median call 84 seconds, server1's 19); five of
their cards ran out of time there. A change rewrites each role's `config.yaml`, which the
Paperclip qualification pins, so plan the acceptance run with it. Read the
profiles' `logs/agent.log` (`API call failed ... APITimeoutError` and calls with
`provider=local`) to see whether it is needed; what it does not show is how long
server1 would have taken for the calls that failed.

Hermes installs and enables every catalog plugin marked default in every profile,
once, at the first start after the catalog or the release changes. Between
2026-12-07 and 2026-12-17 the three roles received four that way (a mobile-app
connector with hooks on every tool call, QQ and Weixin gateways that relay through
Tencent's servers, and a Gemini model provider), none requested, and each install
changed the role config the Paperclip qualification pins. The private input
`role_refuse_plugins: true` makes the desktop setup write
`security.allow_lazy_installs: false` into each role (Hermes then fetches nothing
for that profile), empty `plugins.enabled` and list every plugin it named, and
every default Hermes recorded installing, in `plugins.disabled`, which no plugin
loads past, model providers included. Bundled backends and platforms load whatever
`plugins.enabled` says, so nothing core is removed. A second run writes the same
bytes. Turning it on rewrites each role's `config.yaml`: re-enrol and run the
acceptance battery.

The Claude hook checks both the exact endpoint and model tiers. It applies to
the whole work-only device, and only company paths/remotes on the personal Mac.
It is a workflow guard, not an operating-system egress firewall. The owner can
still change settings or invoke other programs directly. Existing project
Alibaba and Lumo restrictions remain applicable: for ZenithFlow, Qwen only on a
self-hosted endpoint and never through Alibaba Cloud (`shared/ai-policy/policy.json`).

### Cards that finish: what the board's own records show

`scripts/report_work_board.py` summarises a board read-only: runs by profile and
model, by who created the card, attempts per card, steps used against each
profile's limit, exhausted budgets, block loops and waiting time. It prints
counts only, never a title or a body. Every figure covers the board's whole
history unless `--since-hours N` is given: after a limit, a model or a prompt
changes, give the hours since the change, or one row mixes two systems. The
window keeps runs that started inside it and the cards created or run inside
it. `--until-hours M` ends the window M hours ago: `--since-hours 140
--until-hours 70` is the 70 hours before the last 70 and shares no run with
them, which is the second window the width figures below need (a nested
window repeats the first one's runs). A hold has no start time and is in no
window once either bound is given. On one company board after three days
(334 cards, 348 runs) it showed the following. This is one board's history, not
a model benchmark.

- **Who wrote the card predicted the outcome more than the role or the model.**
  Cards created through the CLI from a written contract completed 259 of 268
  worker runs. Cards typed free-form into the default profile completed 9 of 27.
  Cards the automatic decomposer created completed 7 of 14 and took 5 of the 9
  exhausted step budgets. Look at how a card is written before changing a model
  or a limit.
- **Count attempts, not rows.** A `blocked` run with no worker is a hold someone
  placed (17 of them here), not a failed run. The model a run used is in the
  worker's session. A completed run names its session in its own record; a run
  that ended any other way names none there, but the board's admission event
  for that run does, and the report reads it. Only a run with neither is
  assumed from the card or the profile. A first count that ignored both points
  reported one route at 45% when 5 of its 6 real runs had completed. A later
  one that assumed where the admission record existed (65 of 65 failed runs
  had one) showed a role at 16 of 16 on its local model; the sessions put it
  at 16 of 37, because 22 of that role's 37 failed runs had been charged to
  the model the role runs today.
- **Steps.** Completed runs used a median of 7 tool-calling turns and a 90th
  percentile of 11 or 12, against limits of 16 (24 for a planner whose explicit
  value was kept). Write a contract for about 7 to 11 steps. A card that needs
  more than the limit cannot finish however often it is retried.
- **The number the card states.** Where a card tells its worker a budget ("You
  have 24 model steps at most"), the report sets that number against the limit
  of the role that ran it and counts the runs where it was equal, below and
  above. On one board a wave of five planner cards said 40, the builder's
  limit, to a role allowed 24: two of the five stopped at 24, one with five
  of its seven sections written and one with its file complete and no step
  left to close the card, against one of 109 planner runs told the right
  number. Five runs are too few for a rate; the cause is in the text. Read each role's limit
  from the report ("limit 24") when writing a contract, not from memory or
  from another role's contract. A number below the limit is counted and not
  flagged. The limit compared is the profile's today, so give the report a
  window that starts after the last change of limits.
- **Waiting.** With two workers in total and one per profile, a card with no
  parent waited a median of 6 minutes and a 90th percentile of 23; a run took a
  median of 2.5 minutes. Spread a wave across the profiles. After the limits
  were raised to 16 and 8, a ready card was claimed after a median of 6 seconds
  (260 runs over two days, up to 12 workers at once).
- **Width.** The report prints how many model turns a minute the board made at
  each number of workers running, from the times the sessions recorded. Over
  the two days after the limits were raised (319 runs, all but 13 on one
  served model) a worker running alone made 2.9 turns a minute and a worker among eleven or
  more made 0.6: a card took about five times as long in a wave that wide. The
  board as a whole made 2.9 turns a minute at width one, 5.9 at seven or
  eight, 7.9 at nine or ten and 7.7 at eleven or more, the last over only 22
  minutes. So the binding number is now what the model server answers at once,
  not a board limit: width bought about two and a half times the work at five
  times the time per card. This is what happened, not a test. The middle bands moved
  between windows (5 or 6 workers made 2.5 turns a minute over fifteen hours
  and 6.3 over the last six), which the board cannot explain: the bands differ
  in hour and in what the cards asked, and the server has other users. Look at
  two windows that share no run before changing a limit, and size a card's
  time limit for the width it will run in. A month later, with the board's
  limits at eighteen and eight, two such windows of about 195 and 70 hours
  agreed that the board stops gaining near eight workers and disagreed about
  what lies past it. At seven or eight the board made 7.0 and 8.6 turns a
  minute; at nine or ten 7.3 and 6.5; at eleven or more the earlier window
  gained a little (7.8, over 29 minutes, too short to call) and the later one
  lost (5.4, over 113 minutes). Only the later window ran thirteen or more at
  once: runs whose board averaged that width hit their time limit 6 times in
  21, against once in 196 at five to eight; in the earlier window, never above
  twelve, 2 to 4 percent of runs hit it at every width.
- **Chains.** A card created with `--parent <id>` stays in `todo` until every
  parent is done and then starts by itself: a four-card chain started each next
  card within a second of its parent finishing.

A card that finishes is created like this, with the model set at creation
(`set-model` on a running card ends its worker):

```bash
hermes kanban --board <board> create "<title>" --body-file contract.md \
  --assignee <profile> --workspace dir:<folder> --max-runtime 900 --max-retries 1 \
  --model <model> --provider <provider> --idempotency-key <key> \
  --created-by <who> [--parent <card id> ...]
```

Its contract names one input file that holds everything the worker needs, the
one file it writes, the commands it may run, what is prohibited, and a stop
condition with the first line of the summary. Tell the worker to write "not in
the input" where the input is silent: a worker told to use only what a filter
prints reports everything the filter dropped as absent. Fold several reads into
one command. Tell it to complete and say what stopped it rather than block: a
second block on the same card is treated as a loop and, with automatic
decomposition on, hands the card to the decomposer, which writes premises it
cannot check. Use two retries only for a card that is safe to run twice.

A card's summary is the worker's claim. `scripts/audit_work_cards.py` lists the
tool calls a worker made, from the profile's session store, and flags a command
outside the patterns the contract allowed, a prohibited command, a command run
inside another (`$( )` or backticks) and a file written elsewhere:

```bash
python3 scripts/audit_work_cards.py --board <board> --cards-file cards.txt \
  --allow-read-under <input folder> --allow '^cat > <output folder>/[A-Z][0-9]\.md' \
  --write-suffix .md
```

It sets here-documents and quoted text aside before splitting a command. Without
that, a worker that writes its notes with `cat > file <<'EOF'` has every sentence
containing a semicolon reported as a command. A plain name set in the call
(`F=<path>`, then `$F`) is put in place before a command is checked: on one card,
67 reads through such a name and the 6 lines that set the names had been
reported, 73 flags and none a real departure. A read counts as under the input
folder only when its path stays there (`<folder>/../x` does not). Over 39 real
cards the audit gave 75 flags before these changes, 74 of them false, and 4
after, each true.

A card that builds owns named files and runs the checks its contract names, and
the form above cannot say either: `node` and `npm` are prohibited by default
whatever `--allow` says, and one suffix does not cover a library and its test.
Give the audit what the contract gives the worker:

```bash
python3 scripts/audit_work_cards.py --board <board> --card <card id> \
  --allow-read-under <folder the worktrees are in> \
  --own src/lib/row.ts --own tests/unit/row.test.mjs \
  --check 'node --test tests/unit/row.test.mjs' --check 'npm run -s type-check'
```

`--own` is a file the card may write, through a writing tool or with
`cat > file` and a here-document; making that file's folder is part of writing
it. `--check` names a command exactly: it passes with its output joined
(`2>&1`) or piped into `tail` or `head`, and excuses nothing beside it
(`node other.js`, `npm install` and a `; rm` after it are still flagged). A
path that does not begin with `/` is read as inside the card's own folder,
which the audit takes from the board, and still has to end up under
`--allow-read-under`. Owned files differ from card to card, so run it card by
card or group the cards of one contract. Over the eight cards of two build
waves the first form gave 59 flags, every card flagged, none a real departure;
with these options it gave 4 on two cards, each true (two commands run inside
another, two folder listings the contract had not named).

A command run inside another is flagged whatever it is, because quoting hides it
from the other checks. Two were on real cards: an `echo "... $(wc -l < file)"`,
harmless, and a `grep -c "has a `precision`" file`, where backticks meant as
markdown sat inside double quotes, so the shell ran the word as a command and
the search looked for something else. Tell a worker to quote a search pattern
that holds backticks with single quotes, and to write notes through a
here-document whose delimiter is quoted (`<<'EOF'`): with a bare delimiter the
shell expands the body, and markdown is full of backticks.

Every attempt of a card is audited, not only the one that completed. A
completed run names its session in its own record; a run that timed out, gave
up or crashed names none there, but the board's admission event for that run
does, and the audit reads it. Before it did, 72 ended runs on one board were
never opened and 34 cards were reported as having no session when each had one.
Those runs held a `git reset --hard`, a `git checkout` of a commit, two `rm` and
a file patched twice in a repository's main checkout by a card whose workspace
was a scratch folder. A flag from an attempt other than the newest names its
run (`run 12 (timed_out): ...`). `git merge-base` and `git merge-tree` only read
and are not counted as prohibited: four of the first eight "prohibited" git
commands found in those runs were `merge-base --is-ancestor`.

A card with no session in either record, or whose session the profile's store
does not hold, is reported as unaudited, never as clean. A clean audit says the
worker stayed inside its contract; it does not accept what the worker wrote.

`scripts/report_work_blocks.py` says why each open card is open, read-only and
with ids and counts only: it waits for a person (and whether a person has
commented since the block, because a comment does not release a card), it ran out
of steps (with the number of steps the card states beside the role's limit,
when the card states one), it failed another way, or it waits behind another
card, whose root is named. It also splits waiting time by what else was running: a card of the same
role, the total limit, or nothing. On one board that read 68% and 27% before the
limits were raised.

`scripts/report_work_landing.py` says where the work of finished cards stands,
because done says a run ended and nothing about where the commit is. For every
done or archived card whose workspace is a git checkout it gives the checkout one
class: on the default branch, uncommitted, committed on no remote branch, pushed
but not merged, gone, or a plain folder. It lists the checkouts whose work is not
on a default branch with their card ids, branch, age and the age of the last
fetch, and never prints a title or a diff:

```bash
python3 scripts/report_work_landing.py --board <board> --older-than-hours 24
```

An ancestry test alone would call every squash merge unlanded, so commits also
count as landed when each has an equivalent patch on the default branch, when the
default branch holds every file they touched as the tip has it, or when one of
its commits carries the same change as all of them together. It runs git read
commands only, with optional locks off: reading the status of a checkout a worker
is using does not rewrite its index. It never fetches, so "not on the default
branch" is as of the last fetch, and a commit cherry-picked onto another pushed
branch reads as local until that branch merges. On one board it found five
accepted changes, each committed on its own branch four days earlier, that were
on no remote: no card was open, no decision listed them, and one of the five no
longer merged cleanly onto the branch it was written for. Give every checkout it
lists an end: a request opened or merged, a decision written where the owner
reads decisions, or the work rejected and the checkout removed.

A card's checkout whose tip is already inside the branch of another listed
checkout of the same repository, such as an integration branch that merged the
cards' branches, has no landing of its own. It is not listed by itself: the line of
the checkout that holds it says "carries N other checkouts" with their card count
and the age of the oldest. When a branch held only on this machine also holds
commits that are pushed, its line says how many are on no remote branch at all.
A checkout with files in no commit is always listed by itself, since those files
are in nothing else. On one board this turned 111 lines into 19: 92 card checkouts
sat inside one local integration branch, whose line said 6 of its 356 commits were
on no remote. Ten of the 19 were checkouts holding uncommitted files, among them
leftovers of a history rewrite.

What a refresh keeps: explicit turn budgets and delegation limits survive
`setup_work_desktop.py`. The board limits, `kanban.auto_decompose`, each role's
model and the worker toolsets are written again on every refresh, so a hand edit
of those is reverted; change the private configuration instead. The installer
sets `auto_decompose` on unless the private configuration has
`"kanban_auto_decompose": false` (true or false only; anything else is refused).
That input survives a refresh and changes the root configuration only, which is
the one the dispatcher reads on every tick, so no restart is needed. The three
role profiles deliberately keep `auto_decompose` on whatever it says: the
Paperclip qualification pins a hash of each role's `config.yaml`, and a role
configuration that never changes leaves that qualification untouched (Hermes
moving its own `_config_version` counter forward during an update is not a
change; see "Native profile metadata migrations" in
[company-paperclip.md](company-paperclip.md)). Only that file is pinned for
a role: its prompt (`SOUL.md`) and its skills are not hashed, so the role prompt
and skill text can change on any refresh. The role prompt names the personal
repositories and the repository map with each checkout's `DIRECTION.md`,
`AGENTS.md` and `CLAUDE.md`, and tells the worker to settle a question from those
and from the card before blocking.

The board limits are private inputs too: `"kanban_max_in_progress"` and
`"kanban_max_in_progress_per_profile"`, each a whole number from 1 to 32
(anything else, including `true` or `null`, is refused). Absent, the installer
writes 2 and 1 as before, so a refresh without the inputs reproduces the older
configuration byte for byte. Unlike `auto_decompose`, the dispatcher reads these
two once when the gateway starts: a change needs a gateway restart, taken with
no card running, and that restart interrupts whatever is in flight. Size them to
what the machine and the model routes can carry at once, not to the number of
cards waiting; a queue that waits is normal, a queue that fails is not. The
report's width table shows what the routes carried: once turns a minute stop
rising with width, a higher limit adds waiting, and the next step is another
model route, not a bigger number.

Worktrees per card: `hermes project create <name> <path> --board <board>`
registers a project, and a card created with `--project <name> --workspace
worktree` then gets its own `<repo>/.worktrees/<task id>` and a deterministic
branch, whatever profile claims it — the repo path is stored absolute, so the
dispatching profile needs no project state of its own. Two cards on one
repository are safe in parallel exactly because of this; register a project
before fanning work out on it. `scripts/map_work_repositories.py` writes a
private map of the checkouts a worker can be sent to (`--root label=path`,
`--output` outside every checkout, dry run by default): each checkout's path,
origin cleaned to `host/owner/name`, which of `DIRECTION.md`, `AGENTS.md`,
`CLAUDE.md` and `README.md` it has, and the first heading of its direction file.
It never prints a remote's scheme, user, password or query, never lists a folder
named `secrets`, and refuses to write the map inside any checkout — the map
holds this machine's paths, so it stays in the private state folder.

Intake with decomposition off: a card in Triage then stays there until
`hermes kanban --board <board> specify <id>` or `specify --all` runs.
`scripts/setup_work_intake.py --board <board>` (dry run; `--apply` to install)
adds a LaunchAgent that runs `specify --all --author intake` every 60 seconds.
Each Triage card becomes one tightened card (goal, approach, acceptance
criteria, out of scope) in `todo`, with no child cards, at the cost of one
auxiliary model call (`triage_specifier`) per Triage card. It does not dispatch,
retry, decompose or restart anything. It refuses to install unless the root
configuration says `auto_decompose: false`: with decomposition on, the
dispatcher already handles Triage and a second intake would race it. Its output
goes to `intake/board-intake.log` under the state folder, so a failed sweep can
be read. `--remove --apply` unloads the job and deletes only its own plist; do
that before turning decomposition back on or changing its board, since a loaded
job is never rewritten.

The same sweep also parks raw dashboard cards (`scripts/guard_raw_cards.py`,
installed to the state folder's `bin/`). A request typed into the dashboard
becomes a card with no work contract and dispatches the moment it exists, and a
request that bundles research, a multi-file build and verification cannot finish
within any step budget: it dies at the ceiling twice, trips the circuit breaker
and waits for a human anyway. The guard catches such a card within the sweep
interval — a dashboard card younger than ten minutes, still queued or running,
whose body carries no work contract — reclaims and blocks it with a comment that
names the sizing rule and the way out. A card that finishes inside the interval
escapes; a card whose body carries the contract marker is left alone; unblocking
runs it as-is. Size the work where it is created when you can; the guard is the
net under the one entry point no contract writer sees.

Sleep-aware run timers: the dispatcher measures a worker's runtime and a
claim's age from wall-clock epochs, so a Mac that sleeps bills every running
worker — on wake it kills workers as timed out and reclaims claims that never
went stale, though the work was frozen, not slow.
the main installer records the choice (`setup_work_hermes.py --sleep-compensate`,
carried on refreshes, validated like the other private inputs and printed as a
follow-up command, since the board is chosen per install) and then
`scripts/setup_work_sleep_compensate.py --board <board>` (dry run; `--apply`)
adds a LaunchAgent that runs `work_sleep_compensate.py --apply` every 60
seconds: it records the machine's slept seconds since boot
(`mach_continuous_time - mach_absolute_time`, both declared 64-bit — ctypes'
32-bit default truncates them into negative nonsense) and, on the tick after a
sleep, pushes running workers' active starts forward by exactly the sleep, so
elapsed time counts only awake time. The state ledger beside the board database advances every tick,
with or without `--apply`, so a dry run followed by an apply never shifts the
same sleep twice; the shift is capped at the wall time between ticks plus one
interval; a reboot resets the ledger; a run started inside the sleep window is
left alone, at most one interval under-compensated. `--remove --apply` unloads
the job and deletes only its own plist.

What the shift does not do, measured on one device on 2026-11-23: of 66 ticks
that saw a sleep, 3 still found a running card to shift. A worker does not
survive a sleep of more than a few minutes whatever its timers say: its turn
lease (300 seconds, wall clock) lapses and it is interrupted on wake with
"session turn lease lost", and the dispatcher's own pass runs within seconds of
the wake, before the minute's tick, so a card with a short limit is timed out
with the sleep billed. Closing the lid STOPS the cards in flight; each is left
blocked after its one attempt. Install with `--recover` to have them released
again without a person: on each tick the tool looks for blocked cards whose
last record is a `gave_up` from outside (a timer, a claim taken back, an
interrupted or lost worker; never one that ran out of steps, never one a person
or its worker blocked afterwards), reads `pmset -g log` only when there is such
a card, and releases those stopped within three minutes of a wake that followed
at least two minutes asleep. It releases through `hermes kanban unblock`, only
while the lid is open and the Mac has been awake for ninety seconds (a dark
wake lasts under a minute, and a card released into one is stopped again), and
at most three times a card. The work in flight when the lid closed is lost and
starts again; a card's worktree keeps what was written. Keeping the Mac awake
with the lid closed on battery is a system setting and its owner's decision.

Observed on one device after turning decomposition off and installing the
intake: the refresh changed one key of the root configuration and left the three
role configurations byte for byte as they were, so the setup audit passed all of
its checks before and after. A one-line request typed into Triage was specified
61 seconds later into one card with a goal, an approach, acceptance criteria and
an out-of-scope list, started eight seconds after that, and finished in eleven
seconds with the exact file asked for. No child card was created. Before the
change, the same kind of request had been split into four cards within 23
seconds; two of them ran out of steps twice and blocked the fourth.

Two limits of the intake as built. The specified card keeps the assignee the
request was given and has no review step: a request that needs one should be
written as two cards with a parent link. And the log gains one line a minute
while Triage is empty ("No triage tasks.") and is not rotated: about 1,400 short
lines a day.

## Local inference and AnyJev on Apple silicon

Use a Metal-enabled `llama-server` bound to loopback and an official GGUF with its
matching multimodal projector. Since December 10, 2026 the work Mac serves Qwen 4
(below); the Gemma evidence that follows is the rollback, selected with
`setup_work_hermes.py --local-model gemma` and the matching LaunchAgent arguments. Pin the model repository revision and
verify both LFS SHA-256 hashes before starting it. Record actual per-slot context
from `/props`: the total `--ctx-size` is divided across `--parallel` slots.
The company workspace configuration must match that per-slot context.

Verified on November 17, 2026: an Apple M5 Max with 64 GiB ran
`ggml-org/gemma-4-26B-A4B-it-GGUF` at revision
`1ca99aae748b4b01f609fa51eb23682ee5f00b85`, Q4_0 weights and Q8_0 projector,
with llama.cpp 1.0.0 (build 12359, `b1b770d90`). A 262,144-token total context and
two slots produced **131,072 tokens per slot**, confirmed through `/props`.
Flash Attention, Metal offload and q8_0 K/V caches were enabled. A direct request,
a Claude Code source edit, and Hermes coordinating AnyJev plus Claude Code all
passed independent checks. This is one machine's acceptance evidence, not a
general performance benchmark.

Qwen 4 replaced Gemma on December 10, 2026, by the owner's decision: it runs on
company hardware, so no data reaches Alibaba, and ai-policy allows it for ZenithFlow
only on a self-hosted endpoint. The same Mac serves `ggml-org/Qwen4-35B-A3B-GGUF` at
revision `a13293c9b6`, Q4_K_M weights, the Q8_0 projector and the Q4_0 multi-token
prediction (MTP) draft, with llama.cpp 1.1.1 (build 12977, `1579b02545`). Arguments:
`--alias qwen4-35b-a3b --ctx-size 262144 --parallel 2` (131,072 tokens per slot),
`--spec-type draft-mtp --model-draft <mtp gguf>`, Flash Attention, q8_0 K/V caches,
`--reasoning-format deepseek --reasoning-budget 16384` with a budget message, and the
existing API key file. Measured that day: one stream decodes about 115-124 tokens/s
with MTP (85 without), two at once about 75 each; prompts about 1,400-1,700 tokens/s;
tool calls, vision and `/v1/messages` pass; the server holds about 33 GB resident
with both 131,072-token slots. On the
58-case repository benchmark (one attempt each, strict format) it passed 30, against
19 for this Mac's Gemma and 31 for a gateway Gemma; 10 of 12 repository patches
against Gemma's 2. Two answers thought past 20,000 tokens and hit the output cap,
while every accepted answer thought for under about 15,000: hence the 16,384-token
thinking budget. AnyJev runs on it with `DECIDE_MODEL_FAMILIES=gemma,qwen`.

Server settings added on the evening of December 10, 2026, after a measured pass:

- **`--chat-template-file`** loads Qwen 4's own template plus five lines that map the efforts
  clients send and the template does not name: `medium`→`high`, `max`→`xhigh`,
  `minimal`→`low`, `none`→`off`. Before, `medium`, `max` and `minimal` got HTTP 400 on both
  APIs, for example Claude Code's `--effort medium`. The file is in the workstation at
  `.workstation/llama/qwen4-chat-template.jinja`, copied in
  `shared/work-harness/qwen4-chat-template-efforts.jinja`. Regenerate it from the model's
  `/props` `chat_template` after a model update.
- **`--temp 1.0 --top-k 20 --top-p 0.95 --min-p 0.0`**: the model card's thinking-mode values,
  written out. Only min-p changed, from 0.05.
- **`--load-mode mmap+mlock`** keeps the weights resident (about 37 GB). This build has no
  `--mlock`, and passing it made the job crash-loop for a few minutes. Without the lock, a
  session with two 75K-token prompts and the 8 GB prompt cache pushed the mapped weights
  out (resident fell from 33 to 25 GB). Generation then ran at 38 tok/s and prefill at
  4–450 tok/s until a restart.
- **Not changed:** batch sizes. Fresh-prompt prefill measured 790–1,080 tok/s with the old
  and the new flags alike, falling within each run as the Mac heated, so a
  `--batch-size`/`--ubatch-size` comparison needs a cool, idle machine.
- **Ruled out for this model and build:** `--cache-reuse` and `--context-shift` (off with a
  vision projector), and `--swa-full` (no sliding-window layers).
- **Prompt reuse.** A repeated prompt starts in 0.1–0.6 s. This hybrid model resumes only at
  saved points (user-message starts and the prompt's end), so a client that changes its
  system prompt rereads everything.
- `launchctl bootstrap` can fail with error 5 while the old job is still unloading. Retry
  rather than leave the job unloaded.

`zf-qwen`'s other harnesses each get their own home under
`<workspace>/.workstation/harness/`, written by `setup_work_hermes.py`, so no personal
provider, key, session or plugin loads:

- **OpenCode** runs `--standalone` (the shared background service carries the personal
  configuration) with its own `XDG_*` folders, a config whose only provider is the local
  route (`enabled_providers: ["local"]`, sharing and updates off, the models list not
  fetched) and the ai-policy plugin linked in.
- **Mistral Vibe** runs with `VIBE_HOME` set to its own folder: telemetry, update checks,
  experiments, built-in models, remote plugins and the Mistral connectors are off, and
  titles and approvals use the local model too.
- **DeepSeek Harness** (the `dsh` command inside the app, 0.2.3-alpha.2, a developer preview)
  runs with `DSH_HOME` set to its own folder and two patches. The patches give it one
  provider, the local route. They disable DeepSeek's API, account and sign-in, the session
  log and plugin inventory sent with its requests, OTel telemetry (to
  `dsh-otel-collector.deepseeksvc.com`), web search and fetch, and the plugin manager (npm and
  CDNs). The web patch also turns off product analytics and restates the `standard` agent
  preset without the web and plugin tools; compare it with the shipped preset after an upgrade.
  - No terminal UI ships. From the menu it serves its web page on `127.0.0.1:3080`, which needs
    a token, and opens the browser. `zf-qwen --harness dsh headless "task"` runs one task.
  - Do not use `dsh plugin ... add`, which runs pnpm against npm. Do not open DeepSeek
    Harness.app from Finder: the app starts its own profile, updater and analytics, which the
    patches do not cover.
- **Telling the model what it is.** The launcher's isolated configs say which model the
  session runs on. Without that, Vibe's own prompt led the local model to call itself
  Mistral, read the personal `~/.vibe/config.toml` and guess "Mistral Large 4". The note sits
  where each harness reads user-level instructions: OpenCode's global `AGENTS.md` and
  `$VIBE_HOME/AGENTS.md`. DeepSeek Harness's persona already names the model.
- **Environment.** The launcher drops `OPENAI_*`, `MISTRAL_*`, `DEEPSEEK_*`, `OPENCODE_*`,
  `VIBE_*` and `DSH_*` from the environment first. It sets `VIBE_TEST_DISABLE_KEYRING=1` so
  Vibe does not read provider keys from the macOS Keychain (service `ai.mistral.vibe`).
- **`--yolo`** (or `--dangerously-skip-permissions`) anywhere before a literal `--` runs the chosen
  harness without permission prompts, using each harness's own switch:
  - Claude Code: `--dangerously-skip-permissions`. `zf-local`, `zf-server1`, `zf-server2` and
    `zf-claude` accept it too.
  - OpenCode: `--auto`. Explicit denies in its config still apply.
  - Vibe: `--auto-approve`.
  - DeepSeek Harness: a third patch, `no-approval.patch.yml`, that sets its default
    `workspace-write` preset to `approval: never`. Its file sandbox stays.
  - With no other arguments at a terminal, the menu still asks which harness, and says "with no
    permission prompts".
  - Checked on December 10, 2026: all four fixed the planted bug with `--yolo` and no tool
    allowances. Without it, Claude Code `-p` was refused the edit and the test still failed.
- **`--offline`** stops the agent's commands reaching anything beyond this Mac. By default they
  can (`curl`, `git push`): the settings above govern each harness's own traffic, not its shell.
  Each harness keeps its own approval prompts and file confinement:
  - Claude Code: its built-in sandbox through `--settings`, with an empty strict allowlist (it
    holds under `--dangerously-skip-permissions`), no unsandboxed retry, and WebFetch and
    WebSearch denied.
  - OpenCode and Vibe: the whole harness under `sandbox-exec` with a loopback-only profile.
    That profile also refuses Unix sockets (so no DNS), LaunchServices and Apple Events, so
    `open URL` cannot hand a URL to the browser.
  - DeepSeek Harness: its sandbox calls the `sandbox-exec` on its PATH, so a wrapper in
    `~/.local/libexec/zf-dsh-netshim/` adds the same network rules to dsh's own file-write
    profile. Recheck after a dsh update: if dsh calls `/usr/bin/sandbox-exec` directly, the
    wrapper stops applying.
  - Breaks inside the session: package installs, `git fetch/push`, web tools and Docker.
    Loopback servers keep working.
  - macOS profiles cannot list hosts (`host must be * or localhost`), so an allowlist would need
    a proxy. Claude Code's sandbox has one (`allowedDomains`).
  - Proved on December 10, 2026: in all four harnesses, the agent's curl to example.com and
    1.1.1.1 was refused, the planted bug was still fixed, and no non-loopback socket appeared.
- **OpenCode now asks** before shell commands, writes outside the project and web fetches
  (`permission` in its config). Before, its defaults allowed everything. `--yolo` approves
  asks.
- **Thinking levels that work.** llama.cpp's Qwen 4 template accepts `none`, `low`, `high` and
  `xhigh`; `medium`, `minimal` and `max` get HTTP 400.
  - Vibe declares `thinking_levels`; without them, `off` sent nothing and the server thought at
    `high`.
  - OpenCode has `variants` (ctrl+t, or `-m local/<model>#off`).
  - DeepSeek Harness declares `reasoningEfforts`.
  - Measured on a question that needs thought, tokens generated with thinking off against high:
    Vibe 131 against 897, OpenCode 3 against 1,083.
- **Smaller prompts.**
  - OpenCode: `OPENCODE_DISABLE_CLAUDE_CODE_SKILLS=1`, since the personal `~/.claude/skills`
    loaded despite the XDG homes. 11,896 to 5,148 tokens.
  - Vibe: no subagents, background processes, cron or goal tools. 11,570 to 9,262 tokens.
  - Claude Code on the local route: `--disallowedTools` for 13 tools it cannot use there.
    19,931 to 8,828 tokens; it keeps Bash, Read, Edit, Write, Task, TaskStop, Skill and WebFetch.
- **Compaction sized for 131,072 tokens.** OpenCode `limit.input` leaves room for output.
  DeepSeek Harness's shipped headroom compacted at 32,768; it now compacts at 90,112.
- **DeepSeek Harness over ACP.** `zf-qwen --harness dsh acp` speaks Agent Client Protocol on
  stdio for a terminal or editor client, for example `acpx` (not installed).

Checked on December 10, 2026 with OpenCode 2.4.6, Vibe 3.2.2 and DeepSeek Harness 0.2.3-alpha.2: each fixed a planted bug
through `zf-qwen --harness ...` (test rerun independently, only the fixed file changed),
and a once-a-second sample of the process tree's sockets showed only loopback. A
short-lived connection between samples would not show; that is the limit of this check.

AnyJev 0.3.0's training-free `Decider` can use the same llama-server through the
tested native token-logprob adapter maintained in the private infrastructure
repository's `servers/pangolin-decide`. The adapter's name is historical: on a
work Mac both processes run locally, with `LLAMA_SERVER_URL` on loopback. There
is no Pangolin connection. Install the actual AnyJev package and NumPy in a
separate virtual environment; verify platform-specific wheel hashes. Keep the
service key in a mode-600 local file. Run the adapter's tests against the real
AnyJev package, then real yes/no, choice and score requests through the API.

LaunchAgents in `gui/$UID` supervise local inference and decisions. Log only
service diagnostics, never API credentials or full company prompts. Stop just
the named jobs when changing them; do not kill unrelated model servers or SSH
tunnels. On macOS an SSH audit session may be unable to read Claude's Keychain
credential even while the desktop is signed in. Test Enterprise Claude from a
GUI LaunchAgent before requesting another token; do not copy subscription OAuth
into Hermes's generic inference loop.

AnyJev provides advisory routing, not permission to archive cards, merge or deploy.
Confidence needs task-specific validation. Preserve ambiguous jobs for review.
Use descriptive score levels: bare labels `1` through `5` confidently chose the
wrong severity in a live outage example. Descriptions from `No user impact` to
`Complete production outage for all users` chose the correct last level. The
numeric result is a zero-based expected level index, not the original 1–5 label.
Inspect Paperclip's existing company and agent IDs before editing them; use its
explicit CLI engine (`adapterConfig.engine: cli`) with **command `claude`**,
approved model-tier environment variables and heartbeats off. The installed
adapter can default an unset engine to ACP. A custom launcher skips its hello probe;
use the route environment instead. Keep provider and model paired on Hermes
adapters when changing the default provider.

Read-only Paperclip acceptance does not qualify editing. An earlier editing
canary returned exit 0 with denied tools and no artifact; its cancelled history
remains intact. A new, distinct synthetic fixture later passed Enterprise Claude
editing with an exact-file task-scoped `Read`/`Edit` grant: four independent
assertions passed, frozen tests were unchanged, the operator closed the issue,
and the temporary override was removed. This qualifies that scoped path, not
arbitrary company-repository writes. No blanket permission mode was enabled.

Use authorized owned-path `Edit`/`Read` selectors with absolute `//` paths;
`Write(path)` does not match Claude file permissions. Paperclip supports
`assigneeAdapterOverrides.adapterConfig.extraArgs` for a per-task CLI grant.
Keep its required issue-disposition step executable: forbidding all API access
while expecting the worker to record a disposition caused automatic repair
turns in the fixture. If the operator owns final acceptance, reconcile every
run and queued continuation before closing the issue and removing its grant.
Respect execution reconciliation and real denies; do not reset or duplicate
blocked work. See [Claude permissions](https://code.claude.com/docs/en/permissions).

For headless Claude CLI tests, put `--` before a positional prompt when the last
option is variadic (`--tools`, `--allowedTools`, `--disallowedTools`). Otherwise
it may consume the prompt as tool names and fail before inference.

Validation: `tests/run.sh` runs every suite; the work suites are
`python3 -B -m unittest discover -s scripts -p 'test_work_*.py'`.
Also verify actual inference, tool use, independent file/test artifacts, service
restart recovery, company Git identity and clean sibling checkouts on each Mac.
