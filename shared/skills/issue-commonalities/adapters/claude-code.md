---
name: issue-commonalities
description: "Find recurring bugs and mistakes in a codebase from bug issues, fix and revert commits and releases; derive the usual fixes and 'have you checked …?' questions as a truth map for engineers."
argument-hint: "[OWNER/REPO or checkout path] [time window or area]"
---

# Issue commonalities for Claude Code

Scope: $ARGUMENTS

If arguments are empty, use the current user request. Read and follow
[the shared workflow](WORKFLOW.md) before analyzing; it defines the evidence,
what counts as common, and the truth map's shape. Supporting references and the
local collector `scripts/collect_fixes.py` are relative to this skill directory.
For issues, use the `issue-strategy` skill's `scripts/collect_github.py`.

Respect the workspace's CLAUDE.md/AGENTS.md, approved provider/account and normal
Claude Code permissions. This skill adds no tool pre-approvals or automatic
commands. Read committed refs, not someone else's working tree. Deliver a truth
map with coverage and evidence labels; proposed guards (tests, lint, hooks,
agent rules) stay proposals. Creating issues, rules, hooks or code is a
separate request.
