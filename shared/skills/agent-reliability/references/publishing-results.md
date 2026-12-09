# After a test run: publish the result and update what depends on it

A run is finished when its evidence is where the next reader will look, and every
document, skill and route that quotes the old state either agrees with it or says why
not. Work through the steps in order. The checklist at the end is the stop condition.

## What to update, by what happened

| What happened | Corpus | Published guides | Skills | Models and routing |
| --- | --- | --- | --- | --- |
| A run finished | Dated report and `results/<date>-<cohort>.json`, linked from the corpus README | New dated section on the results page | Nothing, unless a method changed | Nothing by itself |
| A small diagnostic finished (a paired rerun, a budget or sampling probe) | Dated report and results file, as for a run | A results-page section only if it changes how a published number should be read; otherwise one line there linking the report | Nothing, unless a method changed | Nothing |
| The run taught a method lesson (a budget, a deadline, a control) | Workflow or protocol document; runner default or flag | The member guide's method steps | The runbook in every copy of the testing skill | Nothing |
| A case was added, changed or retired | Case files, catalog, coverage and verification counts, calibration record; validator and tests. A retired case leaves the corpus and stays in old reports | Coverage table | Case counts, if a skill quotes them | Nothing |
| A model or route was added, renamed or withdrawn | Model roster, with a note mapping the old label to the new one. Old reports keep the label they were recorded under | Provider page, coverage rows | Model names in orchestration, review and ops skills | The model-policy document; profiles only by a separate approved change |
| The evidence supports a routing change | Routing-evidence record | Results page says "proposed", not "active" | Lane or model guidance, after the change is live | Shadow, then a reviewed change, verified in the live worker's session |
| A harness or grader bug was found | Fix with a regression test; mark the affected cohort | Note on the affected results | The runbook, if the trap is general | Nothing |

The names used below: the **results page** is the published page that holds outcomes;
the **member guide** is the published page on how to run and extend the tests; the
**model-policy document** says which models each project and role may use; the
**calibration record** lists prompts or oracles that were corrected after a run. A
project's private copy of this skill should map each name to a file.

## 1. Close the run

- **Look for unpublished runs first.** Search the private run roots on the operator
  machine and on the host that ran the tests, and compare with the results page. A
  finished run that was never published is evidence to publish or to park with a
  reason, and it changes what the next run should be.
- Reconcile every planned slot as accepted, failed (by class), unknown or never
  started. A slot that never started is missing coverage, not a failure.
- Freeze the receipts. Keep raw attempts private. Publish sanitized JSON with the
  source epoch, case and oracle revisions, route labels, the profile (output cap,
  deadline, sampling, reasoning setting, turns, context) and, per attempt: outcome,
  finish reason, usage, and whether visible answer text arrived. Name it
  `results/<date>-<cohort>.json` and record its SHA-256 in the dated report.
- **Check the sanitized file before it leaves the private directory:** no answer or
  reasoning text, prompts from protected sources, endpoints, account names, keys or
  private route names. Search it for each private label by name, and run the secret
  scanner on it.
- Compute every published table from that JSON with a short script (the harness's
  report tool, or one kept beside the dated report). Don't retype numbers.

## 2. Read the result before you report it

- **Make the headline passes divided by all planned attempts.** A rate that leaves
  out cutoffs, errors or ungraded slots is a second, labelled number with its own
  denominator.
- **Break failures down by case type before excluding anything.** Leaving failures out
  is selection bias when they cluster: a model that finished only its easy cases
  scores well on the answers it completed. Report the head-to-head on the cases every
  route finished.
- **A cap hit is a finding about the profile until shown otherwise.** Compare the
  tokens accepted answers used with the cap, then follow the budget steps in
  [the benchmark runbook](coding-benchmarks.md) before ranking anything.
- **Separate provider failures from model failures.** A run of gateway errors on cases
  that passed before lowers a pass count without saying anything about the model.
- Name the harness. Direct one-response numbers and agent-workflow numbers are not
  interchangeable, and neither replaces an older cohort's score.

## 3. Update the corpus

Use the corpus column of the table above. Never rewrite an old score: a new cohort
supersedes it by link. Run the corpus validator, the control selftest and the unit
tests after any change to cases, oracles or the runner.

Work in a fresh worktree cut from the remote main branch, not in a checkout that may be
on an old branch.

## 4. Update the published guides

- **Results page:** add a new dated section at the top covering what ran (harness and
  limits), outcomes with denominators, the by-type breakdown, what failed and why,
  what is still unknown, and a link to the JSON. When the corpus and the guides share a
  repository, ship both in one merge request and link the file by path; pin the link to
  the merged commit in a follow-up edit.
- **Member guide:** the coverage table, the current-evidence rows, and any new method
  step the run taught.
- **Provider pages,** when a provider's models were measured.
- Use exact status words: written, merged, published. "Published" means you loaded the
  live page and saw the new section.

For IrregularChat, the pages live in the monorepo under
`apps/wiki/src/content/docs/ai-ml/` and publish through a merge request, then `main`
CI, to [Irregularpedia](https://irregularpedia.org/ai-ml/model-testing-results-and-evidence/).
The separate GitLab project wiki does not publish them.

## 5. Check the skills

Skills quote methods, budgets, model names and links, and they go stale silently.
After every run:

1. **Find every copy.** Run [`scripts/check_copies.py`](../scripts/check_copies.py) from
   this skill. It lists which copy of each skill every harness loads (Claude, Codex,
   Vibe, OpenCode), resolves links to their source repositories, and names the files
   that differ between copies. Add `--source DIR` for a repository that keeps copies no
   harness links to. Note any installer that writes one copy over another.
2. **Search for what the run changed** with `--pattern`: old profile values (output
   cap, deadline), model and route labels, case counts, renamed files. Run a positive
   control first: search for a value you know is present.
   The script searches skill directories only. Search the corpus, guides, policy
   documents, agent profiles and rules files with `git grep` against each repository's
   remote main branch.
3. **Reconcile the copies.** General method goes into every copy. Private hosts,
   accounts and paths stay in the private copy, in files the public copy doesn't have.
4. **Put method lessons in the skill and results on the results page.** The skill
   links to results rather than quoting them.
5. **Run each skill repository's checks** (portability, secret scan, tests), merge,
   and update each checkout a harness links to.

## 6. Change routing only in a separate, approved change

Benchmark evidence never changes production routing by itself. If the result supports
a change, write a proposal with the task family, evidence links, time and cost per
accepted result, and a rollback. Shadow it against the incumbent. Then change the
profiles, policy or failover in their own reviewed change, update the model-policy
document in the same change, and confirm the live worker's own session reports the
new model. The shadow is done when the proposed and incumbent routes have both been
recorded on the same real tasks and the comparison is written down.

## 7. Write the handoff

Write a dated operator note: what ran, where the evidence lives, what was updated (with
a status word for each), and what was deferred with its revisit trigger. Commit and
merge request bodies carry the same facts.
The handoff is done when someone who was not in the session can find the evidence and
the open items from the note alone.

## Checklist

- [ ] Unpublished earlier runs found and accounted for
- [ ] Every slot reconciled; JSON frozen and hashed
- [ ] Tables computed from the JSON
- [ ] Headline over all attempts; exclusions labelled; by-type breakdown; provider failures separated
- [ ] Corpus: report, results, README, plus roster, catalog and coverage as needed; validator and tests pass
- [ ] Guides: results page and member guide (and provider pages); merged; live page checked
- [ ] Skills: copies found, searched, reconciled, checks run, checkouts updated
- [ ] Routing unchanged, or a separate approved change verified live
- [ ] Handoff note written
