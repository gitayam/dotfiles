#!/bin/bash
# Shared by macos/initial_macos_setup.sh and linux/initial_linux_setup.sh.
# Source it after setting REPO_ROOT. Stays bash 3.2 compatible for macOS.

# Problems collected during the run, printed together at the end
PROBLEMS=()
# Things the user does after the run (approve an extension, App Store installs)
NEXT_STEPS=()

VIBE_CODING_CHOICES=()
VIBE_CODING_URL="https://git.juntogroups.org/public-repos/vibe-coding.git"
VIBE_CODING_DIR="$(dirname "$REPO_ROOT")/vibe-coding"
# Private full versions of the same rules and skills (sac/agent-config); used only when
# already cloned beside this repo, since cloning it needs credentials and would prompt.
AGENT_CONFIG_DIR="$(dirname "$REPO_ROOT")/agent-config"

note_problem() {
  PROBLEMS+=("$1")
}

note_next_step() {
  NEXT_STEPS+=("$1")
}

is_dry_run() {
  [[ "${DRY_RUN:-0}" == "1" ]]
}

# True for y, Y, yes, Yes, YES: every (y/n) answer goes through this, so "Y"
# never silently means no
is_yes() {
  [[ "$1" =~ ^[Yy]([Ee][Ss])?$ ]]
}

# git must never stop for credentials or a host key once the questions are done
git_batch() {
  GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND="ssh -o BatchMode=yes" git "$@"
}

# Ask for the password once and keep the sudo ticket fresh, so Homebrew's pkg
# installers and the system settings never stop to ask again.
start_sudo_keepalive() {
  echo "Enter your password once. The rest of the setup runs without questions."
  if ! sudo -v; then
    echo "❌ Setup needs administrator rights. Re-run as an admin user."
    exit 1
  fi
  ( while kill -0 "$$" 2>/dev/null; do sudo -n true 2>/dev/null; sleep 50; done ) &
  SUDO_KEEPALIVE_PID=$!
  trap 'kill "$SUDO_KEEPALIVE_PID" 2>/dev/null' EXIT
}

# Split a comma-separated answer into unique, trimmed choices. With the menu's
# "None" number as the second argument, None is dropped when anything else was
# picked, so "1,13" installs 1 instead of nothing.
# Usage: parse_choices "1, 2,2" [none] -> prints "1" and "2" on separate lines
parse_choices() {
  local seen=" " item none="$2" picked=()
  local IFS=','
  for item in $1; do
    item=$(echo "$item" | xargs)
    if [[ -n "$item" && "$seen" != *" $item "* ]]; then
      picked+=("$item")
      seen="$seen$item "
    fi
  done
  for item in "${picked[@]}"; do
    [[ -n "$none" && "$item" == "$none" && ${#picked[@]} -gt 1 ]] && continue
    echo "$item"
  done
}

# True if the space-separated list contains the value
has_choice() {
  local value="$1"; shift
  [[ " $* " == *" $value "* ]]
}

# --- What is already on this machine -----------------------------------------
# The menus mark what is already installed, and `--installed` lists it without
# asking anything. A probe looks only at PATH and the filesystem (no brew, apt,
# flatpak or npm call per item), so a menu prints at once. Probes, as KIND:NAME:
#   cmd:NAME        a command on PATH
#   app:NAME.app    a macOS app bundle in /Applications or ~/Applications
#   cask:TOKEN      a Homebrew cask (its Caskroom folder), or the app bundle the
#                   OS script's cask_app names for it (installed outside Homebrew)
#   formula:NAME    a Homebrew formula or alias (its opt link)
#   deb:PACKAGE     a Debian package
#   flatpak:APP_ID  a Flatpak app, system or user
#   npm:PACKAGE     a global npm package (npm's own prefix or ~/.local)
#   path:PATH       a file, folder or link
# Tests point these at fakes with SETUP_BREW_PREFIX, SETUP_APP_DIRS,
# SETUP_NPM_ROOTS and SETUP_FLATPAK_DIRS (colon-separated lists).

# True if NAME exists in one of the colon-separated directories
_in_dirs() {
  local dirs="$1" name="$2" dir
  local IFS=':'
  for dir in $dirs; do
    [[ -n "$dir" && -e "$dir/$name" ]] && return 0
  done
  return 1
}

# Homebrew's prefix without running brew, which may not be installed yet
_setup_brew_prefix() {
  local p
  if [[ -z "${SETUP_BREW_PREFIX+set}" ]]; then
    SETUP_BREW_PREFIX=""
    for p in "${HOMEBREW_PREFIX:-}" /opt/homebrew /usr/local /home/linuxbrew/.linuxbrew; do
      if [[ -n "$p" && -d "$p/Cellar" ]]; then
        SETUP_BREW_PREFIX="$p"
        break
      fi
    done
  fi
  [[ -n "$SETUP_BREW_PREFIX" ]]
}

# npm's global folders, asked for once (npm takes a moment to start)
_setup_npm_roots() {
  if [[ -z "${SETUP_NPM_ROOTS+set}" ]]; then
    SETUP_NPM_ROOTS="$HOME/.local/lib/node_modules"
    command -v npm &>/dev/null && SETUP_NPM_ROOTS="$(npm root -g 2>/dev/null):$SETUP_NPM_ROOTS"
  fi
}

# Usage: is_present KIND:NAME
is_present() {
  local kind="${1%%:*}" name="${1#*:}" app
  case "$kind" in
    cmd) command -v "$name" &>/dev/null ;;
    app) _in_dirs "${SETUP_APP_DIRS:-/Applications:$HOME/Applications}" "$name" ;;
    cask)
      _setup_brew_prefix && [[ -d "$SETUP_BREW_PREFIX/Caskroom/$name" ]] && return 0
      declare -F cask_app >/dev/null || return 1
      app=$(cask_app "$name")
      [[ -n "$app" ]] && is_present "app:$app"
      ;;
    formula) _setup_brew_prefix && [[ -e "$SETUP_BREW_PREFIX/opt/$name" ]] ;;
    deb)
      command -v dpkg-query &>/dev/null &&
        dpkg-query -W -f='${Status}' "$name" 2>/dev/null | grep -q "install ok installed"
      ;;
    flatpak) _in_dirs "${SETUP_FLATPAK_DIRS:-/var/lib/flatpak/app:$HOME/.local/share/flatpak/app}" "$name" ;;
    npm)
      _setup_npm_roots
      _in_dirs "$SETUP_NPM_ROOTS" "$name/package.json"
      ;;
    path) [[ -e "$name" || -L "$name" ]] ;;
    *) return 1 ;;
  esac
}

