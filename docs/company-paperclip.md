# Hermes profiles orchestrated by Paperclip

Paperclip can orchestrate the existing Hermes planner, developer and reviewer,
including their models, memory, skills and native children. The previous setup
had enrolled only Claude Code agents. Paperclip (2026.1106.0 when this was set
up, 2026.1202.0 since December 4, 2026) includes
both `hermes_local` and `hermes_gateway`; this workstation uses `hermes_local`
with a narrow profile-pinning launcher. Existing Claude agents remain available.

## Choosing a workflow

| Option | Good fit | Workstation evidence and decision |
| --- | --- | --- |
| Direct Hermes / Kanban and native children | Small bounded tasks and independent investigations | Retain the existing writer limits; join actual child artifacts |
| Paperclip parent with fixed-owner children | Tracked planning, implementation, review and approval | Selected graph; native dependencies schedule phases, local receipts gate predecessor termination |
| Same issue reassigned through native execution stages | Compact history and native review policy | Real artifacts passed, but required operator continuations on this installed version; not qualified for unattended use |
| Native `hermes_local` without a launcher | Standard local Hermes execution | Installed adapter adds `--yolo`; launcher removes it and pins approved profile/route |
| Native `hermes_gateway` | Durable API execution, SSE and cancellation | Candidate, not qualified here; needs authenticated per-profile API and callback credential design |
| Claude-backed Paperclip agents | A task needs Claude Code's harness | Retain as a distinct optional execution harness |
| Generic process / HTTP adapter | No native adapter exists | Duplicates transcript, session and callback integration here |
| Bidirectional executing Kanban mirror | Shared task visibility | Avoid duplicate claims and feedback loops; use one execution owner |
| AnyJev / Orca | Advisory routing / bounded read-only investigation | Neither automatically edits or orchestrates these Paperclip children |

The selected coding graph has one final-approval parent and three children:
`plan -> develop -> review`. The parent depends on every child. Analysis uses
`analysis -> review`, then parent approval; it has no developer and does not
adopt recommendations as company policy. Every node has a fixed assignee.
Independent review and final verification require actual artifacts and evidence.
A `changes` disposition blocks the node for explicit coordinator rework. It does
not implement an automatic correction loop or authorize a duplicate request.

The first stock-scheduler coding graph completed all four nodes automatically
with real Hermes/tool runs and nine frozen independent assertions. It also
showed that native Done can precede CLI exit and that different native workspace
IDs can refer to the same cwd. Project serialization alone was insufficient to
prove writer exclusion. The launcher therefore waits for each exact predecessor
run to succeed and for its CLI group, Hermes session and all descendants to end
before spawning the next worker. The revised coding and analysis graphs both passed independently with no manual
continuations, and each successor started after predecessor termination. Analysis
also loaded the installed skill and joined two real overlapping, model-only
server1 children. A live terminal-tool cancellation also passed: no late marker,
exact tool PID absent, CLI group absent, session/descendants terminal, unresolved
fence retained and no dependent execution. Consult the private receipt for
current accepted fingerprints.
Synthetic acceptance is not a model-quality benchmark or a business deployment.

The same-issue experiment exposed both a lost stage wake during lease cleanup
and an acknowledged-cancellation replay guard. A pinned wake patch was tested,
then rolled back: it deferred the wake but did not qualify unattended recovery.
The selected graph uses stock native scheduler source and does not weaken that
guard. Recheck installed scheduler fingerprints and behavior after an upgrade.

## Current release and upgrade review

November 18 audit: Hermes CLI 0.23.2 and Orca 0.2.25 matched stable releases on
both Macs. The work Mac ran Hermes 0.23.3 from November 21 and the native graph
and cancellation acceptance was repeated on that revision on November 22. The
Desktop app installed 0.23.4 on November 25, which stood unaccepted for three
days; on November 28 the operator updated to 0.23.5 with the board idle and
repeated the acceptance on it the same hour, and the receipt names that
revision. The Desktop app installed 0.23.6 on December 3; the acceptance run
that day did not pass, and 0.23.6 was accepted on December 4, once the
launcher kept its runs from going silent. The Desktop app then installed
1.0.0 (December 8), 1.0.3 (December 12), 1.0.6 (December 17), 1.0.7 and
1.0.8 (December 22). Two of those
updates put catalog default plugins into the three role profiles (QQ and
WeChat gateways with 1.0.0, a Gemini model provider with 1.0.6), as a catalog
change had on December 7 without an update (a mobile-app connector); each
changed a pinned role config. The roles now refuse them
(`role_refuse_plugins`, [company-hermes.md](company-hermes.md)). 1.0.6 was
accepted on December 17 and 1.0.8 on December 26; 1.0.7 was never accepted. The Desktop app starts a Hermes update only from
its update control (**Update now** or **Restart to update**), never on its
own; the update receipts say `initiator: desktop` for those. The audit's
`hermes_runtime_accepted` fails within one monitor cycle of any update, and
the session-start line names it. Read the installed
version from the audit's `hermes` entry, not from this paragraph; see
"Repeating the acceptance after a runtime update".

