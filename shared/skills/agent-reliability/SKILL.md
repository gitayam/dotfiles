---
name: agent-reliability
description: Benchmark and compare models or coding harnesses on coding tasks, and design or audit agent reliability experiments (acceptance checks, output budgets and token caps, deadlines, retries, cost). Use to plan or run a model test or eval, find earlier or unpublished runs, rerun cut-off attempts, interpret results, and publish them (corpus, wiki, every skill copy and routing after a run, a renamed route or a retired case).
---

# Agent reliability

Separate process termination, tool completion, artifact correctness and accepted
behavior. An exit-zero DONE without the requested file is a failure. Preserve raw
attempts privately; publish redacted metadata and reproducible checks.

For direct API and orchestrated coding benchmarks, read
[the benchmark runbook](references/coding-benchmarks.md).
After a run, read [publishing results](references/publishing-results.md): it lists what
to update (corpus, published guides, every installed copy of the affected skills, and
routing) and the checks that show each one is done. `scripts/check_copies.py` shows
which copy of a skill each harness loads and where the copies differ.

When interpreting benchmarks, read [measurement and calibration](references/measurement.md).
Historical rates describe particular invocation profiles, task families, models and
scorers; they are not default failure probabilities for current agents.

Use a deadline sized to the task/model and record deadline exceeded separately
from a diagnosed hang. Quiet or buffered stdout does not prove a hang. Include
stdin handling, effective cwd/PWD, runtime/config fingerprints, model identities,
permission denials, tool errors, and retained partial files in diagnosis.

Use an independent executable oracle when available. Test the oracle with known
correct and incorrect controls before inference. Do not execute generated code
with operator credentials; use an appropriate credential-free validator boundary.
Tool permissions and worktrees are not OS isolation.

When counting a task board's outcomes, count a run as an attempt only when a worker
started: a blocked row with no worker is a hold someone placed. Read the model from
the worker's own session. When a run's own record names no session, look for a second
record before assuming: a board that admits a session for every run names one for the
failed runs too. Mark a model assumed only when there is neither; a profile default
says what is configured today, not what ran. Measured rows that hold only completed
runs read 100% by construction. Split by who wrote the task before
splitting by role or model, do not compare a group of fewer than ten, and leave tasks
that waited for a dependency out of waiting time. Reproduce a finding a second way
before acting on it: a reader that sent keys as text, an auditor that split notes on
semicolons and a contract whose example showed an old screen each produced a confident
false failure. For repeated product walkthroughs, fix the personas and tasks before the
first round so the score measures the product and not the tasks.

Retry only after classifying failure and reconciling partial state. Retry-once
can be cheaper than unconditional refinement when correctness is observable.
Refinement can recover missing tool calls as well as fix content. Neither pattern
is universally best. Never duplicate an external mutation on a quiet stream or
ambiguous timeout. Redundant generation belongs in independent candidate workspaces
with a real acceptance oracle, not two workers editing the same tree.

For two independent alternative attempts with failure probability f, probability
of at least one success is 1-f². For two required independent sequential stages
with success probabilities p and q, success is p*q. Recovery/refinement requires
conditional outcome measurements. Failure independence cannot be established by
a nonsignificant test. Count all failures consistently; timeout is only one class.
If a runner waits for both jobs, do not describe it as first-success cancellation.

Report CLI attempts, model turns and HTTP requests separately. Use Wilson intervals
for binomial rates and state the sampling unit. Do not pool dependent refinement
stages as independent trials. Track total cost per accepted result, wall time,
cache read/write, retry and operator effort. If attempt cost is c and independent
success probability p, c/p already gives geometric retry cost per success.
Gateway-reported cost is not necessarily incremental subscription cash expense.

Treat provider refusals, rate limits, authentication, harness defects, validation
errors and deadlines as distinct outcomes. Preserve provider policy and user
authorization when choosing another supported model; no universal refusal-free
surface is established. Review model findings against original evidence.
Read an engine's config behavior from its source before trusting either a guide or a first count. A 'completed' status never says the output is right.
