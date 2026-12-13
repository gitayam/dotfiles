#!/bin/bash
# Initial macOS setup: Homebrew packages, apps, bookmarks, system settings,
# then the zsh dotfile sync. Safe to re-run: installed packages are skipped.
#
# Every question is asked up front, then the password once; after that the run
# is unattended. The exceptions are the screen lock delay and FileVault, which
# need the login password and run last, only if the user chose them.
#
# Runs on the stock /bin/bash (3.2), so no associative arrays.
# DRY_RUN=1 asks the questions, prints the brew commands instead of running
# them, and skips sudo, system settings and the dotfile sync.
# --installed prints every menu with what is already on this Mac marked, asks
# nothing and changes nothing. Every list defaults to None.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SETUP_OS=Darwin
# Shared with linux/initial_linux_setup.sh: prompts, summary, vibe-coding, bookmarks
source "$REPO_ROOT/shared/setup/common.sh"
ARCH=$(uname -m)

# Global variables to store user preferences
EDITOR_NONE=13
EDITOR_CHOICES=()
TERMINAL_CHOICES=()
AI_CHOICES=()
CLOUD_CHOICES=()
PROTON_CHOICES=()
INSTALL_MULLVAD=""
MICROSOFT_CHOICES=()
DFP_CHOICES=()
CASK_QUEUE=()
APPLY_SETTINGS=""
DISABLE_REMOTE=""
ENABLE_FILEVAULT="n"
SET_SCREEN_LOCK="n"
SYNC_ANSWER=""

# Homebrew 7 asks "Do you want to proceed?" before every install. Older
# versions ignore this variable.
export HOMEBREW_NO_ASK=1
export HOMEBREW_NO_ENV_HINTS=1

# Installed on every run, without a question
TERMINAL_APPS=("coreutils" "diceware" "git" "gh" "jq" "tree" "python" "ansible" "docker" "kubectl" "gnupg" "age" "magic-wormhole" "wireguard-tools" "ocrmypdf" "pandoc" "tesseract" "clamav" "ghostscript" "imagemagick" "tmux" "mosh" "sops" "autossh" "uv" "glab" "gitleaks")
# qBittorrent's cask was disabled on 2026-09-01 (fails Gatekeeper); Transmission replaces it.
# Warp moved to the terminals question.
BASE_CASKS=("element" "firefox" "obsidian" "transmission" "simplex" "tailscale-app" "signal" "docker-desktop")

# The app bundle each cask puts in /Applications (checked against `brew info
# --cask --json=v2` on 2026-12-02). The menus use it to spot an app installed
# outside Homebrew without a brew call per line, and install_cask uses it for
# pkg-based casks, whose bundle Homebrew does not list. Add a line with a cask.
cask_app() {
  case "$1" in
    visual-studio-code) echo "Visual Studio Code.app" ;;
    # Homebrew renamed the cursor cask to grok-build-app; `cursor` still installs it
    cursor|grok-build-app) echo "Grok Build.app" ;;
    devin-desktop) echo "Devin.app" ;;
    deepseek-harness) echo "DeepSeek Harness.app" ;;
    chatgpt) echo "ChatGPT.app" ;;
    claude) echo "Claude.app" ;;
    lm-studio) echo "LM Studio.app" ;;
    ollama-app) echo "Ollama.app" ;;
    perplexity) echo "Perplexity.app" ;;
    google-drive) echo "Google Drive.app" ;;
    dropbox) echo "Dropbox.app" ;;
    megasync) echo "MEGAsync.app" ;;
    onedrive) echo "OneDrive.app" ;;
    box-drive) echo "Box.app" ;;
    sync) echo "Sync.app" ;;
    protonvpn) echo "ProtonVPN.app" ;;
    proton-mail) echo "Proton Mail.app" ;;
    proton-pass) echo "Proton Pass.app" ;;
    proton-drive) echo "Proton Drive.app" ;;
    proton-mail-bridge) echo "Proton Mail Bridge.app" ;;
    proton-meet) echo "Proton Meet.app" ;;
    lumo) echo "Lumo.app" ;;
    mullvad-vpn) echo "Mullvad VPN.app" ;;
    mullvad-browser) echo "Mullvad Browser.app" ;;
    keepassxc) echo "KeePassXC.app" ;;
    bitwarden) echo "Bitwarden.app" ;;
    1password) echo "1Password.app" ;;
    cryptomator) echo "Cryptomator.app" ;;
    veracrypt-fuse-t) echo "VeraCrypt.app" ;;
    yubico-authenticator) echo "Yubico Authenticator.app" ;;
    lulu) echo "LuLu.app" ;;
    oversight) echo "OverSight.app" ;;
    tor-browser) echo "Tor Browser.app" ;;
    microsoft-word) echo "Microsoft Word.app" ;;
    microsoft-excel) echo "Microsoft Excel.app" ;;
    microsoft-powerpoint) echo "Microsoft PowerPoint.app" ;;
    microsoft-outlook) echo "Microsoft Outlook.app" ;;
    microsoft-teams) echo "Microsoft Teams.app" ;;
    microsoft-onenote) echo "Microsoft OneNote.app" ;;
    element) echo "Element.app" ;;
    firefox) echo "Firefox.app" ;;
    obsidian) echo "Obsidian.app" ;;
    transmission) echo "Transmission.app" ;;
    simplex) echo "SimpleX.app" ;;
    tailscale-app) echo "Tailscale.app" ;;
    signal) echo "Signal.app" ;;
    docker-desktop) echo "Docker.app" ;;
    warp) echo "Warp.app" ;;
    wave) echo "Wave.app" ;;
    ghostty) echo "Ghostty.app" ;;
    iterm2) echo "iTerm.app" ;;
    kitty) echo "kitty.app" ;;
    cmux) echo "cmux.app" ;;
    hermes-desktop) echo "Hermes.app" ;;
    openclaw) echo "OpenClaw.app" ;;
  esac
}