Paperclip ran 2026.1106.0 until December 4, 2026. 2026.1117.0 was never
accepted: an isolated candidate passed actual Hermes hello probes and stayed
in managed verification with work queued, and the cause was not isolated
between launcher compatibility and the newer lifecycle. 2026.1202.0 went
through an isolated canary, a restore test of the backup and the whole battery
on December 4 and has been the accepted version since; see "Updating
Paperclip" below. The audit's `paperclip_version` and `latest_stable` entries
say what is installed and what is published.

```sh
python3 scripts/audit_work_paperclip.py --check-releases
```

Run the read-only audit on the enrolled work Mac. It checks source, receipt and
profile fingerprints, native agent bindings, timers and run limits; the optional
release lookup reads official GitHub metadata. Matching files do not replace
real model/artifact/cancellation acceptance. An idle company queue is not
permission to restart a service used by another company or gateway session.

### Updating Paperclip

What was done for 2026.1202.0 on December 4, 2026, in the order that worked.
The managed store (`paperclipai install`, `update`, `--rollback`) keeps each
version under `~/.paperclip/cli/installs/` and points `current` at one.

1. **Read the release notes of every version between.** For 2026.1202.0, what
   touched this setup: 125 migrations (run the duplicate sign-in accounts
   query its upgrade guide gives before them); agent processes lose implicit
   board access in `local_trusted` mode (the launcher already sends each run's
   own credential, and on macOS the server cannot identify the calling process
   and says so in a warning); a new sweep and automatic continuation for
   interrupted tasks. The Hermes adapter's `execute.js` is byte-identical and
   the silence scan differs only in batching. Read the release between just
   as closely: 2026.1117.0 gives every subtask its own execution workspace
   (the phases of a request graph must share one; `accept-intake.py` asserts
   each phase ran in the request's worktree, and they did), makes itself a
   rollback floor by moving skill package contents out of the database, and
   grants existing agents company-wide read of agent records by migration
   (nine grants on this instance, seen as a row count that moved).
2. **A canary beside the live instance.** Install the version into a scratch
   home with the same managed installer (`HOME=<scratch> paperclipai install
   --version X`, with `npm_config_ignore_scripts=true` and
   `npm_config_before=<date>` in its environment, then embedded PostgreSQL's
   symlink step by hand). From an empty git repository,
   `paperclipai worktree init --from-data-dir ~/.paperclip --from-instance
   default --seed-mode full --home <scratch> --server-port … --db-port …`
   makes an isolated instance from a snapshot of the live database, applies
   the pending migrations to the copy and quarantines anything that could run.
   Two things about the packaged CLI: it looks for the migrations beside
   itself (link `@paperclipai/db/dist/migrations` into `paperclipai/dist/`),
   and `run` refuses when the install and the instance are under different
   homes. Compare the copy with live table by table (the full seed leaves two
   key tables out on purpose) and the role agents through both APIs.
   **What it cannot show: a run.** A worktree instance suppresses heartbeat
   scheduling, so the lifecycle is first seen on the live instance. It also
   copies the instance's key files and signing secrets into the scratch
   folder: remove them afterwards.
3. **Backup, and a restore of that backup.** `paperclipai db:backup --dir …`,
   then restore the file into a scratch database on the canary's server with
   the *installed* version's restore code (`runDatabaseRestore` in
   `@paperclipai/db/dist/backup-lib.js`) and compare tables and rows with
   live. On December 4: 302 tables and 8,152 rows, equal table by table.
4. **Stop, update, start.** With no run live in any company:
   `launchctl bootout` the service, copy the stopped database folder, then
   `paperclipai update --version X --no-backup` with the two npm settings.
   The updater would otherwise restart a running service itself, before the
   symlink step that a script-free install still owes. Run that step, then
   read `~/.local/bin/paperclipai`: **the updater rewrites it with the
   resolved path of the interpreter that ran it**, which under Homebrew is one
   version's folder: the kind of path whose removal left the service unable
   to start a run for thirty hours earlier that week. Put the stable path back (`/opt/homebrew/opt/node/bin`);
   the audit fails `service_launcher_unversioned` while a version folder is
   named. `launchctl bootstrap` the job. Off a terminal the server applies the
   pending migrations at boot. Two minutes of downtime.
5. **Afterwards.** The audit fails `native_stage_sha256` and nothing else: the
   pinned scheduler file changed with the version. The refresh pins the new
   file and leaves the registry unqualified, and the battery follows.
   `accept-intake.py` holds the hash of the stock scheduler file it was
   written for and stops there after passing every other assertion: change
   that one constant to the hash of the file in the published package
   (`npm pack @paperclipai/server@X`, checked against the registry's
   `dist.shasum`), keep the unchanged helper beside it, and say so in the
   receipt. The installer holds the same kind of constant: add the accepted
   file's hash to `ACCEPTED_STAGE_SHA256` in `setup_work_paperclip.py`, or
   every later refresh reports the registry as unqualified (found on December
   4 from the first dry run after the battery, before anything was applied).
   The source review of November 18 was of 2026.1106.0 and is not carried to
   a later version.
