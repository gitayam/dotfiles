# Issue commonalities

`shared/skills/issue-commonalities` turns a codebase's history into a **truth
map** for engineers: the mistakes that keep recurring, how they were fixed, and
the "have you checked …?" questions that would have caught them sooner. It is
built on the evidence contract of [issue strategy](issue-strategy.md) (evidence
labels, honest coverage, read-only analysis, proposals rather than actions).

## What it reads

- **Fix history:** fix, revert and hotfix commits in a time window, with their
  scope, referenced issues, areas and files, and whether tests changed.
- **Bug issues:** through issue-strategy's GitHub collector, with a bounded,
  explained sample read in depth.
- **Releases:** tags in the window, patch releases and same-day follow-ups.
- **Lessons already in the repository:** agent rules, incident reports,
  after-action reviews, regression tests and hooks, mapped instead of
  rediscovered.

## The collector

`scripts/collect_fixes.py` uses the standard library and `git` only. It reads a
committed ref (never the working tree), makes no network request, refuses an
existing output directory or one inside the checkout, and writes `fixes.jsonl`,
`tags.json`, `summary.json` and a `manifest.json` with coverage.

```sh
python3 shared/skills/issue-commonalities/scripts/collect_fixes.py \
  --repo-dir /absolute/checkout --ref origin/main --since 2026-05-01 \
  --output /private/review/fixes-snapshot
```

Each record's root-cause class is a keyword guess from
[the taxonomy](../shared/skills/issue-commonalities/references/bug-taxonomy.md),
labelled *inferred*: confirm it by reading the diff before counting it.

## The deliverable

[The truth map template](../shared/skills/issue-commonalities/references/truth-map.md):
the most valuable rows first (mistake, how it shows up, usual fix, checks,
at least two pieces of evidence, the guard), then the map by area, what is
already covered, notable single cases, and method and coverage. A pattern is
common only with two or more independent instances.

## Installation

`scripts/setup_work_hermes.py` installs it beside issue-strategy (Hermes
management skills, the workspace's `.claude/skills` and `~/.claude/skills`)
through `install_shared_skill`, writing the platform's adapter as `SKILL.md`.
Tests: `scripts/test_issue_commonalities.py`.