run_brew() {
  if [[ "${DRY_RUN:-0}" == "1" ]]; then
    echo "  [dry-run] brew $*"
    return 0
  fi
  brew "$@"
}

# Install a Homebrew formula unless Homebrew already has it.
install_formula() {
  local formula="$1"
  if brew list --formula "$formula" &>/dev/null; then
    echo "$formula is already installed."
    return 0
  fi
  echo "Installing $formula..."
  run_brew install "$formula" || note_problem "formula $formula: brew install failed (see output above)"
}

# Install a Homebrew cask. Skips it when Homebrew installed it already, when its
# app bundle is already in /Applications (installed outside Homebrew), or when
# Homebrew has disabled the cask.
# Usage: install_cask <token> ["Extra App Name.app"]
# The app name is for pkg-based casks, whose app bundle Homebrew does not list;
# without one, cask_app's name for the token is used.
install_cask() {
  local token="$1" extra_app="$2" info status reason replacement app
  [[ -n "$extra_app" ]] || extra_app=$(cask_app "$token")

  # A dry run on a Mac without Homebrew still shows what would be installed
  if is_dry_run && ! command -v brew &>/dev/null; then
    echo "  [dry-run] brew install --cask $token"
    return 0
  fi

  if brew list --cask "$token" &>/dev/null; then
    echo "$token is already installed."
    return 0
  fi

  # status|reason|replacement|app bundle path (empty for pkg casks). Not tabs:
  # read collapses consecutive whitespace separators, which shifts empty fields.
  info=$(brew info --cask --json=v2 "$token" 2>/dev/null | python3 -c '
import json, sys
c = json.load(sys.stdin)["casks"][0]
apps = [a["target"] for a in c["artifacts"] if "app" in a and "target" in a]
if not apps:
    apps = ["/Applications/" + a["app"][0] for a in c["artifacts"] if "app" in a]
status = "disabled" if c.get("disabled") else "ok"
reason = c.get("disable_reason") or ""
if c.get("disable_date"):
    reason += " since " + c["disable_date"]
replacement = c.get("disable_replacement_cask") or c.get("disable_replacement_formula") or ""
print("|".join([status, reason, replacement, apps[0] if apps else ""]))
' 2>/dev/null)

  if [[ -z "$info" ]]; then
    echo "⚠️  $token: no such Homebrew cask. Skipping."
    note_problem "cask $token: not found in Homebrew"
    return 1
  fi
  IFS='|' read -r status reason replacement app <<< "$info"

  for candidate in "$app" "${extra_app:+/Applications/$extra_app}"; do
    if [[ -n "$candidate" && -d "$candidate" ]]; then
      echo "$token is already installed ($(basename "$candidate"), not managed by Homebrew)."
      return 0
    fi
  done

  if [[ "$status" == "disabled" ]]; then
    echo "⚠️  $token: Homebrew has disabled this cask ($reason). Skipping."
    note_problem "cask $token: disabled by Homebrew ($reason)${replacement:+; replacement: $replacement}"
    return 1
  fi

  # Queued, then installed in one brew call by install_queued_casks
  has_choice "$token" "${CASK_QUEUE[@]}" && return 0
  echo "Queued $token for installation."
  CASK_QUEUE+=("$token")
}

# Homebrew 7 runs `sudo --reset-timestamp` once per brew command, so each
# separate `brew install --cask` of a pkg-based app asked for the password
# again. One brew call for every cask means one prompt (a Touch ID tap once
# enable_touchid_sudo has run).
install_queued_casks() {
  [[ ${#CASK_QUEUE[@]} -eq 0 ]] && return 0
  echo "Installing ${#CASK_QUEUE[@]} apps in one batch: ${CASK_QUEUE[*]}"
  run_brew install --cask "${CASK_QUEUE[@]}"
  is_dry_run && return 0
  # brew carries on past a failed cask; find out which ones didn't install
  local token
  for token in "${CASK_QUEUE[@]}"; do
    brew list --cask "$token" &>/dev/null ||
      note_problem "cask $token: brew install failed (see output above)"
  done
  CASK_QUEUE=()
}

# Touch ID for sudo, so the remaining password prompts are a fingerprint tap.
# harden.sh --touchid does it safely (sudo_local, survives updates).
enable_touchid_sudo() {
  if is_dry_run; then
    echo "[dry-run] Would run: $SCRIPT_DIR/harden.sh --touchid"
    return 0
  fi
  "$SCRIPT_DIR/harden.sh" --touchid || note_problem "Touch ID for sudo not enabled; run: $SCRIPT_DIR/harden.sh --touchid"
}

screen_lock_is_immediate() {
  sysadminctl -screenLock status 2>&1 | grep -qE 'immediate|delay is 0 seconds'
}

# Install a command-line agent unless the command is already on PATH. Their
# native installers (claude, hermes) put them in ~/.local/bin, outside Homebrew.
# Usage: install_cli <command> <brew name> --cask|--formula
install_cli() {
  local cmd="$1" name="$2" kind="$3"
  if command -v "$cmd" &>/dev/null; then
    echo "$cmd is already installed ($(command -v "$cmd"))."
  elif [[ "$kind" == "--cask" ]]; then
    install_cask "$name"
  else
    install_formula "$name"
  fi
}

# The menus. Each only prints, so --installed can show them without the questions.
menu_editors() {
  echo "Which code editors and coding agents would you like to install?"
  menu_item "1. Visual Studio Code" "cask:visual-studio-code"
  menu_item "2. Cursor" "cask:cursor|cask:grok-build-app|app:Cursor.app"
  menu_item "3. Devin Desktop (formerly Windsurf)" "cask:devin-desktop"
  menu_item "4. Claude Code (CLI)" "cmd:claude|cask:claude-code"
  menu_item "5. Codex (OpenAI, CLI)" "cmd:codex|cask:codex"
  menu_item "6. OpenCode (CLI)" "cmd:opencode|formula:opencode"
  menu_item "7. DeepSeek Harness (desktop app, Apple Silicon only)" "cask:deepseek-harness"
  menu_item "8. Orca (runs Codex/Claude/Cursor as observable lanes for an orchestrator; npm)" "npm:orcastrator"
  menu_item "9. Paperclip (orchestrator: a local web UI that runs teams of agents with budgets; npm)" "npm:paperclipai"
  menu_item "10. Gas Town (orchestrator: gt runs many Claude Code/Codex agents in tmux; Homebrew)" "formula:gastown"
  menu_item "11. Cline (CLI; terminal UI and headless runs; npm, pinned)" "cmd:cline|npm:cline"
  menu_item "12. Google Antigravity CLI (agy; Homebrew)" "cmd:agy|cask:antigravity-cli|path:$HOME/.local/bin/agy"
  echo "$EDITOR_NONE. None (Default)"
  echo "   Hermes Agent, OpenClaw and ZeroClaw are in the personal agents question below."
}

# herdr is not a terminal app: it runs inside any of them and keeps agent panes
# alive in a background server (detach, reattach, over SSH too)
menu_terminals() {
  echo "Which terminals would you like to install?"
  menu_item "1. Warp" "cask:warp"
  menu_item "2. Ghostty" "cask:ghostty"
  menu_item "3. herdr (keeps coding-agent panes running across detaches and SSH drops; runs inside any terminal; CLI)" "cmd:herdr|formula:herdr"
  menu_item "4. Wave Terminal (with fuzzy Tab completion for zsh)" "cask:wave" "formula:fzf" "formula:fzf-tab" "formula:zsh-autosuggestions"
  menu_item "5. iTerm2 (native macOS; tmux integration, Python API)" "cask:iterm2"
  menu_item "6. kitty (GPU, splits and layouts, scriptable remote control)" "cask:kitty"
  menu_item "7. cmux (Ghostty-based; vertical tabs and notifications for coding agents; macOS 14+)" "cask:cmux"
  menu_item "8. Zellij (multiplexer: layouts and sessions that survive disconnects; runs inside any terminal; CLI)" "cmd:zellij|formula:zellij"
  echo "9. None (Default)"
  echo "   Why these and not others: docs/terminals.md"
}

menu_ai_apps() {
  echo "Which AI Apps would you like to install?"
  menu_item "1. ChatGPT" "cask:chatgpt"
  menu_item "2. Claude" "cask:claude"
  menu_item "3. LM Studio" "cask:lm-studio"
  menu_item "4. Ollama (local models)" "cmd:ollama|cask:ollama-app"
  menu_item "5. Perplexity" "cask:perplexity"
  echo "6. Qwen (no Homebrew cask; prints the download page)"
  echo "7. None (Default)"
}

menu_cloud_drives() {
  echo "Which cloud drive apps would you like to install?"
  echo "1. iCloud Drive (built-in)"
  menu_item "2. Google Drive" "cask:google-drive"
  menu_item "3. Dropbox" "cask:dropbox"
  menu_item "4. pCloud" "app:pCloud Drive.app"
  menu_item "5. MEGA" "cask:megasync"
  menu_item "6. OneDrive" "cask:onedrive"
  menu_item "7. Box" "cask:box-drive"
  menu_item "8. Sync.com" "cask:sync"
  menu_item "9. Syncthing" "formula:syncthing|app:Syncthing.app"
  echo "10. None (Default)"
}

# Proton Wallet and Docs have no Mac app (web and mobile only)
menu_proton() {
  echo "Which Proton apps would you like to install?"
  menu_item "1. Proton VPN" "cask:protonvpn|app:Proton VPN.app"
  menu_item "2. Proton Mail (includes Calendar)" "cask:proton-mail"
  menu_item "3. Proton Pass" "cask:proton-pass"
  menu_item "4. Proton Drive" "cask:proton-drive"
  menu_item "5. Proton Mail Bridge (paid plans; mail in Apple Mail, Thunderbird, Outlook)" "cask:proton-mail-bridge"
  menu_item "6. Proton Meet" "cask:proton-meet"
  menu_item "7. Proton Authenticator (Mac App Store; prints the link)" "app:Proton Authenticator.app"
  menu_item "8. Proton Lumo (cask)" "cask:lumo"
  echo "9. All of the above"
  echo "10. None (Default)"
  echo "   Proton Wallet and Docs have no Mac app: use wallet.proton.me, drive.proton.me"
}

# Digital Force Protection: picks from Irregularpedia's Quick DFP guide and
# Privacy Guides. GPG Suite is left out: its last release is 2023.
menu_dfp() {
  echo "Digital Force Protection (DFP): which security and privacy tools would you like?"
  echo "See https://irregularpedia.org/cybersecurity/prevention/quick-dfp"
  echo "  Password managers"
  menu_item "  1. KeePassXC (offline vault file)" "cask:keepassxc"
  menu_item "  2. Bitwarden (synced vault)" "cask:bitwarden"
  menu_item "  3. 1Password (synced vault, paid)" "cask:1password"
  echo "  Encryption"
  menu_item "  4. Cryptomator (encrypted vaults inside cloud drives)" "cask:cryptomator"
  menu_item "  5. VeraCrypt (encrypted volumes; uses FUSE-T, no kernel extension)" "cask:veracrypt-fuse-t"
  menu_item "  6. GnuPG with the macOS password prompt (pinentry-mac)" "formula:gnupg" "formula:pinentry-mac"
  echo "  Keys and 2FA"
  menu_item "  7. YubiKey tools (Yubico Authenticator, ykman)" "cask:yubico-authenticator" "formula:ykman"
  echo "  Network and monitoring (Objective-See)"
  menu_item "  8. LuLu outbound firewall" "cask:lulu"
  menu_item "  9. BlockBlock and OverSight (alerts on new launch items and mic/camera use)" "cask:blockblock|path:/Library/Objective-See/BlockBlock" "cask:oversight"
  echo "  Privacy"
  menu_item "  10. Metadata scrubbing and AES archives (exiftool, mat2, 7-Zip)" "formula:exiftool" "formula:mat2" "formula:sevenzip"
  menu_item "  11. Tor Browser" "cask:tor-browser"
  echo "  12. All of the above"
  echo "  13. None (Default)"
}

menu_microsoft() {
  echo "Which Microsoft apps would you like to install?"
  menu_item "1. Office (Word, Excel, PowerPoint)" "cask:microsoft-word" "cask:microsoft-excel" "cask:microsoft-powerpoint"
  menu_item "2. Outlook" "cask:microsoft-outlook"
  menu_item "3. Teams" "cask:microsoft-teams"
  menu_item "4. OneNote" "cask:microsoft-onenote"
  echo "5. None (Default)"
}

# --installed: every menu with its marks, and the two groups nobody is asked
# about. Reads only; nothing is installed or changed.
show_installed() {
  echo "What this setup offers. [installed] marks what is already on this Mac;"
  echo "an unmarked line is not installed. Nothing is installed or changed."
  echo ""
  echo "Installed on every run, without a question:"
  installed_summary "Command-line tools" "${TERMINAL_APPS[@]/#/formula:}"
  installed_summary "Apps" "${BASE_CASKS[@]/#/cask:}"
  local menu
  for menu in menu_editors menu_terminals menu_personal_agents menu_vibe_coding menu_ai_apps menu_cloud_drives menu_proton menu_dfp menu_microsoft; do
    echo ""
    "$menu"
  done
  echo ""
  menu_item "Mullvad apps (Mullvad VPN, Mullvad Browser)" "cask:mullvad-vpn" "cask:mullvad-browser"
  if secrets_ready; then
    echo "Encrypted secrets (secret: sops + age)  [installed]"
  else
    echo "Encrypted secrets (secret: sops + age)"
  fi
}

# Gather all user preferences at the beginning
gather_user_preferences() {
  echo "======================================"
  echo "Initial MacOS Setup - User Preferences"
  echo "======================================"
  echo ""
  print_menu_help
  echo ""

  # Code Editor and Coding Agent Selection
  menu_editors
  echo -n "Enter your choice (1-$EDITOR_NONE)(Default: $EDITOR_NONE) (multiple choices separated by commas): "
  read editor_choice
  EDITOR_CHOICES=($(parse_choices "${editor_choice:-$EDITOR_NONE}" "$EDITOR_NONE"))

  echo ""

  menu_terminals
  echo -n "Enter your choice (1-9)(Default: 9) (multiple choices separated by commas): "
  read terminal_choice
  TERMINAL_CHOICES=($(parse_choices "${terminal_choice:-9}" 9))

  echo ""

  ask_personal_agents

  echo ""

  ask_vibe_coding

  echo ""

  # AI Apps Selection
  menu_ai_apps
  echo -n "Enter your choice (1-7)(Default: 7) (multiple choices separated by commas): "
  read ai_choice
  AI_CHOICES=($(parse_choices "${ai_choice:-7}" 7))

  echo ""

  # Cloud Drive Selection
  menu_cloud_drives
  echo -n "Enter your choice (1-10)(Default: 10) (multiple choices separated by commas): "
  read cloud_choice
  CLOUD_CHOICES=($(parse_choices "${cloud_choice:-10}" 10))

  echo ""

  # Proton Apps Selection
  menu_proton
  echo -n "Enter your choice (1-10)(Default: 10) (multiple choices separated by commas): "
  read proton_choice
  PROTON_CHOICES=($(parse_choices "${proton_choice:-10}" 10))
  if has_choice 9 "${PROTON_CHOICES[@]}"; then
    PROTON_CHOICES=(1 2 3 4 5 6 7 8)
  fi

  echo ""

  installed_state "cask:mullvad-vpn" "cask:mullvad-browser"
  if [[ "$INSTALLED_STATE" == "all" ]]; then
    echo "Mullvad apps (Mullvad VPN, Mullvad Browser) are already installed. Nothing to ask."
    INSTALL_MULLVAD="n"
  else
    echo -n "Do you want to install Mullvad apps (MullvadVPN, Browser)? (y/n)(Default: n): "
    read INSTALL_MULLVAD
    INSTALL_MULLVAD=${INSTALL_MULLVAD:-n}
  fi

  echo ""

  menu_dfp
  echo -n "Enter your choice (1-13)(Default: 13) (multiple choices separated by commas): "
  read dfp_choice
  DFP_CHOICES=($(parse_choices "${dfp_choice:-13}" 13))
  if has_choice 12 "${DFP_CHOICES[@]}"; then
    DFP_CHOICES=(1 2 3 4 5 6 7 8 9 10 11)
  fi

  echo ""

  # Microsoft Apps Selection
  menu_microsoft
  echo -n "Enter your choice (1-5)(Default: 5) (multiple choices separated by commas): "
  read microsoft_choice
  MICROSOFT_CHOICES=($(parse_choices "${microsoft_choice:-5}" 5))

  echo ""

  # System settings
  echo -n "Do you want to apply recommended macOS system configurations? (y/n)(Default: y): "
  read APPLY_SETTINGS
  APPLY_SETTINGS=${APPLY_SETTINGS:-y}

  if is_yes "$APPLY_SETTINGS"; then
    echo ""
    echo "⚠️  Disabling remote login turns off SSH, Screen Sharing and Remote Management."
    echo "If you are connected remotely (SSH, VNC, etc.), you will lose connection!"
    echo "SSH over Tailscale stops too, unless you use Tailscale SSH (needs the open-source"
    echo "tailscaled, not the App Store app). Tailscale itself and Cloudflare Tunnel keep working."
    echo "Keeping it on hardens SSH instead: keys only and no root login, once you have"
    echo "~/.ssh/authorized_keys (passwords stay on until then, so you aren't locked out)."
    echo -n "Do you want to disable remote login services? (y/yes/n/no)(Default: n): "
    read DISABLE_REMOTE
    DISABLE_REMOTE=${DISABLE_REMOTE:-n}

    # macOS ignores the old com.apple.screensaver askForPassword defaults;
    # only sysadminctl changes the delay, and it needs the login password.
    if ! screen_lock_is_immediate; then
      echo ""
      echo "Your Mac waits before requiring a password after sleep or the screen saver."
      echo -n "Require it immediately? You'll type your password at the end of setup. (y/n)(Default: y): "
      read SET_SCREEN_LOCK
      SET_SCREEN_LOCK=${SET_SCREEN_LOCK:-y}
    fi

    if ! fdesetup status | grep -q "FileVault is On"; then
      echo ""
      echo "FileVault disk encryption is off. Turning it on needs you at the end of setup:"
      echo "you type your login password and must save the recovery key it shows."
      echo -n "Turn on FileVault at the end of setup? (y/n)(Default: y): "
      read ENABLE_FILEVAULT
      ENABLE_FILEVAULT=${ENABLE_FILEVAULT:-y}
    fi
  fi

  echo ""
  ask_secrets

  echo ""
  echo -n "Replace your shell config files (~/.zshrc, ~/.zsh_*) with this repo's versions? Backups are kept. (y/n)(Default: y): "
  read SYNC_ANSWER
  SYNC_ANSWER=${SYNC_ANSWER:-y}

  echo ""
  echo "======================================"
  echo "Preferences saved. Starting installation..."
  echo "======================================"
  echo ""
}

install_terminal_apps() {
  for app in "${TERMINAL_APPS[@]}"; do
    install_formula "$app"
  done
}

install_terminals() {
  if has_choice 9 "${TERMINAL_CHOICES[@]}"; then
    echo "No terminal selected. Skipping."
    return
  fi
  for choice in "${TERMINAL_CHOICES[@]}"; do
    case $choice in
      1) install_cask warp ;;
      2) install_cask ghostty ;;
      3)
        install_cli herdr herdr --formula
        note_next_step "herdr: run 'herdr' in a project folder; ctrl+b q detaches, 'herdr' reattaches (https://herdr.dev/docs/quick-start/)"
        ;;
      4)
        if install_cask wave Wave.app; then
          install_formula fzf
          install_formula fzf-tab
          install_formula zsh-autosuggestions
        fi
        ;;
      5) install_cask iterm2 ;;
      6) install_cask kitty ;;
      7) install_cask cmux ;;
      8) install_cli zellij zellij --formula ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