6. **Rollback.** `paperclipai update --rollback` points `current` at the
   previous payload and does not reverse migrations. With the service
   stopped, restore the backup of step 3 or put the copied database folder
   back, restore the registry that was qualified on the old version, and
   start the job. Switching the payload alone is not a rollback across
   2026.1117.0: the old binary would look in the database for skill package
   contents the new one has moved to file storage. The rollback itself was
   not run; its restore was.

Not exercised on 2026.1202.0: a server restart with a run live, the automatic
continuation of an interrupted task, and a run of five minutes or more.

### Native profile metadata migrations

A Hermes update runs a configuration migration over every profile. The one
seen most often rewrites a single line, the schema counter `_config_version`
(54 to 56 in the three role profiles on 2026-12-03, nothing else), and that is
no change to a role. An enrolment therefore records three things for each
role's `config.yaml`: the exact hash (`config_sha256`), the hash without the
top-level counter line (`config_core_sha256`) and the counter
(`config_version`). The launcher, the audit and a refresh accept the exact
bytes, or the same bytes with the counter moved **forward**. Everything else
keeps the exact-byte rule: any other byte, a counter that went back, vanished,
is not a whole number or appears twice, and every enrolment made before the
two extra fields existed. A refresh after such a migration keeps the
fingerprints the role was accepted under, so `qualified` survives it, and the
audit's agent entries show the counter at enrolment and now.

That rule says the role's settings are the accepted ones. It does not accept
the runtime: an update that moved the counter also moved the Hermes revision,
which `hermes_runtime_accepted` reports until the battery is repeated (see
"Repeating the acceptance after a runtime update").

A migration that adds the counter for the first time or reformats the file
still changes the exact bytes and is refused. Do not remove that guard or
overwrite an intentionally tuned profile to clear it. For that narrow case,
preview the metadata-only requalification on the work device, then apply it
with a new private receipt path:

```sh
uv run --with PyYAML==6.0.3 --no-project python scripts/requalify_work_profile_metadata.py
uv run --with PyYAML==6.0.3 --no-project python scripts/requalify_work_profile_metadata.py \
  --apply --receipt ~/zenithflow/.workstation/reviews/profile-metadata-REVIEW/qualification.json
```

The helper removes only the added integer version marker in memory and uses
the installer’s YAML rendering to reconstruct the prior bytes. Their SHA-256
must match the accepted profile exactly. Changed model/tool/budget settings,
duplicate YAML keys, runtime or receipt drift, busy Paperclip agents and
concurrent manifest changes all refuse the operation. A new receipt links the
preceding qualification; the registry keeps exact current-byte fingerprints.
No profile, worker, model route, service or existing receipt is rewritten.
Existing native graph/cancellation evidence is retained, with the limited
metadata scope recorded explicitly; this does not qualify an engine upgrade.

Afterward run `audit_work_paperclip.py --health --board zenithflow` and check the
fresh scheduled monitor result. An interrupted write leaves a prior-manifest
snapshot and receipt to reconcile rather than silently retrying.

For ongoing read-only checks on the enrolled macOS work device:

```sh
python3 scripts/audit_work_paperclip.py --health --board zenithflow
python3 scripts/setup_work_monitor.py             # inspect the dry run
python3 scripts/setup_work_monitor.py --apply
```

The `io.zenithflow.agent-audit` LaunchAgent runs every five minutes after login.
It writes a private, atomic snapshot to
`~/zenithflow/.workstation/monitor/paperclip-latest.json`, including an explicit
failed snapshot if enrollment or the service becomes unavailable. Check
`observed_at` and `fresh_until`: a sleeping or logged-out computer cannot report
new results. Monitoring does not call models, poll releases, dispatch work,
resume tasks or restart services. Only this new monitor is loaded; the existing
gateway and Paperclip processes remain untouched.

A snapshot nobody reads tells nobody: on 2026-12-08 the job had written "three
checks failing" for about 28 hours before an upkeep pass opened the file. Each
snapshot therefore carries `failing_since`, when each failing check began failing,
carried from one snapshot to the next (a check the previous snapshot showed failing
without a start began no later than that snapshot). `audit_work_paperclip.py
--summary <snapshot>` prints one line, which checks fail and since when, or that the
snapshot is missing, incomplete or stale, and nothing when all pass; it runs no
audit and always exits 0, so a session-start hook can print it where a person or an
agent will see it.

The job runs a copy of the audit that the installer writes to
`~/zenithflow/.workstation/lib/`, not the file in this checkout. Until
December 3, 2026 it ran the checkout's file, so it ran whatever branch was
checked out there: for a day that was a branch up to seven merged pull
requests behind, and the snapshot lacked the check added that day for a service running
on a removed program file. After a merge that changes
`audit_work_paperclip.py`, run `setup_work_monitor.py` (the dry run prints
`WOULD WRITE` for a copy that differs) and then `--apply`; with the job loaded
and its settings unchanged this replaces the copy only. `--health` reports the
script every scheduled job of this setup runs under `jobs`, and
`jobs_run_installed_scripts` fails when one is outside the private workspace or
missing. Moving an already loaded monitor from the checkout's file to the copy
changes its settings: stop it first (see below), then apply.