# Check the parts of one menu item. Each argument is one part, written as probes
# joined by "|" (any one of them counts). Sets INSTALLED_STATE to all, some or
# none, and INSTALLED_MISSING to the parts not found. Sets variables instead of
# printing, so the caches above survive (a $(...) call would lose them).
INSTALLED_STATE="none"
INSTALLED_MISSING=()
installed_state() {
  local part probe found have=0
  local -a probes
  INSTALLED_STATE="none"
  INSTALLED_MISSING=()
  for part in "$@"; do
    found=0
    IFS='|' read -r -a probes <<< "$part"
    for probe in "${probes[@]}"; do
      if is_present "$probe"; then
        found=1
        break
      fi
    done
    if [[ $found -eq 1 ]]; then
      have=$((have + 1))
    else
      INSTALLED_MISSING+=("${probes[0]#*:}")
    fi
  done
  if [[ $# -gt 0 && $have -eq $# ]]; then
    INSTALLED_STATE="all"
  elif [[ $have -gt 0 ]]; then
    INSTALLED_STATE="some"
  fi
}

# Print one menu line, marked when the item is already on this machine.
# Usage: menu_item "4. Claude Code (CLI)" "cmd:claude|cask:claude-code" [more parts...]
menu_item() {
  local label="$1"; shift
  installed_state "$@"
  case "$INSTALLED_STATE" in
    all) echo "$label  [installed]" ;;
    some) echo "$label  [partly installed; missing: ${INSTALLED_MISSING[*]}]" ;;
    *) echo "$label" ;;
  esac
}

