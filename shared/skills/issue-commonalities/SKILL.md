---
name: issue-commonalities
description: "Find what keeps going wrong in a codebase: mine bug issues, fix and revert commits and releases for recurring mistakes, their usual fixes, and the 'have you checked …?' questions that catch them. Delivers a truth map for engineers; changing code, issues or rules is a separate request."
---

# Issue commonalities

Load and follow [the shared workflow](WORKFLOW.md) before analyzing the current
request. It defines the evidence, the bar for calling a pattern common, and the
truth map's shape. It reuses the evidence contract of the `issue-strategy`
skill. Load the [root-cause taxonomy](references/bug-taxonomy.md) and the
[truth map template](references/truth-map.md) when you reach those steps.

The local collector is `scripts/collect_fixes.py` (git only, no network); for
issues, use `issue-strategy`'s `scripts/collect_github.py`. Keep collections
and company findings outside publishable repositories, and use the workspace's
approved models and credentials. Agent-specific entrypoints are selected at
installation; all versions carry the same workflow, references and collector.