`--health` also lists the model each approved model route serves (`routes`, from
`GET /models` on each loopback route of the private `config.json`; it lists and never
asks a model), and `routes_serve_configured_models` fails when a route answers with a
model other than the configured one. A route that does not answer is listed as
unreachable and not failed, since tunnels are off by design on some days. On
2026-12-11 a shared server's administrator replaced its model twice in one evening;
every board card set to the configured model fell back to the local model without a
warning, up to sixteen workers shared its two slots, and a laptop on battery ran down.
Only `zf-status`, run by hand, had said so.

`--health` also compares every copy an installer writes byte for byte (the monitor and
repair scripts, the intake guard, the sleep job, `work-ai`, `PAPERCLIP-HERMES.md` and the
six copies of the orchestration skill) with its source on this repository's default
branch as last fetched, under `copies`, and `installed_copies_current` fails unless each
is `current`. `older` means a merge was never installed: run that file's installer (dry
run first). `not on the default branch` means a hand edit or a copy installed from another
branch: land that change first, or the refresh erases it. The audit never fetches; the
report gives the age of the last fetch. A copy this machine never installed is not judged,
and the pinned launcher, intake and graph module are checked against the contract instead.
On 2026-12-17 this found the monitor running the audit of 2026-12-04, all six skill copies
of 2026-12-03, and the installed `work-ai` hook from a branch nobody had pushed.

`--health` also compares the running server version with its enrolled source,
checks startup readiness and database backup health. Instance-wide native
recovery counters can include historical or other-company issues; they are
advisory, not proof that an active company worker is stuck. Read the issue,
run and dependency records before considering recovery. Likewise, a successful
audit does not accept artifacts or prove that blocked Kanban cards can proceed.
Use native `hermes kanban --board BOARD stats` for the intended board, followed
by `show TASK --json` and `runs TASK --json` when investigating an individual card.

Every report also carries a `hermes` entry: the installed revision, when the
checkout last moved to it, and, when Hermes wrote an update receipt for that
exact revision, the version, the version it replaced and what started the
update. It is read from the checkout's `HEAD` and reflog and from
`logs/update_receipts`, with no command run; an install that is not a Git
checkout reports `unverified`. Read the installed version here before stating
one or deciding about an upgrade: a guide that names a version is a dated claim.
The Hermes Desktop app's update replaces the runtime and restarts the gateway
without any of these scripts running, so this entry is where such an update
first shows.

Installed is not accepted. A qualification receipt may name the runtime it
accepted as `"hermes_runtime": {"revision": "<full revision>"}`. The audit then
adds the check `hermes_runtime_accepted`, which fails as soon as the installed
revision differs, so an update from the Desktop app shows up under its own name
within one monitor cycle. A receipt that names no runtime adds no check, and
`accepted_revision` stays `null`: the audit cannot say which runtime was
accepted. Write the field only in a receipt whose acceptance actually ran on
that revision; the metadata-only requalification above does not add it.

Each agent in the report also carries `run_turn_limit`, the adapter's
`maxTurnsPerRun`, beside the profile's `max_turns`. Setup keeps an adapter limit
that is lower than the profile's, because it cannot tell a limit an operator
chose from the default it wrote before the profile was raised. So raising a
profile does not by itself raise what a Paperclip run of that role may take:
after the November 20 raise the developer and reviewer adapters still said 16
where the profiles said 40 and 24. The difference is reported, not failed.

### Repeating the acceptance after a runtime update

A narrower requalification (profile-only, metadata-only) carries the original
receipts forward without running anything. Each is honest about that, but a
chain of them can go on asserting a path nobody has executed: before November
22 the Paperclip team had not run once since the day it was accepted, while
the runtime, two role profiles and the installed skill all changed. After a
runtime update, run the battery again; do not extend the chain.

Use a new private review folder, new request keys and the helpers unchanged, so
a difference in the result is a difference in the system:

1. Confirm the contract and profile fingerprints match the registry, the three
   agents are idle and no run is live. Back up the registry.
2. A coding graph staged and activated as a pilot, then its acceptance.
3. An analysis graph, its acceptance, and the check of its two leaves.
4. The cancellation fixture: cancel while the terminal tool is alive, wait past
   the tool's deadline, then accept.
5. A coding graph through normal intake (`--apply --start`), its acceptance,
   then the same request again: same native IDs, same worktree, no new run.
6. Check the frozen oracles still fail their bad controls. Write the receipt
   with `hermes_runtime.revision` read from the checkout, and assert that
   revision is the same as before step 2. Run the audit before and after.

Run nothing else of your own on the machine meanwhile. On November 22 the first
coding graph ran while a 4,000-test suite used eight workers on the same Mac,
and it was the only graph the unchanged helper rejected; the two causes can no
longer be told apart.