# One line for a group that gets no question, plus what is missing from it.
# Usage: installed_summary "Command-line tools" part...
installed_summary() {
  local label="$1"; shift
  installed_state "$@"
  echo "$label: $(($# - ${#INSTALLED_MISSING[@]})) of $# installed"
  if [[ ${#INSTALLED_MISSING[@]} -gt 0 ]]; then
    echo "  not installed: ${INSTALLED_MISSING[*]}"
  fi
}

# Said once, above the first menu
print_menu_help() {
  echo "Enter picks None in every list: type the numbers of what you want."
  echo "[installed] marks what is already on this machine; picking it again only skips it."
  echo "To see this list without the questions, run: $0 --installed"
}

# The vibe-coding menu. Items 1 and 3 are never marked: choosing them again
# links whatever vibe-coding has added since.
menu_vibe_coding() {
  echo "Add the shared AI coding setup from vibe-coding (git.juntogroups.org/public-repos/vibe-coding)?"
  echo "It is cloned to $VIBE_CODING_DIR and linked in, so 'git pull' there updates it."
  echo "Files you already have are never overwritten."
  echo "1. Claude Code rules and skills (~/.claude/rules, looper, vibe-orchestrator, cloud-escalator)"
  menu_item "2. claude-switch: switch Claude Code between cloud and self-hosted backends (~/.local/bin)" "cmd:claude-switch"
  echo "3. Mistral Vibe skills and agents (~/.vibe)"
  menu_item "4. OpenCode config template (~/.config/opencode/opencode.json, only if you have none)" "path:$HOME/.config/opencode/opencode.json"
  echo "5. All of the above"
  echo "6. None (Default)"
}

# The vibe-coding question, asked after the editor/agent question on both OSes
ask_vibe_coding() {
  menu_vibe_coding
  echo -n "Enter your choice (1-6)(Default: 6) (multiple choices separated by commas): "
  read vibe_choice
  VIBE_CODING_CHOICES=($(parse_choices "${vibe_choice:-6}" 6))
  if has_choice 5 "${VIBE_CODING_CHOICES[@]}"; then
    VIBE_CODING_CHOICES=(1 2 3 4)
  fi
}

# Personal AI agents: always-on assistants reached from chat apps, a web UI or a
# desktop app. Directory of alternatives: agent-orchestrators.com ("Personal
# assistants"). Each can run here, run elsewhere with this machine as a client,
# or run here as a server for your other devices.
PERSONAL_AGENT_CHOICES=()
PERSONAL_AGENT_MODE=""   # local, client or server; empty when none were picked

# Marked when any part of an agent is here, whichever mode installed it: the
# agent itself, or only its client (Hermes Desktop, OpenClaw.app, zerocode).
# cask: and formula: probes find nothing on a machine without Homebrew.
menu_personal_agents() {
  echo "Personal AI agents (always-on assistants you reach from chat apps, a web UI or a desktop app):"
  echo "More options: https://agent-orchestrators.com/categories/personal-assistants/"
  menu_item "1. Hermes Agent (Nous Research; memory and skills it writes itself; Python)" "cmd:hermes|formula:hermes-agent|cask:hermes-desktop"
  menu_item "2. OpenClaw (WhatsApp, Telegram, Signal, Slack and 20+ more channels; companion apps; Node)" "cmd:openclaw|npm:openclaw|cask:openclaw"
  menu_item "3. ZeroClaw (one small Rust binary; dashboard and terminal client)" "cmd:zeroclaw|cmd:zerocode|formula:zeroclaw"
  echo "4. None (Default)"
}

ask_personal_agents() {
  menu_personal_agents
  echo -n "Enter your choice (1-4)(Default: 4) (multiple choices separated by commas): "
  read personal_agent_choice
  PERSONAL_AGENT_CHOICES=($(parse_choices "${personal_agent_choice:-4}" 4))
  if has_choice 4 "${PERSONAL_AGENT_CHOICES[@]}"; then
    PERSONAL_AGENT_MODE=""
    return 0
  fi
  echo ""
  echo "Where should they run?"
  echo "1. Here, for you: this machine runs the agent (Default)"
  echo "2. On a server you already run: this machine only connects to it (client apps, no local agent)"
  echo "3. Here, as a server: an always-on service your other devices reach over your tailnet"
  echo -n "Enter your choice (1-3)(Default: 1): "
  read personal_agent_mode
  case "$(echo "${personal_agent_mode:-1}" | xargs)" in
    2) PERSONAL_AGENT_MODE="client" ;;
    3) PERSONAL_AGENT_MODE="server" ;;
    *) PERSONAL_AGENT_MODE="local" ;;
  esac
}