# OpenClaw's gateway from npm, pinned (see OPENCLAW_VERSION in common.sh). Its
# own postinstall sets up bundled plugins, so only openclaw's scripts may run
# (--allow-scripts needs npm 11.16+; Homebrew's node ships newer).
install_openclaw_cli() {
  if command -v openclaw &>/dev/null; then
    echo "OpenClaw is already installed ($(command -v openclaw))."
    return 0
  fi
  install_formula node
  if is_dry_run; then
    echo "  [dry-run] npm install -g --allow-scripts=openclaw --before $OPENCLAW_BEFORE openclaw@$OPENCLAW_VERSION"
    return 0
  fi
  echo "Installing OpenClaw $OPENCLAW_VERSION..."
  npm install -g --allow-scripts=openclaw --no-fund --no-audit --before "$OPENCLAW_BEFORE" "openclaw@$OPENCLAW_VERSION" ||
    { note_problem "OpenClaw: npm install of openclaw@$OPENCLAW_VERSION failed (needs Node 24.16+ or 26.1+, npm 11.16+)"; return 1; }
}

# The OpenClaw companion app needs macOS 26.2+
install_openclaw_app() {
  local major minor
  IFS=. read -r major minor _ <<< "$(sw_vers -productVersion)"
  if (( major < 26 || (major == 26 && ${minor:-0} < 2) )); then
    echo "OpenClaw.app needs macOS 26.2 or later. Skipping the app."
    return 0
  fi
  install_cask openclaw
}

