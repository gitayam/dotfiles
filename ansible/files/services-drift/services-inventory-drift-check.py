#!/usr/bin/env python3
"""Detect drift between inventory/custom/services.yaml (deployed as
/etc/services-inventory.yaml) and what's actually on disk / running.

Built 2026-07-30 after the third manual audit-and-fix pass on services.yaml
in three months (2025-09-30, 2026-07-14, 2026-07-29) found the same class of
problems each time: real services missing from the inventory entirely,
enabled entries pointing at deleted directories, disabled entries that were
actually live. This closes the loop so it's an alert instead of a periodic
manual audit.
"""
import json
import os
import subprocess
import sys
import urllib.request

import yaml

INVENTORY_PATH = "/etc/services-inventory.yaml"
HOME_DIR = "/datadrive/home"
COMPOSE_FILENAMES = {
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
}
# Directories under HOME_DIR that are never real services (archives, git
# checkouts of unrelated projects, etc) - skip during the disk scan.
SKIP_DIR_NAMES = {".git", "node_modules", "_archived", "_backups", "_config",
                  "_infrastructure", "backup", "backups", "upgrade-backups"}
# Dated copies of a compose dir kept before a change (backup-20260928_102330,
# backup-calendar-20261111). They share the live project's name, so
# `docker compose ps` in them reports the live containers.
SKIP_DIR_PREFIXES = ("backup-", "backup_")
MAX_SCAN_DEPTH = 3  # catches outline/X, mailcow/mailcow-dockerized, muse/streaming

NTFY_URL = os.environ.get("NTFY_URL", "http://127.0.0.1:2586")
NTFY_TOPIC = os.environ.get("NTFY_TOPIC", "cron-alerts")
NTFY_TOKEN = os.environ.get("NTFY_TOKEN", "")


def load_ntfy_conf():
    global NTFY_URL, NTFY_TOPIC, NTFY_TOKEN
    path = "/etc/cron-notify.conf"
    if not os.path.exists(path):
        return
    with open(path) as f:
        for line in f:
            line = line.strip()
            if "=" not in line or line.startswith("#"):
                continue
            k, v = line.split("=", 1)
            if k == "NTFY_URL":
                NTFY_URL = v
            elif k == "NTFY_TOPIC":
                NTFY_TOPIC = v
            elif k == "NTFY_TOKEN":
                NTFY_TOKEN = v


def notify(title, message, priority="default"):
    req = urllib.request.Request(
        f"{NTFY_URL}/{NTFY_TOPIC}",
        data=message.encode(),
        method="POST",
        headers={
            "Title": title,
            "Priority": priority,
            **({"Authorization": f"Bearer {NTFY_TOKEN}"} if NTFY_TOKEN else {}),
        },
    )
    try:
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:
        print(f"ntfy post failed (non-fatal): {e}", file=sys.stderr)


def load_inventory():
    if not os.path.exists(INVENTORY_PATH):
        print(f"{INVENTORY_PATH} not found — skipping drift check", file=sys.stderr)
        sys.exit(0)
    with open(INVENTORY_PATH) as f:
        data = yaml.safe_load(f)
    return data.get("docker_compose_services", [])


def scan_disk_compose_dirs():
    found = set()
    base_depth = HOME_DIR.rstrip("/").count("/")
    for root, dirs, files in os.walk(HOME_DIR):
        depth = root.count("/") - base_depth
        if depth >= MAX_SCAN_DEPTH:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs
                   if d not in SKIP_DIR_NAMES and not d.startswith(SKIP_DIR_PREFIXES)]
        if any(fn in COMPOSE_FILENAMES for fn in files):
            found.add(root)
    return found


def compose_project_running(path):
    """True if `docker compose ps -q` returns anything for this directory."""
    try:
        out = subprocess.run(
            ["docker", "compose", "ps", "-q"],
            cwd=path, capture_output=True, text=True, timeout=15,
        )
        if out.returncode != 0:
            # e.g. the compose file needs an env file this user cannot read:
            # unknown, not "0 running" (such stacks were live when it said 0)
            return None
        return bool(out.stdout.strip())
    except Exception:
        return None  # unknown - don't report a false positive


def main():
    load_ntfy_conf()
    inventory = load_inventory()
    inventory_paths = {os.path.normpath(e["path"]): e for e in inventory}
    disk_paths = {os.path.normpath(p) for p in scan_disk_compose_dirs()}

    undocumented = sorted(disk_paths - set(inventory_paths))

    stale_enabled = []
    stale_disabled = []
    for norm_path, entry in inventory_paths.items():
        name = entry.get("name", norm_path)
        enabled = entry.get("enabled", False)
        exists = os.path.isdir(norm_path)
        if enabled and not exists:
            stale_enabled.append(f"{name}: enabled but directory missing ({norm_path})")
            continue
        if not exists:
            continue  # disabled + missing is expected (documented decommission)
        running = compose_project_running(norm_path)
        if running is None:
            continue
        if enabled and not running:
            stale_enabled.append(f"{name}: enabled in inventory but 0 containers running")
        elif not enabled and running and not entry.get("expect_running_while_disabled"):
            stale_disabled.append(f"{name}: disabled in inventory but IS running ({norm_path})")

    issues = []
    if undocumented:
        issues.append("Compose dirs found on disk but missing from services.yaml:\n  " +
                       "\n  ".join(undocumented))
    if stale_enabled:
        issues.append("Enabled in services.yaml but not actually running:\n  " +
                       "\n  ".join(stale_enabled))
    if stale_disabled:
        issues.append("Disabled in services.yaml but actually running:\n  " +
                       "\n  ".join(stale_disabled))

    if issues:
        notify("services.yaml drift detected", "\n\n".join(issues), "default")
        print("\n\n".join(issues))
    else:
        print("no drift detected")


if __name__ == "__main__":
    main()