# The next steps for one agent in the chosen mode. Both OSes install with their
# own package sources; what to do afterwards is the same.
# Usage: personal_agent_next_steps hermes|openclaw|zeroclaw
personal_agent_next_steps() {
  # SETUP_OS is set by the calling script (Darwin or Linux), not read from uname,
  # so the Linux flow's dry run on a Mac prints the Linux steps
  local agent="$1" os="${SETUP_OS:-$(uname -s)}"
  case "$agent:$PERSONAL_AGENT_MODE" in
    hermes:local)
      note_next_step "Hermes: run 'hermes setup' (providers), then 'hermes-setup --apply' (computer use, Kanban, approvals, skill)" ;;
    hermes:client)
      if [[ "$os" == Darwin ]]; then
        note_next_step "Hermes (client): open Hermes Desktop, add a connection to your server's URL (served on your tailnet, e.g. https://<server>.<tailnet>.ts.net) and sign in; nothing runs on this Mac"
      else
        note_next_step "Hermes (client): open your server's Webapp URL (e.g. https://<server>.<tailnet>.ts.net) in a browser and sign in; Hermes Desktop is macOS only and nothing runs here"
      fi ;;
    hermes:server)
      note_next_step "Hermes (server): 'hermes setup', then 'hermes dashboard password' (the Webapp sign-in), 'hermes config set webapp.enabled true' and 'hermes gateway install' (a systemd/launchd service). Keep it on 127.0.0.1 and publish it to your tailnet only: 'tailscale serve --bg --https=443 http://127.0.0.1:<webapp port from hermes config get webapp>'; never Funnel. Clients use Hermes Desktop or a browser" ;;
    openclaw:local)
      note_next_step "OpenClaw: run 'openclaw onboard --install-daemon' (models, workspace, gateway service), then 'openclaw dashboard'. Tools run on this machine unless you set up sandboxing: https://docs.openclaw.ai/gateway/sandboxing" ;;
    openclaw:client)
      if [[ "$os" == Darwin ]]; then
        note_next_step "OpenClaw (client): in OpenClaw.app choose Settings > Connection > Remote and point it at your gateway (its Tailscale Serve URL, or 'ssh -N -L 18789:127.0.0.1:18789 <server>'); see https://docs.openclaw.ai/gateway/remote"
      else
        note_next_step "OpenClaw (client): open the gateway's Control UI at its Tailscale Serve URL, or install the CLI and set gateway.mode remote (https://docs.openclaw.ai/gateway/remote)"
      fi ;;
    openclaw:server)
      note_next_step "OpenClaw (server): 'openclaw onboard --install-daemon' (a systemd user service or LaunchAgent). Keep gateway.bind loopback with gateway.auth.mode token, publish the Control UI with Tailscale Serve, and never port-forward it: https://docs.openclaw.ai/gateway/security/exposure-runbook"
      [[ "$os" == Linux ]] && note_next_step "OpenClaw (server): 'sudo loginctl enable-linger $USER' so its user service keeps running while you're logged out" ;;
    zeroclaw:local)
      note_next_step "ZeroClaw: run 'zeroclaw quickstart' (provider and config), then 'zeroclaw daemon'; the dashboard is http://127.0.0.1:42617" ;;
    zeroclaw:client)
      note_next_step "ZeroClaw (client): pair with the server (POST /pair on its gateway with the code from its log), export ZEROCLAW_AUTH_TOKEN, then 'zerocode --connect wss://<server>:9781'" ;;
    zeroclaw:server)
      note_next_step "ZeroClaw (server): 'zeroclaw quickstart', then 'zeroclaw service install && zeroclaw service start'. Remote clients use WSS on port 9781, which binds 0.0.0.0 once [wss] is enabled: allow it only on your tailnet interface (e.g. 'sudo ufw allow in on tailscale0 to any port 9781')" ;;
  esac
}

# Said once when any personal agent is installed or used
personal_agent_policy_note() {
  note_next_step "Personal agents run tools with your model keys and accounts. Pick providers your projects allow ('ai-policy scan' in a repo); the ai-policy hook covers Claude Code, orca-lanes and OpenCode, not these agents"
}

# OpenClaw (github.com/openclaw/openclaw): the gateway is the npm package; the
# macOS app is a companion that needs it for a local gateway, not for a remote
# one. Releases ship almost daily, so the pin is one that has aged a week, and
# npm --before caps its dependency tree at the same date. Bump both together.
OPENCLAW_VERSION="2026.11.6"
OPENCLAW_BEFORE="2026-11-20T00:00:00Z"

# Orca (github.com/happycatlabs/orca, npm "orcastrator"): dispatches Codex,
# Claude or Cursor work as observable "lanes" for an orchestrator. Pinned: the
# project is young (one maintainer); bump after reading its changelog. Checked
# by npm package, not by `orca` on PATH: on Linux that is the GNOME screen reader.
ORCA_VERSION="0.2.25"
# 0.2.25 was published 2026-07-13; nothing in its dependency tree may be newer
ORCA_BEFORE="2026-07-15T00:00:00Z"
# Usage: install_orca [npm prefix]  (a prefix avoids sudo for apt's npm)
install_orca() {
  local prefix="$1"
  local -a npm_prefix=()
  [[ -n "$prefix" ]] && npm_prefix=(--prefix "$prefix")
  if ! command -v npm &>/dev/null; then
    is_dry_run || { note_problem "Orca: npm not found (install Node.js first)"; return 1; }
  fi
  if command -v npm &>/dev/null && npm ls -g "${npm_prefix[@]}" orcastrator &>/dev/null; then
    echo "Orca is already installed."
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] npm install -g ${npm_prefix[*]} --ignore-scripts --before $ORCA_BEFORE orcastrator@$ORCA_VERSION"
    return 0
  fi
  echo "Installing Orca $ORCA_VERSION..."
  # --ignore-scripts: it has none today; a later release can't add one silently
  npm install -g "${npm_prefix[@]}" --ignore-scripts --no-fund --no-audit --before "$ORCA_BEFORE" "orcastrator@$ORCA_VERSION" ||
    { note_problem "Orca: npm install of orcastrator@$ORCA_VERSION failed"; return 1; }
  note_next_step "Orca: run 'orca agents' to see which of Codex/Claude/Cursor it can drive"
}

