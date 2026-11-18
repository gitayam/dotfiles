---
name: issue-commonalities
description: "Truth map for engineers from a codebase's history, for Hermes: recurring bugs and mistakes from bug issues, fix and revert commits and releases, with their usual fixes and 'have you checked …?' checks."
---

# Issue commonalities for Hermes

Use the current request or the text following `/issue-commonalities` as the
scope. Load [the shared workflow](WORKFLOW.md) before analyzing, using
`skill_view(name="issue-commonalities", file_path="WORKFLOW.md")`. Linked
references and `scripts/collect_fixes.py` can be viewed through the same skill
directory.

Follow the current profile and workspace's approved model/credential policy. Run
the collector against a committed ref with an explicit private output path, and
inspect its manifest before reporting coverage. For a large history, cluster in
bounded shards rather than reading everything in one call. A denied read
remains a gap; respect tool approval denials.

Return a truth map with evidence labels. Do not create Hermes cards, mutate
GitHub, write rules or hooks, or persist lessons merely because this skill was
invoked. Preserve explicit authority for actions the user separately requested.