What that run showed, on Hermes 0.23.3 with other board work on the same model
server: 17 native runs, 15 succeeded, one was cancelled on purpose and one was
refused before launch. The analysis graph, its leaves, the cancellation, the
normal-intake coding graph and the repeat all passed unchanged at the first
attempt. The pilot coding graph passed on its second run. Its first run
finished without an operator and its code passed the frozen oracle, but one
phase had two native runs and its evidence files were under `.agent-work/`,
the phase contract's default, not at the names the request gave.

The two native runs are the predecessor wait doing its job. Until December 3
the launcher gave a predecessor 20 seconds to exit after its native Done; it
now gives 180 (see the end of this paragraph). On November 18 that
took 3 to 12 seconds over 11 runs. On November 22 it took 5 to 15 seconds in
14 of 15 runs, a model call being 1.4 times slower, and 26 seconds once, when
a planner ran two more commands after `finish`. The next phase's first launch
was then refused with "The prior phase is still closing; no second Hermes
writer was started", the native run failed with exit 2 and no launch record,
and Paperclip started it again 35 seconds later without anyone asking. A phase
with a failed first run of that shape and one succeeded run has had one
writer. The margin was thin under load. On December 3 a planner took 64
seconds: it ran nothing after `finish`, but its closing model turn took that
long on a model server where every turn of the session took 39 to 79 seconds.
The wait is therefore 180 seconds (`PREDECESSOR_WAIT_SECONDS`): one closing
turn at the role's 120 second request timeout, and the exit. A predecessor
still closing after that is refused as before and Paperclip starts the phase
again. A route whose timeout `route_request_timeout_seconds` raises past that
(see company-hermes.md) can hold a closing turn longer than the wait; the
refusal still keeps one writer, at the cost of a phase started again. The wait is part of the pinned launcher, so changing it is a contract
change with its own acceptance.

The same battery on Hermes 0.23.5, November 28, on an idle board with nothing
else of the operator running: 12 native runs, 11 succeeded and one was
cancelled on purpose; none was refused, and every helper passed at the first
attempt in about fifteen minutes. Before it, the update itself was checked:
the root configuration, the three role configurations and prompts and the six
installed skill copies were byte-equal to their backups, the gateway booted
with the board's limits, and a developer card and a reviewer card completed.
What this does not show: the path under load, which is where the one refused
launch of November 22 came from.

December 3, Hermes 0.23.6 (installed by the Desktop app that afternoon): **not
accepted**. The contract changed in the same pass (the launcher's role check
and its predecessor wait), so the registry was left unqualified on purpose and
the two steps of the first battery apply: the pilots turn general intake on,
the graph through normal intake comes after. Three pilot coding graphs were
recorded and none was counted:

1. Never started. The Paperclip service was running on a Node build that an
   upgrade had removed thirty hours earlier; the one run failed at spawn. The
   service was restarted with no run live in either company. See "Faults that
   look healthy" in [company-hermes.md](company-hermes.md).
2. Finished without an operator and passed the frozen oracle, with two native
   runs for the develop phase: the planner took 64 seconds to exit after its
   Done and the 20 second wait refused the first launch.
3. With the 180 second wait installed: one run a phase, planner closes of 53
   and 57 seconds, the oracle passed, and every check of the unchanged helper
   passed but the last. The four evidence files were under `.agent-work/`,
   not at the names the request gave: the planner wrote
   `.agent-work/plan.md` and reported that the request "named no requested
   plan path", although it says "write only plan.md". The second graph did the
   same, as did the first graph of November 22; the two of November 28 used
   the requested names.

The planner's model calls carried about 65 thousand input tokens each and took
40 to 80 seconds that day; the developer's and the reviewer's, with small
prompts, took 2 to 6 seconds on the same server at the same time, and on
November 28 planner calls of the same size took under ten seconds. Other users
of the model server were not measured. The Mac was not quiet either: other
sessions ran throughout.

Decided by the owner that evening: a file the request names is the path. The
plan contract in `work_paperclip_graph.py` now says "A file the task names for
the plan, even a bare file name such as plan.md, is the requested plan path,
relative to the worktree root; use .agent-work/plan.md only when the task names
none." The old sentence ("Follow the requested plan path, otherwise use
.agent-work/plan.md") had been read three times out of five as "no path was
requested". Only the planner is told where: in both graphs of December 3 the
developer and the reviewer wrote beside the plan, and the developer said so in
its evidence. The helper stays the unchanged one. The file is pinned, so the
change is a refresh that keeps the registry unqualified, and the battery
follows it.

The battery again, that night from 22:36 with the sentence installed, the board
idle and no other run live: **the pilot step passed and the final step did
not, so the path is still not accepted.**

- Pilot coding graph: accepted by the unchanged helper. One run a phase, the
  frozen oracle, and all five files at the names the request gave, in the
  worktree root.
- Analysis graph: accepted by both unchanged helpers, with its two model-only
  children overlapping and the installed skill loaded.
- Cancellation: accepted. The run was cancelled while its tool was alive, the
  tool's process was gone and no late marker appeared.