install_personal_agents() {
  [[ -n "$PERSONAL_AGENT_MODE" ]] || { echo "No personal agent selected. Skipping."; return 0; }
  for choice in "${PERSONAL_AGENT_CHOICES[@]}"; do
    case "$choice:$PERSONAL_AGENT_MODE" in
      1:local) install_cli hermes hermes-agent --formula; install_cask hermes-desktop ;;
      1:client) install_cask hermes-desktop ;;
      1:server) install_cli hermes hermes-agent --formula ;;
      2:local) install_openclaw_cli; install_openclaw_app ;;
      2:client) install_openclaw_app ;;
      2:server) install_openclaw_cli ;;
      # The formula builds zeroclaw and the zerocode client
      3:*) install_cli zeroclaw zeroclaw --formula ;;
      *) echo "Invalid choice: $choice"; continue ;;
    esac
    case $choice in
      1) personal_agent_next_steps hermes ;;
      2) personal_agent_next_steps openclaw ;;
      3) personal_agent_next_steps zeroclaw ;;
    esac
  done
  personal_agent_policy_note
}

install_cloud_drives() {
  echo "Installing selected cloud drive apps..."

  if has_choice 10 "${CLOUD_CHOICES[@]}"; then
    echo "No cloud drive apps selected. Skipping cloud drive installation."
    return
  fi

  for choice in "${CLOUD_CHOICES[@]}"; do
    case $choice in
      1) echo "iCloud Drive is built-in to macOS. No installation needed." ;;
      2) install_cask google-drive ;;
      3) install_cask dropbox ;;
      4) echo "pCloud left Homebrew. Download it from https://www.pcloud.com/download-free-online-cloud-file-storage.html" ;;
      5) install_cask megasync ;;
      6) install_cask onedrive ;;
      7) install_cask box-drive ;;
      8) install_cask sync ;;
      9)
        if brew list --formula syncthing &>/dev/null || [[ -d "/Applications/Syncthing.app" ]]; then
          echo "Syncthing is already installed. Skipping."
        else
          echo "Installing Syncthing..."
          run_brew install syncthing && run_brew services start syncthing &&
            echo "Syncthing installed and started. Access the web UI at http://localhost:8384"
        fi
        ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

