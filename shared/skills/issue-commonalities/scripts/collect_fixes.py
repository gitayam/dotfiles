#!/usr/bin/env python3
"""Collect a repository's fix history for the issue-commonalities workflow.

Read-only and local: runs `git log` and `git tag` against a committed ref, never
the working tree, and makes no network request. By default it reads the changes
that landed on the ref's first-parent line (squashed commits, direct commits and
pull-request merges, the latter by their pull-request title), so commits made
inside a pull request ("address review") are not counted as bugs; --all-commits
reads every non-merge commit instead. Writes one record per fix, revert or
hotfix in the window, a summary and a manifest with coverage, into a NEW output
directory (an existing one is never overwritten).
The root-cause class is a keyword guess, labelled "inferred": confirm it by
reading the diff before counting it.
"""
import argparse
import collections
import datetime
import json
import re
import subprocess
import sys
from pathlib import Path

VERSION = '2'

CLASSES = {
    'config-drift': r'\benv\b|config|setting|variable|\bport\b|default|\.env|compose|mismatch|drift',
    'contract-drift': r'schema|contract|payload|rename|generated|stale client|\bproto|openapi|field',
    'data-migration': r'migration|alembic|goose|backfill|constraint|\benum|nullable|\brls\b|row.level|tenant polic',
    'time-date': r'timezone|\btz\b|\butc\b|\bdst\b|\bdate\b|\bday\b|clock|midnight|offset|epoch',
    'null-empty-limits': r'\bnull\b|\bnone\b|\bempty\b|undefined|\bzero\b|missing|\blimit|paginat|truncat|overflow|budget',
    'concurrency-ordering': r'\brace\b|concurren|retry|idempot|duplicate|deadlock|\bqueue|backlog|ordering|\block\b',
    'cache-staleness': r'cache|stale|invalidat|\bttl\b|reload|restart|rebuild',
    'auth-tenancy': r'\bauth(?:n|z|enticat\w*|ori[sz]\w*)?\b|permission|forbidden|\b401\b|\b403\b|\btoken|oidc|\bsso\b|\brole|tenant|cross.org|leak',
    'external-dependency': r'api change|rate.limit|\b429\b|expired|credential|\bkey\b|upstream|provider|vendor|outage|\baction\b',
    'resource-performance': r'\bslow|timeout|n\+1|memory|\boom\b|\bcpu\b|\bload\b|performance|unbounded|\bpoll',
    'ai-output': r'\bllm|\bmodel\b|prompt|\bjson\b|schema.valid|empty response|max_tokens|hallucinat|injection|temperature',
    'build-release-ci': r'\bci\b|workflow|\bbuild\b|\bpin\b|lockfile|\bversion|release|\btag\b|flaky|runner',
    'ui-state-i18n': r'loading|empty state|error state|spinner|translation|i18n|locale|\blabel|render',
    'observability-silent-failure': r'silent|swallow|ignored|no error|\blogg|alert|monitor|healthcheck',
}
CONVENTIONAL = re.compile(r'^(?P<type>[a-z]+)(?:\((?P<scope>[^)]*)\))?!?:\s')
FIX_WORDS = re.compile(r'\b(fix(?:e[sd])?|bug|regression|hotfix|broken|crash(?:es|ed)?|leak|incorrect|wrong)\b', re.I)
ISSUE_REF = re.compile(r'(?:\b(fix(?:e[sd])?|close[sd]?|resolve[sd]?)\s+)?#(\d+)\b', re.I)
REVERTS = re.compile(r'This reverts commit ([0-9a-f]{7,40})')
TESTS = re.compile(r'(^|/)(tests?|__tests__|e2e|spec)/|_test\.|\.test\.|\.spec\.|(^|/)test_[^/]+\.py$')
SEMVER = re.compile(r'^v?(\d+)\.(\d+)\.(\d+)$')
MERGE_PR = re.compile(r'^Merge pull request #(\d+) from \S+?/(\S+)')
TRAILER = re.compile(r'^\s*(?:[A-Za-z-]+-by|Generated with|Change-Id|Signed-off-by)\b.*$|^\s*\W*Generated with .*$', re.I | re.M)
ITERATION = re.compile(r'^(?:[a-z]+(?:\([^)]*\))?!?:\s*)?(?:address(?:es|ed)?\s+(?:self-)?review|resolve failing ci|apply review)', re.I)
BRANCH_KIND = {'fix': 'fix', 'bugfix': 'fix', 'hotfix': 'hotfix', 'revert': 'revert'}


def git(repo, *args):
    result = subprocess.run(['git', '-C', str(repo), *args], capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f'git {" ".join(args[:2])} failed: {result.stderr.strip()[:200]}')
    return result.stdout