- The pilot step of the receipt writer passed on those four receipts (seven
  native runs) and turned general intake on for the last graph.
- The coding graph through normal intake did its work: one run a phase, the
  oracle passed, the five files at the requested names. The unchanged helper
  rejected it at the approval run, whose native record had no exit code.
  **Paperclip had finalized that run itself and interrupted its worker 75
  seconds after the task was marked done**, while the worker was in its
  closing model call. See "A run that says nothing for five minutes" below.
- The repeat of the finished request started nothing, but it is the repeat of
  a graph that was not accepted, and is kept under another name.

The registry was put back to unqualified after the final step failed: the pilot
step opens general intake only so that the last graph can use it. The pilot
receipt is kept; running the pilot step again restores it in one command.

Every worker that night took 49 to 83 seconds to exit after marking its phase
done, the developer and the reviewer included. A session starts at about 15
thousand input tokens and reaches 50 to 90 thousand by its last calls, from
what the worker reads. On the shared model server a call of that size took
about 3 seconds in some sessions and about a minute in others, the same day
and the same roles, which is what a server that sometimes has the
conversation's beginning ready and sometimes does not would show; the server
was not asked. The closing call is one such call. The 180 second wait covered every one of them.

Kanban dispatch does not depend on any of this: a developer card and a
reviewer card completed on 0.23.6 in 30 and 76 seconds.

December 4, with the liveness line installed (see the next section): the
battery passed whole, twice, every helper at its first attempt and no attempt
set aside.

- On Paperclip 2026.1106.0, from 16:03 with one card of another session on the
  board at the start: 11 native runs succeeded and one was cancelled on
  purpose, in seventeen minutes. A phase took 43 to 135 seconds and a worker
  exited 3 to 6 seconds after its Done.
- On Paperclip 2026.1202.0, from 16:25, a minute after the service came up
  on it, with another session starting eleven cards on the board meanwhile:
  again 11 succeeded and one cancelled, in twenty-five minutes. A phase took 56
  to 223 seconds and a worker exited 4 to 10 seconds after its Done.

The night before, the same phases took 303 to 711 seconds and a worker 49 to
83 seconds to exit. The setup had not changed in between except for the line;
the model server's speed had. That is also the limit of both runs: **no run
lasted five minutes, so the stop the line prevents was not provoked.** What
was seen is in the next section. On 2026.1202.0 the acceptance helper differs
from the unchanged one in one constant; see "Updating Paperclip".

December 17, Hermes 1.0.6, with the roles re-enrolled at their new config
bytes (plugins refused) and the contract unchanged since December 4: the
battery passed whole, from 18:18, every helper at its first attempt and no
attempt set aside, 11 native runs succeeded and one cancelled on purpose, in
twenty-two minutes. Another session's fifteen cards on the same model server
had ended 49 seconds before; from 18:19 nothing else ran. A worker took 51 to
302 seconds and exited 5 to 9 seconds after its Done. The analysis phase ran
302 seconds, **the first counted run of five minutes or more with the line**:
the server stored it five times, the longest stretch with no stored output was
60 seconds, and the run was not finalized early. The runtime changed by ten
thousand commits between the two receipts; the source read was limited to what
the launcher and the helpers rely on (the `chat` flags, the ephemeral prompt
variable, the session columns), and the rest is accepted by the battery.

December 26, Hermes 1.0.8, installed by the Desktop app on December 22 with no
operator. The update moved each role's `_config_version` from 59 to 60; the
roles were re-enrolled on December 25 with a 300 second request timeout for
the z1 route (pull request 127), and the contract is byte-identical to the one
accepted on December 4 and 17. A read-only preflight first checked nineteen
conditions: the Paperclip version and its acceptance helper, the contract and
role hashes, idle agents, no run live in Paperclip and no card running on any
board, the graph project's workspace, the oracle against its controls, and
that the audit reads the installed runtime. The battery then passed whole from
16:27, with no attempt set aside: a coding worker took 49 to 90 seconds and an
analysis worker 97 to 117, each exiting 3 to 6 seconds after its Done; the
cancellation left no late marker; the final graph went through normal intake,
46 to 92 seconds a phase, and repeating the finished request started nothing.
Eleven native runs were counted. **No run lasted five minutes, so the line was
not exercised again;** the longest stretch with no stored output was 60
seconds. The source read covered the 2,578 commits from 1.0.6 to 1.0.8 as far
as the launcher and the helpers rely on them: every `chat` flag, the nine
`HERMES_*` variables, the session columns, plugin gating and lazy installs
are still read the same way, and Paperclip itself did not change. The audit
read 35 of 35 afterwards. A server restart with a run live and the automatic
continuation of an interrupted task were not exercised on this runtime.

#### A run that says nothing for five minutes