install_gui_apps() {
  echo "Installing selected GUI applications..."

  if has_choice "$EDITOR_NONE" "${EDITOR_CHOICES[@]}"; then
    echo "No code editor or agent selected. Skipping."
  else
    for choice in "${EDITOR_CHOICES[@]}"; do
      case $choice in
        1) install_cask visual-studio-code ;;
        2) install_cask cursor ;;
        3) install_cask devin-desktop ;;
        4) install_cli claude claude-code --cask ;;
        5) install_cli codex codex --cask ;;
        6) install_cli opencode opencode --formula ;;
        7)
          if [[ "$ARCH" == "arm64" ]]; then
            install_cask deepseek-harness
          else
            echo "DeepSeek Harness needs Apple Silicon. Skipping."
          fi
          ;;
        8)
          install_formula node
          install_orca
          ;;
        9)
          install_formula node
          install_paperclip
          ;;
        10)
          # Brings bd (Beads) and Dolt; tmux runs its agents
          install_formula tmux
          install_formula gastown
          note_next_step "Gas Town: gt install ~/gt --git && cd ~/gt && gt up && gt doctor. Its workers run Claude Code with permissions skipped and a daemon keeps running (gt down stops it). Homebrew ships gastown 1.1.0; 1.2.x is upstream"
          ;;
        11)
          install_formula node
          install_cline
          ;;
        12)
          if [[ -x "$HOME/.local/bin/agy" ]]; then
            echo "Antigravity CLI is already installed ($HOME/.local/bin/agy)."
          else
            install_cli agy antigravity-cli --cask
          fi
          note_next_step "Antigravity CLI: run 'agy' in a project to sign in. See https://antigravity.google/docs/getting-started/?tab=cli"
          ;;
        *) echo "Invalid choice: $choice" ;;
      esac
    done
  fi

  if has_choice 7 "${AI_CHOICES[@]}"; then
    echo "No AI App selected. Skipping AI App installation."
  else
    for choice in "${AI_CHOICES[@]}"; do
      case $choice in
        1) install_cask chatgpt ;;
        2) install_cask claude ;;
        3) install_cask lm-studio ;;
        4) install_cli ollama ollama-app --cask ;;
        5) install_cask perplexity ;;
        6) echo "Qwen has no Homebrew cask. Download it from https://chat.qwen.ai" ;;
        *) echo "Invalid choice: $choice" ;;
      esac
    done
  fi

  local token
  for token in "${BASE_CASKS[@]}"; do
    install_cask "$token"
  done

  for choice in "${PROTON_CHOICES[@]}"; do
    case $choice in
      1) install_cask protonvpn "Proton VPN.app" ;;
      2) install_cask proton-mail ;;
      3) install_cask proton-pass ;;
      4) install_cask proton-drive ;;
      5) install_cask proton-mail-bridge ;;
      6) install_cask proton-meet ;;
      7)
        if [[ -d "/Applications/Proton Authenticator.app" ]]; then
          echo "Proton Authenticator is already installed."
        else
          echo "Proton Authenticator is only on the Mac App Store."
          note_next_step "Install Proton Authenticator from the Mac App Store: https://apps.apple.com/app/id6741758667"
        fi
        ;;
      8) install_cask lumo ;;
      10) ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done

  if is_yes "$INSTALL_MULLVAD"; then
    echo "Installing Mullvad apps..."
    install_cask mullvad-vpn "Mullvad VPN.app"
    install_cask mullvad-browser
  fi

  # Microsoft casks are pkg installers, so name the app bundle for the
  # installed-outside-Homebrew check
  if has_choice 5 "${MICROSOFT_CHOICES[@]}"; then
    echo "No Microsoft apps selected. Skipping Microsoft installation."
  else
    for choice in "${MICROSOFT_CHOICES[@]}"; do
      case $choice in
        1)
          install_cask microsoft-word "Microsoft Word.app"
          install_cask microsoft-excel "Microsoft Excel.app"
          install_cask microsoft-powerpoint "Microsoft PowerPoint.app"
          ;;
        2) install_cask microsoft-outlook "Microsoft Outlook.app" ;;
        3) install_cask microsoft-teams "Microsoft Teams.app" ;;
        4) install_cask microsoft-onenote "Microsoft OneNote.app" ;;
        *) echo "Invalid choice: $choice" ;;
      esac
    done
  fi
}