# Paperclip (github.com/paperclipai/paperclip, npm "paperclipai"): a local control
# plane (web UI on 127.0.0.1:3100, embedded PostgreSQL) that runs teams of Claude
# Code, Codex, Cursor, OpenCode or Hermes agents with goals and budgets. Pinned,
# and its ~440 dependencies are capped with npm --before, so a version published
# after PAPERCLIP_BEFORE can't slip in. Install scripts are skipped; the one it
# needs, embedded PostgreSQL's (it only recreates the library symlinks listed in
# its own JSON file; without them postgres can't load libzstd), is run by hand.
# The skipped ones fetch Copilot/OpenCode harness binaries. Bump both values
# together after reading the release notes.
PAPERCLIP_VERSION="2026.1202.0"
PAPERCLIP_BEFORE="2026-12-04T00:00:00Z"
# Usage: install_paperclip [npm prefix]
install_paperclip() {
  local prefix="$1" root pkg major minor hydrated=0
  local -a npm_prefix=()
  [[ -n "$prefix" ]] && npm_prefix=(--prefix "$prefix")
  if is_dry_run; then
    echo "  [dry-run] npm install -g ${npm_prefix[*]} --ignore-scripts --before $PAPERCLIP_BEFORE paperclipai@$PAPERCLIP_VERSION, then embedded PostgreSQL's symlink step"
    return 0
  fi
  command -v npm &>/dev/null || { note_problem "Paperclip: npm not found (install Node.js first)"; return 1; }
  IFS=. read -r major minor _ < <(node -v 2>/dev/null | tr -d v)
  if (( ${major:-0} < 24 || (${major:-0} == 24 && ${minor:-0} < 11) )); then
    note_next_step "Paperclip: needs Node.js 24.11+ (found $(node -v 2>/dev/null || echo none)); install a newer Node, then re-run this setup"
    return 1
  fi
  if npm ls -g "${npm_prefix[@]}" "paperclipai@$PAPERCLIP_VERSION" &>/dev/null; then
    echo "Paperclip $PAPERCLIP_VERSION is already installed."
    return 0
  fi
  echo "Installing Paperclip $PAPERCLIP_VERSION..."
  npm install -g "${npm_prefix[@]}" --ignore-scripts --no-fund --no-audit --before "$PAPERCLIP_BEFORE" \
    "paperclipai@$PAPERCLIP_VERSION" ||
    { note_problem "Paperclip: npm install of paperclipai@$PAPERCLIP_VERSION failed"; return 1; }
  root="$(npm root -g "${npm_prefix[@]}")/paperclipai"
  while IFS= read -r pkg; do
    (cd "$pkg" && node scripts/hydrate-symlinks.js) && hydrated=1
  done < <(find "$root" -type d -path '*/@embedded-postgres/*' -prune -exec test -f '{}/scripts/hydrate-symlinks.js' \; -print 2>/dev/null)
  [[ $hydrated -eq 1 ]] ||
    note_problem "Paperclip: embedded PostgreSQL's symlink step not found; 'paperclipai onboard' may fail to start its database"
  note_next_step "Paperclip: run 'paperclipai onboard --yes', then open http://127.0.0.1:3100 (keep it on loopback; never publish port 3100). Telemetry is on unless DO_NOT_TRACK=1. Back up ~/.paperclip/instances/default/secrets/master.key"
}

