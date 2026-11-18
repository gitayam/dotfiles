# Truth map template

Title: **What keeps going wrong in <repositories>, and what to check first**

## The most valuable rows

Five to ten rows, each in this shape:

### <The mistake, in one line>

- **How it shows up:** <symptoms as reported>
- **The usual fix:** <pattern>, for example <link to a good fix>
- **Have you checked …?**
  - <question> — <quickest check: command, file, query or setting>
- **Evidence:** <at least two links: issues, commits, release notes>
- **Guard:** <existing test, lint, hook, agent rule or runbook> | *proposed:* <guard>
- **Class / area / evidence label:** <class> / <area> / verified | inferred | reported

## By area

One section per area, listing its rows (short form: mistake, check, evidence).

## Already covered

Classes that stopped recurring after a guard landed: class, guard, date, last
instance before it.

## Notable single cases

Severe one-off failures worth knowing, with their links. Not counted as common.

## Method and coverage

- Repositories, refs and SHAs; time window.
- Fix commits scanned (total, classified as fix, revert, hotfix); release tags in
  the window and patch releases.
- Issues: listing coverage; issues read in depth and why they were chosen.
- Lessons already encoded that were mapped (files).
- Sources unavailable, and what that means for the map.
- What would change a row: the check that would confirm or refute it.