install_dfp_tools() {
  if has_choice 13 "${DFP_CHOICES[@]}"; then
    echo "No DFP tools selected. Skipping."
    return
  fi
  echo "Installing selected DFP tools..."
  for choice in "${DFP_CHOICES[@]}"; do
    case $choice in
      1) install_cask keepassxc ;;
      2)
        install_cask bitwarden
        note_next_step "Bitwarden: set Settings > Security > Key derivation function to Argon2id"
        ;;
      3) install_cask 1password ;;
      4) install_cask cryptomator ;;
      5) install_cask veracrypt-fuse-t "VeraCrypt.app" ;;
      6)
        install_formula gnupg
        install_formula pinentry-mac
        configure_pinentry_mac
        ;;
      7)
        install_cask yubico-authenticator
        install_formula ykman
        ;;
      8)
        install_cask lulu
        note_next_step "LuLu: open it once and approve its network extension in System Settings"
        ;;
      9)
        install_cask blockblock
        install_cask oversight
        note_next_step "BlockBlock and OverSight: open each once and grant the permissions they ask for"
        ;;
      10)
        install_formula exiftool
        install_formula mat2
        # AES-256 ZIPs for secure_zip
        install_formula sevenzip
        ;;
      11) install_cask tor-browser ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

# Point gpg-agent at the macOS password dialog, unless a pinentry is already set
configure_pinentry_mac() {
  local conf="$HOME/.gnupg/gpg-agent.conf"
  if grep -qs '^pinentry-program' "$conf"; then
    echo "gpg-agent already has a pinentry-program. Left as is."
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] Would add pinentry-program to $conf"
    return 0
  fi
  mkdir -p "$HOME/.gnupg"
  chmod 700 "$HOME/.gnupg"
  echo "pinentry-program $(brew --prefix)/bin/pinentry-mac" >> "$conf"
  gpgconf --kill gpg-agent 2>/dev/null
  echo "gpg-agent now uses pinentry-mac."
}