def kind_of(subject, body):
    if ITERATION.match(subject):
        return 'iteration'
    m = CONVENTIONAL.match(subject)
    ctype = m.group('type') if m else None
    # Only the subject or the body's first line: a squashed pull request lists its own
    # commits, including reverts made inside it, in the body.
    if subject.startswith('Revert "') or ctype == 'revert' or REVERTS.match(body.lstrip()):
        return 'revert'
    if ctype == 'hotfix' or re.search(r'\bhotfix\b', subject, re.I):
        return 'hotfix'
    if ctype in ('fix', 'bugfix', 'security'):
        return 'fix'
    if ctype is None and FIX_WORDS.search(subject):
        return 'fix'
    return None


def class_guess(text):
    text = text.lower()
    scores = {name: len(re.findall(pattern, text)) for name, pattern in CLASSES.items()}
    best = max(scores, key=lambda name: scores[name])
    return best if scores[best] else 'unclassified'


def area_of(path):
    parts = path.split('/')
    return '/'.join(parts[:2]) if len(parts) > 2 else parts[0]


def landed(subject, body):
    """Return (subject, body, kind) for a commit, reading a pull-request merge by its title and branch."""
    m = MERGE_PR.match(subject)
    if not m:
        return subject, body, kind_of(subject, body)
    number, branch = m.groups()
    lines = [line for line in body.splitlines() if line.strip()]
    title = lines[0].strip() if lines else branch
    rest = '\n'.join(lines[1:] + [f'#{number}', f'branch {branch}'])
    kind = kind_of(title, rest)
    prefix = re.split(r'[/-]', branch, maxsplit=1)[0].lower()
    if kind in (None, 'iteration') and prefix in BRANCH_KIND:
        kind = BRANCH_KIND[prefix]
    return title, rest, kind


def parse_log(raw):
    for record in raw.split('\x1e')[1:]:
        head, _, stat = record.partition('\x1d')
        sha, date, parents, subject, body = (head.split('\x1f') + ['', '', '', '', ''])[:5]
        files = []
        for line in stat.strip().splitlines():
            cols = line.split('\t')
            if len(cols) == 3:
                added, deleted, path = cols
                files.append((path, int(added) if added.isdigit() else 0, int(deleted) if deleted.isdigit() else 0))
        merge = len(parents.split()) > 1
        yield sha.strip(), date.strip(), merge, subject.strip(), TRAILER.sub('', body).strip(), files


def collect(repo, ref, since, until, all_commits=False):
    sha = git(repo, 'rev-parse', '--verify', f'{ref}^{{commit}}').strip()
    window = [f'--since={since}'] + ([f'--until={until}'] if until else [])
    mode = ['--no-merges'] if all_commits else ['--first-parent', '--diff-merges=first-parent']
    raw = git(repo, 'log', sha, *mode, *window, '--format=%x1e%H%x1f%cs%x1f%P%x1f%s%x1f%b%x1d', '--numstat')
    counts, fixes = collections.Counter(), []
    for commit, date, merge, subject, body, files in parse_log(raw):
        counts['scanned'] += 1
        counts['pull_request_merges'] += bool(merge and MERGE_PR.match(subject))
        if merge and not MERGE_PR.match(subject):
            counts['other_merges_skipped'] += 1
            continue
        subject, body, kind = landed(subject, body)
        if kind == 'iteration':
            counts['review_iteration_skipped'] += 1
        if kind in (None, 'iteration'):
            continue
        m = CONVENTIONAL.match(subject)
        refs = ISSUE_REF.findall(subject + '\n' + body)
        fixes.append({
            'sha': commit, 'date': date, 'kind': kind, 'subject': subject, 'body': body[:4000],
            'scope': (m.group('scope') if m else None) or None,
            'issues': sorted({int(n) for _, n in refs}),
            'closes': sorted({int(n) for word, n in refs if word}),
            'reverts': REVERTS.findall(body) if kind == 'revert' else [],
            'files': [f for f, _, _ in files], 'areas': sorted({area_of(f) for f, _, _ in files}),
            'lines_changed': sum(a + d for _, a, d in files),
            'tests_touched': any(TESTS.search(f) for f, _, _ in files),
            'class_guess': class_guess(subject + '\n' + body), 'class_evidence': 'inferred',
        })
    return sha, counts, fixes


