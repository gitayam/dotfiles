"""Preview or link the shared iphone-use skill for local Mac clients."""

import argparse
import os
from pathlib import Path
import sys


def client_home(name):
    value = os.environ.get(name.upper() + "_HOME")
    return Path(value).expanduser() if value else Path.home() / ("." + name)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clients", nargs="+", choices=("claude", "codex", "hermes"))
    parser.add_argument("--source", type=Path, help="trusted vibe-coding checkout",
                        default=Path(__file__).resolve().parents[2] / "vibe-coding")
    parser.add_argument("--apply", action="store_true", help="create missing links")
    args = parser.parse_args(argv)
    if sys.platform != "darwin":
        print("SKIP iPhone Mirroring requires macOS")
        return 0

    source = args.source.expanduser().resolve() / "skills/iphone-use"
    required = ("SKILL.md", "references/mac.md", "references/home-screen.md",
                "references/reminders.md")
    for name in required:
        if not (source / name).is_file():
            parser.error(f"missing {source / name} (check --source and update vibe-coding)")
    if "name: iphone-use" not in (source / "SKILL.md").read_text().splitlines():
        parser.error("unexpected skill name")
    print(f"Source {source}")
    roots = {
        "claude": client_home("claude") / "skills",
        "codex": client_home("agents") / "skills",
        "hermes": client_home("hermes") / "skills/apple",
    }
    missing = []
    conflicts = []
    for client in dict.fromkeys(args.clients):
        link = roots[client] / source.name
        if client == "codex":
            legacy = client_home("codex") / "skills" / source.name
            if os.path.lexists(legacy) and legacy.parent.resolve() != link.parent.resolve():
                conflicts.append(legacy)
                continue
        if link.is_symlink() and link.resolve() == source:
            print(f"OK {link}")
        elif os.path.lexists(link):
            conflicts.append(link)
        else:
            missing.append(link)

    if conflicts:
        for link in conflicts:
            print(f"CONFLICT preserved {link}", file=sys.stderr)
        return 1
    for link in missing:
        if args.apply:
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(source, target_is_directory=True)
        print(f"{'LINKED' if args.apply else 'WOULD LINK'} {link}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError) as error:
        sys.exit(f"Cannot link iphone-use: {error}")