configure_macos_settings() {
  echo "======================================"
  echo "Configuring macOS System Settings"
  echo "======================================"
  echo ""

  if ! is_yes "$APPLY_SETTINGS"; then
    echo "Skipping macOS system configuration."
    return
  fi
  if is_dry_run; then
    echo "[dry-run] Skipping macOS system configuration."
    return
  fi

  echo "Applying macOS system configurations..."

  # Security: macos/harden.sh applies the scriptable mSCP/CIS controls and
  # re-checks each one. Run it with no arguments any time for a read-only report.
  echo "Applying security hardening..."
  local harden_flags=(--apply)
  [[ "$DISABLE_REMOTE" =~ ^[Yy]([Ee][Ss])?$ ]] || harden_flags+=(--keep-remote)
  local harden_output line harden_status
  harden_output=$("$SCRIPT_DIR/harden.sh" "${harden_flags[@]}")
  harden_status=$?
  echo "$harden_output"
  # FAIL lines are collected below; an exit status alone (a crash) is reported too
  [[ $harden_status -eq 0 ]] || grep -q '^FAIL' <<< "$harden_output" ||
    note_problem "Hardening: harden.sh exited $harden_status; run $SCRIPT_DIR/harden.sh for a report"
  while IFS= read -r line; do
    case "$line" in
      # Screen lock and FileVault are handled by the last steps when chosen
      *screen\ saver*) [[ "$SET_SCREEN_LOCK" =~ ^[Yy] ]] && continue ;;
      *FileVault*) [[ "$ENABLE_FILEVAULT" =~ ^[Yy] ]] && continue ;;
    esac
    case "$line" in
      MANUAL*) note_next_step "Hardening: ${line#MANUAL }" ;;
      FAIL*) note_problem "Hardening: ${line#FAIL   }" ;;
    esac
  done <<< "$harden_output"

  # Safari keeps its preferences in a sandbox container, which the terminal
  # can only write with Full Disk Access
  echo "Configuring Safari..."
  if defaults write com.apple.Safari IncludeDevelopMenu -bool true 2>/dev/null; then
    defaults write com.apple.Safari WebKitDeveloperExtrasEnabledPreferenceKey -bool true
  else
    echo "⚠️  Skipped Safari settings: this terminal needs Full Disk Access to write them."
    note_problem "Safari settings skipped: grant your terminal Full Disk Access (System Settings > Privacy & Security), then re-run"
  fi

  # Convenience & Performance (12-17)
  echo "Configuring system performance..."

  # 13. Enable tap to click and three-finger drag on built-in and Bluetooth
  # trackpads; tapBehavior applies tap to click at the login screen too
  echo "Configuring trackpad..."
  for domain in com.apple.AppleMultitouchTrackpad com.apple.driver.AppleBluetoothMultitouch.trackpad; do
    defaults write "$domain" Clicking -bool true
    defaults write "$domain" TrackpadThreeFingerDrag -bool true
  done
  defaults write NSGlobalDomain com.apple.mouse.tapBehavior -int 1

  # 14. Show hidden files and file extensions
  echo "Configuring Finder visibility..."
  defaults write com.apple.finder AppleShowAllFiles -bool true
  defaults write NSGlobalDomain AppleShowAllExtensions -bool true

  # 15. Disable window animations and speed up Mission Control
  echo "Optimizing animations..."
  defaults write com.apple.dock expose-animation-duration -float 0.1
  defaults write com.apple.dock springboard-show-duration -float 0
  defaults write com.apple.dock springboard-hide-duration -float 0

  # 16. Configure Finder preferences for power users
  echo "Configuring Finder preferences..."
  defaults write com.apple.finder ShowPathbar -bool true
  defaults write com.apple.finder ShowStatusBar -bool true
  defaults write com.apple.finder FXDefaultSearchScope -string "SCcf"
  defaults write com.apple.finder FXPreferredViewStyle -string "Nlsv"

  # 17. Set screenshot location and format
  echo "Configuring screenshots..."
  mkdir -p ~/Pictures/Screenshots
  defaults write com.apple.screencapture location ~/Pictures/Screenshots
  defaults write com.apple.screencapture type -string "png"

  # System Preferences (18-20)
  echo "Configuring system preferences..."

  # Power settings live in harden.sh: Power Nap off, and on laptops 15 min
  # battery sleep and no wake-for-network. hibernatemode stays at the macOS
  # default (0 here dropped the hibernate image on laptops).

  # 19. Set timezone (automatic time sync is in harden.sh)
  echo "Configuring time settings..."
  local timezone="America/New_York"
  if [[ "$(readlink /etc/localtime)" == *"/zoneinfo/$timezone" ]]; then
    echo "Timezone already $timezone"
  else
    # systemsetup prints a harmless "### Error:-99 ... InternetServices.m" line on recent macOS
    sudo systemsetup -settimezone "$timezone" 2>&1 | grep -v '### Error:-99'
    [[ ${PIPESTATUS[0]} -eq 0 ]] || note_problem "Timezone not set to $timezone: System Settings > General > Date & Time"
  fi

  # 20. Configure system-wide text and input preferences
  echo "Configuring text input preferences..."
  defaults write NSGlobalDomain NSAutomaticQuoteSubstitutionEnabled -bool false
  defaults write NSGlobalDomain NSAutomaticDashSubstitutionEnabled -bool false
  defaults write NSGlobalDomain NSAutomaticSpellingCorrectionEnabled -bool false
  defaults write NSGlobalDomain NSAutomaticCapitalizationEnabled -bool false
  defaults write NSGlobalDomain AppleLanguages -array "en-US"
  defaults write NSGlobalDomain AppleLocale -string "en_US@currency=USD"

  # Restart affected services
  echo "Restarting affected services..."
  killall Finder 2>/dev/null || true
  killall Dock 2>/dev/null || true
  killall SystemUIServer 2>/dev/null || true

  echo ""
  echo "✅ macOS system configuration complete!"
  echo "⚠️  Some changes require a logout/restart to take full effect."
  echo ""
}