def collect_tags(repo, sha, since, until):
    # A real tab: `git tag --format` does not expand %x hex escapes, and ref names cannot contain a tab.
    raw = git(repo, 'tag', '--merged', sha, '--sort=creatordate', '--format=%(refname:short)\t%(creatordate:iso-strict)')
    tags, previous = [], None
    for line in raw.splitlines():
        name, _, when = line.partition('\t')
        if not when:
            continue
        stamp = datetime.datetime.fromisoformat(when.replace('Z', '+00:00'))
        day = stamp.date().isoformat()
        m = SEMVER.match(name)
        entry = {'tag': name, 'date': day, 'patch_release': False, 'within_24h_of_previous': False}
        if m and previous and previous['semver']:
            same_minor = previous['semver'][:2] == m.groups()[:2]
            entry['patch_release'] = same_minor and int(m.group(3)) > int(previous['semver'][2])
        if previous:
            entry['within_24h_of_previous'] = (stamp - previous['stamp']).total_seconds() < 86400
        previous = {'semver': m.groups() if m else None, 'stamp': stamp}
        if day >= since and (not until or day <= until):
            tags.append(entry)
    return tags


def summarise(fixes, tags):
    count = lambda key: collections.Counter(key(f) for f in fixes)
    areas = collections.Counter(a for f in fixes for a in f['areas'])
    files = collections.Counter(p for f in fixes for p in f['files'])
    issues = collections.Counter(n for f in fixes for n in f['issues'])
    return {
        'by_kind': dict(count(lambda f: f['kind'])),
        'by_class_guess': dict(count(lambda f: f['class_guess']).most_common()),
        'by_scope': dict(count(lambda f: f['scope'] or '(none)').most_common(30)),
        'by_area': dict(areas.most_common(30)),
        'by_month': dict(sorted(count(lambda f: f['date'][:7]).items())),
        'hotspot_files': dict(files.most_common(30)),
        'most_referenced_issues': dict(issues.most_common(20)),
        'fixes_with_tests': sum(f['tests_touched'] for f in fixes),
        'reverts': [{'sha': f['sha'][:10], 'date': f['date'], 'subject': f['subject'][:120]} for f in fixes if f['kind'] == 'revert'],
        'tags': {'total': len(tags), 'patch_releases': sum(t['patch_release'] for t in tags),
                 'within_24h_of_previous': sum(t['within_24h_of_previous'] for t in tags),
                 'days_with_a_tag': len({t['date'] for t in tags})},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--repo-dir', type=Path, required=True, help='An existing checkout; only its committed history is read')
    parser.add_argument('--ref', default='HEAD', help='Ref to read, such as origin/main (default HEAD)')
    parser.add_argument('--since', required=True, help='First day, YYYY-MM-DD')
    parser.add_argument('--until', help='Last day, YYYY-MM-DD (default: no limit)')
    parser.add_argument('--output', type=Path, required=True, help='A NEW private directory outside the checkout')
    parser.add_argument('--all-commits', action='store_true',
                        help='Read every non-merge commit, including those made inside pull requests')
    args = parser.parse_args(argv)
    for day in filter(None, [args.since, args.until]):
        datetime.date.fromisoformat(day)
    if args.output.exists():
        print(f'refusing to write: {args.output} already exists', file=sys.stderr)
        return 2
    repo = args.repo_dir.resolve()
    if args.output.resolve().is_relative_to(repo):
        print('refusing to write inside the checkout', file=sys.stderr)
        return 2
    sha, counts, fixes = collect(repo, args.ref, args.since, args.until, args.all_commits)
    tags = collect_tags(repo, sha, args.since, args.until)
    summary = summarise(fixes, tags)
    args.output.mkdir(parents=True)
    with open(args.output / 'fixes.jsonl', 'w') as out:
        for f in fixes:
            out.write(json.dumps(f) + '\n')
    (args.output / 'tags.json').write_text(json.dumps(tags, indent=1))
    (args.output / 'summary.json').write_text(json.dumps(summary, indent=1))
    manifest = {
        'tool': 'issue-commonalities/collect_fixes.py', 'version': VERSION,
        'collected_at': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'),
        'repo_dir': str(repo), 'ref': args.ref, 'sha': sha, 'since': args.since, 'until': args.until,
        'coverage': {'mode': 'all non-merge commits' if args.all_commits else 'first-parent (landed changes)',
                     'commits_scanned': counts['scanned'], 'pull_request_merges': counts['pull_request_merges'],
                     'other_merges_skipped': counts['other_merges_skipped'],
                     'review_iteration_skipped': counts['review_iteration_skipped'],
                     'fix_records': len(fixes), 'tags_in_window': len(tags),
                     'class_guess': 'keyword heuristic; confirm by reading the diff',
                     'tags': 'if releases are cut automatically per merge, patch cadence is not an escaped-bug signal'},
        'network': False,
    }
    (args.output / 'manifest.json').write_text(json.dumps(manifest, indent=1))
    print(f"{counts['scanned']} commits scanned at {sha[:10]} ({'all' if args.all_commits else 'first-parent'}); {len(fixes)} fix records "
          f"({summary['by_kind']}); {summary['fixes_with_tests']} touched tests; "
          f"{len(tags)} tags, {summary['tags']['patch_releases']} patch releases.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