# Cline CLI (github.com/cline/cline, npm "cline"): Cline's coding agent as a
# terminal UI and headless runner. npm is its official route; the Homebrew
# formula was deprecated on 2026-05-18 and stops at 3.0.3. The package is a Node
# launcher plus a prebuilt binary per platform (optional dependencies), so the
# Node version doesn't matter. Its postinstall only caches that binary for a
# faster start (the launcher finds it without the cache), so scripts are skipped,
# and dependencies are capped with --before. 3.0.75 stopped reading .env from the
# launch directory, removed the CLINE_CAPTURE_* request dumps and patched undici.
# It updates itself in the background, bypassing npm's minimum release age:
# .zshrc exports CLINE_NO_AUTO_UPDATE=1 and the next step says to turn
# "Auto update" off in `cline config` for launches outside a shell.
CLINE_VERSION="3.0.75"
CLINE_BEFORE="2026-11-22T00:00:00Z"
# Usage: install_cline [npm prefix]  (a prefix avoids sudo for apt's npm)
install_cline() {
  local prefix="$1"
  local -a npm_prefix=()
  [[ -n "$prefix" ]] && npm_prefix=(--prefix "$prefix")
  if command -v cline &>/dev/null; then
    echo "Cline CLI is already installed ($(command -v cline))."
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] npm install -g ${npm_prefix[*]} --ignore-scripts --before $CLINE_BEFORE cline@$CLINE_VERSION"
    return 0
  fi
  command -v npm &>/dev/null || { note_problem "Cline CLI: npm not found (install Node.js first)"; return 1; }
  echo "Installing Cline CLI $CLINE_VERSION..."
  npm install -g "${npm_prefix[@]}" --ignore-scripts --no-fund --no-audit --before "$CLINE_BEFORE" \
    "cline@$CLINE_VERSION" ||
    { note_problem "Cline CLI: npm install of cline@$CLINE_VERSION failed"; return 1; }
  note_next_step "Cline CLI: run 'cline auth <provider>' (or 'cline' and pick one), then in 'cline config' turn Auto update off. One-shot runs ('cline \"prompt\"') auto-approve every tool; pass --act to keep approvals. Pick a model the project's ai-policy allows: the ai-policy hook doesn't cover Cline"
}

# Symlink src to dst unless something is already there. Never overwrites, and
# never links to a source that doesn't exist (a dangling link looks installed).
link_if_missing() {
  local src="$1" dst="$2"
  if [[ ! -e "$src" ]]; then
    note_problem "link $dst: source $src is missing; not linked"
    return 1
  fi
  if [[ -e "$dst" || -L "$dst" ]]; then
    echo "  kept existing $dst"
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] Would link $dst -> $src"
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  ln -s "$src" "$dst" && echo "  linked $dst"
}

# Link the private agent-config rules and skills when a checkout exists. Runs before
# vibe-coding's links, so for a name both repos have the private version wins.
link_agent_config() {
  local f
  if [[ ! -d "$AGENT_CONFIG_DIR/.git" ]]; then
    note_next_step "Private rules and skills: if you have access, clone sac/agent-config to $AGENT_CONFIG_DIR and rerun; vibe-coding's public versions are linked meanwhile"
    return 0
  fi
  echo "Linking private rules and skills from $AGENT_CONFIG_DIR..."
  if is_dry_run; then
    echo "  [dry-run] Would update $AGENT_CONFIG_DIR (git pull --ff-only)"
  elif ! git_batch -C "$AGENT_CONFIG_DIR" pull --ff-only --quiet 2>/dev/null; then
    note_problem "agent-config: could not fast-forward $AGENT_CONFIG_DIR; used it as is"
  fi
  for f in "$AGENT_CONFIG_DIR"/rules/*.md; do
    [[ -e "$f" ]] && link_if_missing "$f" "$HOME/.claude/rules/$(basename "$f")"
  done
  for f in "$AGENT_CONFIG_DIR"/skills/*/; do
    [[ -f "$f/SKILL.md" ]] && link_if_missing "${f%/}" "$HOME/.claude/skills/$(basename "$f")"
  done
}

# Run vibe-coding's own installer for one tool (claude, codex or vibe), so skills added
# to its skills/catalog.json get installed too. It links only what is missing (NEW/OK/SKIP)
# and runs after the links above, so the private and already-linked copies win. For claude
# it also registers its safety hook in ~/.claude/settings.json (backing that file up first).
run_vibe_coding_installer() {
  local tool="$1" installer="$VIBE_CODING_DIR/scripts/install.py" mode="--apply"
  if [[ ! -f "$installer" ]]; then
    echo "  skipped the vibe-coding catalog installer: $installer not found (older checkout)"
    return 0
  fi
  if ! command -v python3 &>/dev/null; then
    echo "  skipped the vibe-coding catalog installer: python3 not found"
    note_problem "vibe-coding: python3 not found; run: python3 -I $installer $tool --apply"
    return 0
  fi
  is_dry_run && mode="--dry-run"
  echo "  vibe-coding catalog installer ($tool $mode):"
  python3 -I "$installer" "$tool" "$mode" 2>&1 | sed 's/^/    /'
  if [[ ${PIPESTATUS[0]} -ne 0 ]]; then
    note_problem "vibe-coding: catalog installer for $tool failed; run: python3 -I $installer $tool --dry-run"
  fi
}