# The only steps that need the user again, run once everything else is done:
# both ask for the login password, and FileVault prints a recovery key.
finish_steps_needing_user() {
  [[ "$SET_SCREEN_LOCK" =~ ^[Yy] || "$ENABLE_FILEVAULT" =~ ^[Yy] ]] || return 0
  if is_dry_run; then
    [[ "$SET_SCREEN_LOCK" =~ ^[Yy] ]] && echo "[dry-run] Would set the screen lock to immediate now."
    [[ "$ENABLE_FILEVAULT" =~ ^[Yy] ]] && echo "[dry-run] Would turn on FileVault now."
    return 0
  fi
  echo ""
  echo "======================================"
  echo "Last steps: your input is needed."
  echo "======================================"
  if [[ "$SET_SCREEN_LOCK" =~ ^[Yy] ]]; then
    echo "Requiring your password immediately after sleep. Enter your login password:"
    # "-password -" prompts, so the password never appears in the command line
    sysadminctl -screenLock immediate -password - ||
      note_problem "Screen lock not changed: System Settings > Lock Screen > Require password after screen saver begins > Immediately"
  fi
  if [[ "$ENABLE_FILEVAULT" =~ ^[Yy] ]]; then
    echo "Turning on FileVault. Save the recovery key it prints somewhere other than this Mac."
    sudo fdesetup enable -user "$USER" ||
      note_problem "FileVault not turned on: System Settings > Privacy & Security > FileVault"
  fi
}

usage() {
  echo "Usage: $(basename "$0") [--installed]"
  echo "  (no option)   ask what to install, then install it; DRY_RUN=1 only prints the installs"
  echo "  --installed   show every menu with what is already installed marked; changes nothing"
}

main() {
  case "${1:-}" in
    "") ;;
    --installed) show_installed; return 0 ;;
    -h|--help) usage; return 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; return 2 ;;
  esac

  echo "Detected: macOS $(sw_vers -productVersion) on $ARCH"

  gather_user_preferences

  is_dry_run || start_sudo_keepalive
  enable_touchid_sudo

  echo "Checking if Homebrew is installed..."
  if ! command -v brew &> /dev/null && is_dry_run; then
    echo "[dry-run] Would install Homebrew with its official installer (https://brew.sh)"
  elif ! command -v brew &> /dev/null; then
    echo "Homebrew is not installed. Installing..."
    # Downloaded first, so a failed download never runs as an empty script that "succeeds".
    # NONINTERACTIVE skips the installer's "Press RETURN"; it uses the sudo ticket above.
    local brew_installer
    brew_installer=$(mktemp)
    if curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh -o "$brew_installer"; then
      NONINTERACTIVE=1 /bin/bash "$brew_installer" </dev/null
    fi
    rm -f "$brew_installer"
    # A fresh install is not on PATH yet
    [[ -x /opt/homebrew/bin/brew ]] && eval "$(/opt/homebrew/bin/brew shellenv)"
    [[ -x /usr/local/bin/brew ]] && eval "$(/usr/local/bin/brew shellenv)"
    if ! command -v brew &> /dev/null; then
      echo "❌ Homebrew installation failed. Fix it and re-run this script."
      exit 1
    fi
  fi

  echo "Starting initial install..."
  install_terminal_apps
  install_terminals
  install_personal_agents
  install_cloud_drives
  install_gui_apps
  install_dfp_tools
  install_queued_casks
  install_vibe_coding
  setup_shell_tools
  setup_secrets
  write_bookmarks_file
  configure_macos_settings

  if is_dry_run; then
    echo "[dry-run] Skipping the dotfile sync."
  else
    echo "Syncing zsh dotfiles to your home directory..."
    # macos/install.sh syncs from shared/zsh, the canonical copies; SYNC_ANSWER
    # answers its per-file question
    SYNC_ANSWER="$SYNC_ANSWER" "$REPO_ROOT/macos/install.sh" ||
      note_problem "dotfile sync failed: run $REPO_ROOT/macos/install.sh"
  fi

  finish_steps_needing_user
  print_summary
}

# Run only when executed, so the functions can be sourced for testing
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