Paperclip 2026.1106.0 scans its running runs for output. A run with no output
for five minutes is a candidate (`ACTIVE_RUN_OUTPUT_SUSPICION_THRESHOLD_MS` in
the server's recovery service), and when the task that run was working on is
already resolved by that same run, the server finalizes the run as succeeded
and stops its process (`modules/active-run-watchdog`, "Source-resolved
watchdog fold finalized stale active run"). The native record then shows
`succeeded` with no exit code.

The launcher passes a worker's output through as it arrives, and a Hermes
worker in `chat -q` prints at its start and at its end and little between.
Read on December 4 from the logs the server kept of the eleven counted runs
of that night: 68 to 114 stored chunks a run, and a longest stretch with none
of 108 to 413 seconds, over 300 in two runs. (The first account here said a
run was silent from its start; the logs say from its opening lines.) All
eleven runs lasted five minutes or more. Ten exited before a scan found them,
5 to 71 seconds after their Done, one of them after a stretch of 413 seconds;
the eleventh had a stretch of 346 seconds, took 83 seconds to exit and was
stopped at 75. How often the scan runs was not measured. On November 28 a
whole graph took about four minutes.

What it costs depends on the phase. The evidence is written and the task done
before the interrupt, so nothing of the phase is lost. But the launcher records
an interrupted worker as a lease in state `unknown`, and the next phase refuses
to start beside an unknown lease. For the approval, the last phase, nothing
follows. A plan, develop or review run stopped this way would stop its graph
for an operator. That has not been seen; it is what the code says.

Two changes to the launcher would close this, and either needs the battery
again:

- the launcher writes a line to its error stream every minute while the worker
  runs, so that no run is silent; or
- the launcher ends the worker once its Done has been accepted, so that there
  is no closing call to wait for (this also removes the wait the 180 seconds
  cover, and one large model call a phase).

The first is built, since December 4 (`LIVENESS_SECONDS` and `wait_for_worker`
in `shared/bin/work-paperclip`). The line is
`<UTC timestamp> work-paperclip: worker running, <n> s`. Three things about the
installed server and adapter shaped it, read in their code on 2026.1106.0 and
again on 2026.1202.0, where the scan and the Hermes adapter's `execute.js` are
unchanged:

- Any chunk on either stream counts as output, and the server records a run's
  last output at most once a minute. A line a minute therefore keeps the
  recorded time under about two minutes old, against a threshold of five.
- The adapter shows a line of the error stream as an error unless it starts
  with a timestamp, in which case it is filed as ordinary output.
- The adapter takes the run's error message from error-stream lines holding
  "error", "exception", "traceback" or "failed", and reads a session, token
  counts and a cost out of both streams. The line holds none of those words.

Measured on December 4 from the same logs, over the 24 runs of two batteries
on two Paperclip versions: the line is stored, as ordinary output, in every
run whose worker ran a minute or more, and the longest stretch with no stored
output was 60 seconds or less in every run (the longest run was 223 seconds,
with three lines). `liveness.py` in the acceptance folder prints this for any
graph.

What this gives up: the scan also exists to notice a worker that hangs, and a
hung worker now keeps printing. The adapter's own timeout (`timeoutSec`, 900
in the enrolment) still ends it. The second change is not built. A smaller
instruction set for workers shortens every call and is separate from both.

`update_all` (the app upgrade command in `shared/zsh/.zsh_apps`) does not
update the stack. Since November 28 it ends with `stack_update_notice`, which
only prints: which upgraded formulae sit under the stack (`llama.cpp`, `ggml`,
`ollama`, Node) and whether `hermes update --check` offers a release. A
running `llama-server` keeps the old version until it is restarted.

To stop only this monitor, use
`launchctl bootout gui/$(id -u)/io.zenithflow.agent-audit`. Keep its latest
snapshot as historical evidence; it will become stale at `fresh_until`.

The monitor also uses native Hermes JSON output to summarize the existing
`zenithflow` board. Only status counts and the oldest ready card's creation age
are retained, with no task bodies, titles or credentials. Creation age is not
time in Ready. Missing boards fail the check rather than being created. Held
cards and dependency-waiting todo cards do not become failures or automatic
retries merely because no worker is running.

The personal Mac's company workspace is a client of the work Mac. Refresh its
isolated profile with `setup_work_hermes.py --from-config ...`; preserve personal
defaults and credentials. A November 18 refresh restored the friendly server
aliases and bounded child routing, then passed a real local-model parent with
two overlapping server1 children through the relay. The work Mac remains the
company execution owner; do not create another executing board mirror here.

## Install and intake

```sh
uv run --with pyyaml --no-project python scripts/setup_work_paperclip.py \
  --from-config ~/zenithflow/.workstation/config.json
# Inspect the dry run; repeat with --apply while the enrolled roles are idle.
```

The work Mac must already have its company-only configuration, three Hermes
profiles and private Paperclip company metadata. Setup enrolls those profiles,
installs callbacks, intake and skills, and leaves timer heartbeats off. Assignment
and native dependency events drive work. New configurations remain unqualified:
only named synthetic pilot issues may run. Runtime, intake, native scheduler and
profile fingerprints invalidate acceptance when changed. Existing Claude agents,
boards, profiles and services are preserved; no gateway restart is needed.

Create a request JSON with exactly these six string fields:

```json
{
  "request_key": "stable-key-for-this-request",
  "kind": "coding",
  "title": "A bounded engineering task",
  "description": "Owned paths, evidence, acceptance commands, prohibited actions, decisions and stop condition.",
  "project_id": "company-project-uuid",
  "project_workspace_id": "configured-source-workspace-uuid"
}
```

Use `kind: analysis` for a decision brief with evidence, uncertainty, business and
system tradeoffs, non-code options and measurable next steps. Company IDs come
from the company-scoped `zf-paperclip` client and stay in private local files.

```sh
zf-orchestrate --request REQUEST.json                 # preview only
zf-orchestrate --request REQUEST.json --apply         # create in backlog
zf-orchestrate --request REQUEST.json --apply --start # native activation
```

Apply requires accepted qualification; `--stage-pilot` only stages an unqualified
fixture in backlog and cannot start models. To enroll a named existing project, repeat setup with `--project PROJECT_UUID`
(and `--apply` after review). This requires no live company runs, preserves other
project policy fields and records its primary source IDs in the private
`paperclip-intake-projects.json` catalog. The project must explicitly grant
all enrolled roles access if private and have
`executionWorkspacePolicy.sharedWorkspaceConcurrency: serialize`. Intake does
not grant access or silently alter project policy. Select a local Git source
inside `~/zenithflow`. Intake records its HEAD, creates a detached worktree per
request and preserves dirty source files. Dirty changes are not copied. A
worktree separates edits, not macOS tools or credentials.

All issues are created unassigned in backlog before activation. Native parent,
dependency and role bindings are recorded privately. Repeating the same key and
identical request returns the same graph. Native titles include a short request
hash because this version may deduplicate identical titles across different
client idempotency keys. A different body with the same key is
refused. A journal records intent before writes. Unknown outcomes are reconciled
using positive native receipts, never blind POST retries. Preserve partial
worktrees and unknown journals for investigation. Do not reset them to recover. A lost parent-dependency update can require
operator reconciliation before staging completes; it does not authorize a new
POST. To start from the UI, ask the coordinator to create this request graph;
assigning an arbitrary unregistered issue to a Hermes agent is refused.

No global adapter cwd is set: it would override the issue's leased workspace.
One run per agent is not a machine-wide capacity pool and does not raise Hermes
Kanban limits. Do not mirror an executing request to Kanban, resubmit from its
own worker or invoke an extra heartbeat after an event already wakes it. Owner
holds and existing boards do not migrate automatically.

## Runtime and recovery

The launcher removes the native adapter's `--yolo`, rejects route/tool/flag
bypasses and pins the actual enrolled profile. Main, fallback, auxiliary and
child routes must use approved full-context local or server1 inference. Server2
remains a separately qualified bounded CLI route. Profile changes require a
refresh and new acceptance. No personal cloud fallback is introduced.

Inside a worker, use the ephemeral `paperclip-run` helper for `start`, `show`,
then one evidence-backed `finish FILE` or review/approval `changes FILE`.
Evidence must be inside the leased workspace. Graph workers cannot hand off or
self-reassign. Native Paperclip owns issues, dependencies, runs and authorization.
The supervisor checks native company/agent/issue/run/workspace binding and keeps
its run credential in memory behind a private Unix socket. The model receives
an opaque context path, never the key. Same-user processes are not OS-isolated.

Fresh runs use fresh Hermes sessions; profile memory persists and issue history
carries phase evidence. Resume is disabled until callback credential rotation is
qualified. The exact CLI stderr session ID binds termination checks. One tested
local-model row omitted cwd and system_prompt, so a latest-session lookup is not
sufficient. Missing or conflicting session evidence leaves the fence unresolved.

Callbacks journal intent before mutation and reconcile a lost response against
a unique native comment marker. Nonzero or interrupted workers leave an issue
fence. Do not clear it because a PID disappeared: verify native run outcome,
CLI process group and exact Hermes session plus descendants. Cancelling a CLI
alone does not prove gateway tools stopped. User cancellation is never treated
as an automatic handoff. For this legacy CLI runner, use the native board
cancel-run route without `cancellationRequestId`: the installed correlated Stop
option requires a native-runner session and returns 409 for this runner. Shipping, external communication and policy adoption
need task-specific authority beyond a successful worker result.

The installed generic adapter test guesses cloud keys and default Hermes home.
Setup instead selects its existing `managedAiRouting` readiness test: a literal,
bounded, tool-free hello using the enrolled profile and built-in empty
`bot_room` toolset. This is a real call, not an AI-account binding or fabricated
result. `--toolsets none` is invalid in this Hermes runtime. Recheck these
version-specific details after upgrades.

Sources: [native Hermes adapter](https://docs.paperclip.ing/reference/adapters/hermes/),
[gateway adapter](https://docs.paperclip.ing/reference/adapters/hermes-gateway/),
[execution policy](https://docs.paperclip.ing/guides/power/execution-policy/),
[delegation](https://docs.paperclip.ing/guides/org/delegation/).
