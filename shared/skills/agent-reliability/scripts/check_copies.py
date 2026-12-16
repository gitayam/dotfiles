#!/usr/bin/env python3
"""Show which copy of a skill each coding harness loads, and where the copies differ.

Read-only. Prints paths, file names and line numbers, never file contents.

    check_copies.py                       every skill found in a harness directory
    check_copies.py agent-reliability     named skills only
    check_copies.py --source DIR          also compare copies kept in DIR/<skill>
    check_copies.py --pattern '8,?192'    list file:line where a stale value still appears
    check_copies.py --strict              exit 1 when copies differ
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

HARNESSES = {"claude": ".claude/skills", "agents": ".agents/skills", "codex": ".codex/skills",
             "vibe": ".vibe/skills", "opencode": ".config/opencode/skills", "agy": ".gemini/config/skills"}
SKIP = {"__pycache__", "logs", ".DS_Store", ".git"}
LIMIT = 2_000_000


def files(root):
    """Relative path -> SHA-256 for every regular file kept in a skill directory."""
    found = {}
    for directory, names, entries in os.walk(root):
        names[:] = sorted(n for n in names if n not in SKIP)
        for name in sorted(entries):
            path = Path(directory) / name
            if name in SKIP or path.is_symlink() or not path.is_file():
                continue
            if path.stat().st_size > LIMIT:
                found[path.relative_to(root).as_posix()] = "too-large"
                continue
            found[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return found


def inspect(home, sources, names, pattern):
    loaded, broken = {}, []
    for harness, relative in HARNESSES.items():
        base = home / relative
        if not base.is_dir():
            continue
        for entry in sorted(base.iterdir()):
            if entry.name.startswith(".") or (names and entry.name not in names):
                continue
            if entry.is_symlink() and not entry.exists():
                broken.append({"skill": entry.name, "harness": harness, "link": str(entry)})
            elif entry.is_dir():
                loaded.setdefault(entry.name, {})[harness] = str(entry.resolve())
    for name in names or []:
        loaded.setdefault(name, {})
    report = []
    for name in sorted(loaded):
        copies = {}
        for harness, path in loaded[name].items():
            copies.setdefault(path, []).append(harness)
        for source in sources:
            candidate = (source / name).resolve()
            if candidate.is_dir():
                copies.setdefault(str(candidate), [])
        listings = {path: files(Path(path)) for path in copies}
        every = sorted(set().union(*listings.values())) if listings else []
        differing = [f for f in every if len({listing.get(f) for listing in listings.values()}) > 1]
        hits = []
        if pattern:
            for path, listing in listings.items():
                for relative in listing:
                    target = Path(path) / relative
                    if listing[relative] == "too-large":
                        continue
                    try:
                        text = target.read_text(encoding="utf-8")
                    except (UnicodeError, OSError):
                        continue
                    hits += [f"{target}:{number}" for number, line in enumerate(text.splitlines(), 1)
                             if pattern.search(line)]
        report.append({"skill": name,
                       "copies": [{"path": path, "loaded_by": sorted(harnesses), "files": len(listings[path])}
                                  for path, harnesses in sorted(copies.items())],
                       "not_loaded_by": sorted(set(HARNESSES) - set(loaded[name])),
                       "differing_files": [{"file": f, "missing_in": sorted(p for p, l in listings.items() if f not in l)}
                                           for f in differing],
                       "pattern_hits": hits})
    return {"skills": report, "broken_links": broken}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("skills", nargs="*")
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--source", type=Path, action="append", default=[],
                        help="directory that holds skill copies no harness links to")
    parser.add_argument("--pattern", help="regular expression to search for in every copy")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--strict", action="store_true", help="exit 1 when copies of a skill differ")
    args = parser.parse_args(argv)
    try:
        pattern = re.compile(args.pattern) if args.pattern else None
    except re.error as error:
        parser.error(f"invalid --pattern: {error}")
    result = inspect(args.home.expanduser(), [s.expanduser() for s in args.source], args.skills, pattern)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for item in result["skills"]:
            state = ("no copy found" if not item["copies"] else
                     "one copy" if len(item["copies"]) == 1 else
                     "copies identical" if not item["differing_files"] else
                     f"{len(item['differing_files'])} file(s) differ")
            print(f"{item['skill']}: {state}")
            for copy in item["copies"]:
                users = ", ".join(copy["loaded_by"]) or "no harness (source only)"
                print(f"  {copy['path']}  <- {users}")
            for entry in item["differing_files"]:
                where = f" (missing in {len(entry['missing_in'])})" if entry["missing_in"] else ""
                print(f"    differs: {entry['file']}{where}")
            for hit in item["pattern_hits"]:
                print(f"    pattern: {hit}")
            if pattern and not item["pattern_hits"] and item["copies"]:
                print("    pattern: no match")
        for link in result["broken_links"]:
            print(f"BROKEN LINK: {link['link']}")
        if pattern:
            total = sum(len(item["pattern_hits"]) for item in result["skills"])
            print(f"pattern matched {total} line(s) in {len(result['skills'])} skill(s). "
                  "Zero means nothing only after a search for a known value matched.")
    differ = any(item["differing_files"] for item in result["skills"])
    missing = any(not item["copies"] for item in result["skills"])
    return 1 if result["broken_links"] or missing or (args.strict and differ) else 0


if __name__ == "__main__":
    sys.exit(main())