# Clone or update vibe-coding and link the chosen parts in
install_vibe_coding() {
  if has_choice 6 "${VIBE_CODING_CHOICES[@]}"; then
    echo "No vibe-coding setup selected. Skipping."
    return
  fi
  echo "Setting up shared AI coding config from vibe-coding..."
  if [[ -d "$VIBE_CODING_DIR/.git" ]]; then
    # A failed fast-forward (local changes, diverged, no upstream) keeps the
    # checkout as is
    if is_dry_run; then
      echo "  [dry-run] Would update $VIBE_CODING_DIR (git pull --ff-only)"
    elif ! git_batch -C "$VIBE_CODING_DIR" pull --ff-only --quiet 2>/dev/null; then
      note_problem "vibe-coding: could not fast-forward $VIBE_CODING_DIR; used it as is"
    fi
  elif is_dry_run; then
    echo "  [dry-run] Would clone $VIBE_CODING_URL to $VIBE_CODING_DIR"
    return 0
  elif ! git_batch clone --quiet "$VIBE_CODING_URL" "$VIBE_CODING_DIR"; then
    note_problem "vibe-coding: clone of $VIBE_CODING_URL failed"
    return 1
  fi

  local repo="$VIBE_CODING_DIR" f name
  for choice in "${VIBE_CODING_CHOICES[@]}"; do
    case $choice in
      1)
        link_agent_config
        for f in "$repo"/rules/*.md; do
          [[ -e "$f" ]] && link_if_missing "$f" "$HOME/.claude/rules/$(basename "$f")"
        done
        link_if_missing "$repo/skills/looper" "$HOME/.claude/skills/looper"
        # Single-file skills: Claude Code wants <name>/SKILL.md
        link_if_missing "$repo/orchestrator/vibe-orchestrator-skill.md" "$HOME/.claude/skills/vibe-orchestrator/SKILL.md"
        link_if_missing "$repo/orchestrator/cloud-escalator-skill.md" "$HOME/.claude/skills/cloud-escalator/SKILL.md"
        run_vibe_coding_installer claude
        ;;
      2)
        # The dotfiles ship their own copy in shared/bin
        if command -v claude-switch &>/dev/null; then
          echo "  kept existing $(command -v claude-switch)"
        else
          link_if_missing "$repo/claude-selfhosted/claude-switch.sh" "$HOME/.local/bin/claude-switch"
        fi
        ;;
      3)
        for f in "$repo"/vibe-config/skills/*/; do
          [[ -d "$f" ]] || continue
          name=$(basename "$f")
          link_if_missing "${f%/}" "$HOME/.vibe/skills/$name"
        done
        for f in "$repo"/vibe-config/agents/*.toml; do
          [[ -e "$f" ]] && link_if_missing "$f" "$HOME/.vibe/agents/$(basename "$f")"
        done
        run_vibe_coding_installer vibe
        ;;
      4)
        # A copy, not a link: it is a template to edit
        if [[ -e "$HOME/.config/opencode/opencode.json" ]]; then
          echo "  kept existing $HOME/.config/opencode/opencode.json"
        elif is_dry_run; then
          echo "  [dry-run] Would copy the OpenCode template to ~/.config/opencode/opencode.json"
        else
          if mkdir -p "$HOME/.config/opencode" &&
             cp "$repo/opencode-config/opencode.json" "$HOME/.config/opencode/opencode.json"; then
            note_next_step "OpenCode: review ~/.config/opencode/opencode.json, then run 'opencode auth login'"
          else
            note_problem "OpenCode: could not copy the config template to ~/.config/opencode/opencode.json"
          fi
        fi
        ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

SETUP_SECRETS="n"

# `secret init` has run here: it records the key's backend and writes the store's .sops.yaml
secrets_ready() {
  [[ -f "$HOME/.config/sops/age/backend" && -f "${SECRETS_DIR:-$HOME/Git/secrets}/.sops.yaml" ]]
}

# Asked up front with the other questions; not asked when it is already set up
ask_secrets() {
  if secrets_ready; then
    echo "Encrypted secrets (secret: sops + age) are already set up on this device. Nothing to ask."
    SETUP_SECRETS="n"
    return 0
  fi
  echo "Encrypted secrets (secret: sops + age): API keys and .env values stay encrypted in"
  echo "${SECRETS_DIR:-$HOME/Git/secrets} and are decrypted only into the command that needs them."
  echo "This creates this device's key (in the Keychain / Secret Service) and the store."
  echo -n "Set it up now? (y/n)(Default: y): "
  read SETUP_SECRETS
  SETUP_SECRETS=${SETUP_SECRETS:-y}
}

setup_secrets() {
  is_yes "$SETUP_SECRETS" || return 0
  echo "Setting up encrypted secrets..."
  if is_dry_run; then
    echo "  [dry-run] Would run: $REPO_ROOT/shared/bin/secret init"
    return 0
  fi
  if "$REPO_ROOT/shared/bin/secret" init; then
    note_next_step "Secrets: keep ${SECRETS_DIR:-~/Git/secrets} in a PRIVATE repo or Syncthing folder; add other devices with secret add-device; move plaintext keys in with secret import (harden.sh lists them)"
  else
    note_problem "Encrypted secrets not set up; run: secret init"
  fi
}

# Copy a shared config into place only when the user has none. Never overwrites.
install_config_if_missing() {
  local src="$1" dst="$2" mode="$3"
  if [[ -e "$dst" || -L "$dst" ]]; then
    echo "  kept existing ${dst/#$HOME/~}"
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] Would copy ${src/#$REPO_ROOT/dotfiles} to ${dst/#$HOME/~}"
    return 0
  fi
  mkdir -p "$(dirname "$dst")"
  cp "$src" "$dst" && chmod "$mode" "$dst" && echo "  installed ${dst/#$HOME/~}"
}

# SSH client, git and tmux defaults from shared/ (ssh-doctor checks the result)
setup_shell_tools() {
  echo "Setting up SSH, git and tmux defaults..."
  if ! is_dry_run; then
    # ControlPath sockets and per-host files; ssh refuses group/world-writable dirs
    mkdir -p "$HOME/.ssh/sockets" "$HOME/.ssh/config.d"
    chmod 700 "$HOME/.ssh" "$HOME/.ssh/sockets" "$HOME/.ssh/config.d"
  fi
  install_config_if_missing "$REPO_ROOT/shared/ssh/config.template" "$HOME/.ssh/config" 600
  install_config_if_missing "$REPO_ROOT/shared/tmux/.tmux.conf" "$HOME/.tmux.conf" 644

  # Shared git settings (git wip, git inventory, per-forge identity), appended
  # last so its includeIf identities win over the [user] defaults
  if git config --global --get-all include.path 2>/dev/null | grep -qF "shared/.gitconfig"; then
    echo "  kept existing git include of shared/.gitconfig"
  elif is_dry_run; then
    echo "  [dry-run] Would add include.path $REPO_ROOT/shared/.gitconfig to ~/.gitconfig"
  else
    git config --global --add include.path "$REPO_ROOT/shared/.gitconfig" &&
      echo "  git now includes $REPO_ROOT/shared/.gitconfig"
  fi
  note_next_step "SSH: check your setup with ssh-doctor; sign commits with git_sign_setup"
}

# Write the community bookmarks as a standard bookmarks file that every browser
# can import. Writing browser databases directly is unsafe while the browser
# runs, and adding them again on every re-run creates duplicates.
write_bookmarks_file() {
  local bookmarks_file="$HOME/Downloads/irregularchat-bookmarks.html"
  if is_dry_run; then
    echo "[dry-run] Would write IrregularChat bookmarks to $bookmarks_file"
    return 0
  fi
  mkdir -p "$HOME/Downloads"
  cat > "$bookmarks_file" <<'HTML'
<!DOCTYPE NETSCAPE-Bookmark-file-1>
<META HTTP-EQUIV="Content-Type" CONTENT="text/html; charset=UTF-8">
<TITLE>Bookmarks</TITLE>
<H1>Bookmarks</H1>
<DL><p>
  <DT><H3>IrregularChat</H3>
  <DL><p>
    <DT><A HREF="https://forum.irregularchat.com">Irregular Forum</A>
    <DT><A HREF="https://irregularpedia.org">Irregularpedia</A>
    <DT><A HREF="https://matrix.irregularchat.com">Irregular Matrix</A>
    <DT><A HREF="https://videos.irregularchat.com">Irregular Videos</A>
  </DL><p>
</DL><p>
HTML
  echo "Wrote IrregularChat bookmarks to $bookmarks_file"
  echo "  Import it once per browser:"
  echo "  Safari: File > Import From > Bookmarks HTML File"
  echo "  Firefox: Bookmarks > Manage Bookmarks > Import and Backup > Import Bookmarks from HTML"
  echo "  Chrome/Brave/Edge: Bookmarks > Import Bookmarks and Settings > Bookmarks HTML File"
}

print_summary() {
  echo "======================================"
  if [[ ${#PROBLEMS[@]} -eq 0 ]]; then
    echo "✅ Initial install complete, no problems."
  else
    echo "Initial install complete with ${#PROBLEMS[@]} item(s) needing attention:"
    for problem in "${PROBLEMS[@]}"; do
      echo "  - $problem"
    done
  fi
  if [[ ${#NEXT_STEPS[@]} -gt 0 ]]; then
    echo ""
    echo "Next steps for you:"
    for step in "${NEXT_STEPS[@]}"; do
      echo "  - $step"
    done
  fi
  echo "======================================"
}
