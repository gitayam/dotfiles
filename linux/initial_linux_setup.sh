#!/bin/bash
# Initial Linux setup for Debian and Ubuntu: apt packages, desktop apps, DFP
# tools, coding agents, vibe-coding config, security settings, then the zsh
# dotfile sync. Safe to re-run: installed packages are skipped.
#
# Every question is asked up front, then the password once; after that the run
# is unattended.
#
# Sources, in order of preference: the distro's apt repos, a vendor's own apt
# repo or checksummed .deb, a vendor's documented install script, and Flathub
# for apps whose publisher Flathub has verified. Anything else is printed as a
# next step with its download page.
#
# DRY_RUN=1 asks the questions, prints the install commands instead of running
# them, and skips sudo, settings and the dotfile sync. It also runs on macOS,
# for testing the flow.
# --installed prints every menu with what is already on this machine marked,
# asks nothing and changes nothing. Every list defaults to None.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# Shared with macos/initial_macos_setup.sh: prompts, summary, vibe-coding, bookmarks
source "$REPO_ROOT/shared/setup/common.sh"

export DEBIAN_FRONTEND=noninteractive

# Global variables to store user preferences
INSTALL_DESKTOP_APPS="n"
EDITOR_CHOICES=()
AI_CHOICES=()
PROTON_CHOICES=()
INSTALL_MULLVAD="n"
DFP_CHOICES=()
APPLY_SETTINGS=""
MAKE_ZSH_DEFAULT="n"
SYNC_ANSWER=""

APT_UPDATED=0
FLATHUB_READY=0

# Installed on every run, without a question. Debian/Ubuntu names; kubectl is
# not in their repos (see the summary)
TERMINAL_DEBS=(curl zsh git gh jq tree python3 ansible docker.io gnupg age diceware
  magic-wormhole wireguard-tools ocrmypdf pandoc tesseract-ocr clamav ghostscript imagemagick tmux mosh
  autossh gitleaks)

has_desktop() {
  [[ -n "${XDG_CURRENT_DESKTOP:-}${WAYLAND_DISPLAY:-}${DISPLAY:-}" ]]
}

# Run a command as root, or print it in a dry run
as_root() {
  if is_dry_run; then
    echo "  [dry-run] sudo $*"
    return 0
  fi
  sudo "$@"
}

apt_update_once() {
  [[ $APT_UPDATED -eq 1 ]] && return 0
  as_root apt-get update -qq && APT_UPDATED=1
}

is_deb_installed() {
  dpkg-query -W -f='${Status}' "$1" 2>/dev/null | grep -q "install ok installed"
}

# Install apt packages one at a time, so one missing name (packages differ
# between Debian and Ubuntu releases) doesn't block the rest.
apt_install() {
  local pkg
  for pkg in "$@"; do
    if is_deb_installed "$pkg"; then
      echo "$pkg is already installed."
      continue
    fi
    echo "Installing $pkg..."
    apt_update_once
    as_root apt-get install -y -qq "$pkg" ||
      note_problem "apt package $pkg: install failed (not in this release's repos?)"
  done
}

# Install a Flathub app. Only call this for apps whose publisher Flathub has
# verified, or say in the menu that the package is community-maintained.
flatpak_install() {
  local app_id="$1" label="$2"
  if command -v flatpak &>/dev/null && flatpak info "$app_id" &>/dev/null; then
    echo "$label is already installed."
    return 0
  fi
  if [[ $FLATHUB_READY -eq 0 ]]; then
    apt_install flatpak
    as_root flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo &&
      FLATHUB_READY=1
  fi
  echo "Installing $label from Flathub..."
  as_root flatpak install -y --noninteractive flathub "$app_id" ||
    note_problem "$label: flatpak install of $app_id failed"
}

# Run a vendor's documented install script. Downloads it first, so a failed
# download never runs half a script.
# Usage: run_vendor_installer <label> <command that must exist after> <url> <sh|bash>
run_vendor_installer() {
  local label="$1" cmd="$2" url="$3" shell="$4" tmp
  if command -v "$cmd" &>/dev/null; then
    echo "$label is already installed ($(command -v "$cmd"))."
    return 0
  fi
  if is_dry_run; then
    echo "  [dry-run] curl -fsSL $url | $shell"
    return 0
  fi
  echo "Installing $label with its official installer..."
  tmp=$(mktemp)
  if curl -fsSL "$url" -o "$tmp" && "$shell" "$tmp"; then
    rm -f "$tmp"
  else
    rm -f "$tmp"
    note_problem "$label: installer from $url failed"
  fi
}

# Install the newest stable .deb from a Proton release feed after checking its
# SHA-512 against the feed. Feeds: proton.me/download/<product>/linux/version.json
install_proton_deb() {
  local label="$1" package="$2" feed="$3" info url sum tmp
  if is_deb_installed "$package"; then
    echo "$label is already installed."
    return 0
  fi
  if [[ "$(dpkg --print-architecture 2>/dev/null)" != "amd64" ]] && ! is_dry_run; then
    note_next_step "$label: Proton ships amd64 packages only; see https://proton.me/download"
    return 0
  fi
  info=$(curl -fsSL "$feed" | python3 -c '
import json, sys
for release in json.load(sys.stdin)["Releases"]:
    if release.get("CategoryName") != "Stable":
        continue
    for f in release["File"]:
        if f["Url"].endswith(".deb"):
            print(f["Url"], f["Sha512CheckSum"])
            sys.exit()
' 2>/dev/null)
  if [[ -z "$info" ]]; then
    note_problem "$label: could not read Proton's release feed $feed"
    return 1
  fi
  read -r url sum <<< "$info"
  if is_dry_run; then
    echo "  [dry-run] download $url, check SHA-512, apt install it"
    return 0
  fi
  echo "Installing $label from $url..."
  tmp="$(mktemp -d)/$(basename "$url")"
  if ! curl -fsSL "$url" -o "$tmp"; then
    note_problem "$label: download of $url failed"
    return 1
  fi
  if ! echo "$sum  $tmp" | sha512sum --check --status -; then
    note_problem "$label: SHA-512 mismatch for $url; not installed"
    return 1
  fi
  apt_update_once
  as_root apt-get install -y -qq "$tmp" || note_problem "$label: apt install of $tmp failed"
}

# Signal's own apt repo (https://signal.org/download/linux/)
install_signal() {
  if is_deb_installed signal-desktop; then
    echo "Signal is already installed."
    return 0
  fi
  echo "Adding Signal's apt repository..."
  if ! is_dry_run; then
    curl -fsSL https://updates.signal.org/desktop/apt/keys.asc | gpg --dearmor |
      sudo tee /usr/share/keyrings/signal-desktop-keyring.gpg > /dev/null &&
    curl -fsSL https://updates.signal.org/static/desktop/apt/signal-desktop.sources |
      sudo tee /etc/apt/sources.list.d/signal-desktop.sources > /dev/null ||
      { note_problem "Signal: could not add its apt repository"; return 1; }
    APT_UPDATED=0
  fi
  apt_install signal-desktop
}

# Mullvad's own apt repo (https://mullvad.net/en/download/vpn/linux)
install_mullvad() {
  if ! [[ -f /etc/apt/sources.list.d/mullvad.list ]]; then
    echo "Adding Mullvad's apt repository..."
    if ! is_dry_run; then
      sudo curl -fsSLo /usr/share/keyrings/mullvad-keyring.asc https://repository.mullvad.net/deb/mullvad-keyring.asc &&
      echo "deb [signed-by=/usr/share/keyrings/mullvad-keyring.asc arch=$(dpkg --print-architecture)] https://repository.mullvad.net/deb/stable stable main" |
        sudo tee /etc/apt/sources.list.d/mullvad.list > /dev/null ||
        { note_problem "Mullvad: could not add its apt repository"; return 1; }
      APT_UPDATED=0
    fi
  fi
  apt_install mullvad-vpn mullvad-browser
}

# Proton VPN's repo package, checked against the hash on Proton's install page
# (https://protonvpn.com/support/official-linux-vpn-debian/). When Proton
# publishes a new repo package the hash stops matching and this fails closed.
install_protonvpn() {
  local deb="protonvpn-stable-release_1.0.10_all.deb"
  local sha256="c8a9fffb4ebdd63db08ce7f11c9b0ac394064ae6a210feb9ab63a0f7d8d060a7"
  local tmp
  if is_deb_installed proton-vpn-gnome-desktop; then
    echo "Proton VPN is already installed."
    return 0
  fi
  if ! is_deb_installed protonvpn-stable-release; then
    echo "Adding Proton VPN's apt repository..."
    if ! is_dry_run; then
      tmp="$(mktemp -d)/$deb"
      if ! curl -fsSL "https://repo.protonvpn.com/debian/dists/stable/main/binary-all/$deb" -o "$tmp" ||
         ! echo "$sha256  $tmp" | sha256sum --check --status -; then
        note_problem "Proton VPN: repo package $deb missing or changed; follow https://protonvpn.com/support/official-linux-vpn-debian/"
        return 1
      fi
      sudo dpkg -i "$tmp" || { note_problem "Proton VPN: dpkg -i $deb failed"; return 1; }
      APT_UPDATED=0
    fi
  fi
  apt_install proton-vpn-gnome-desktop
}

# The menus. Each only prints, so --installed can show them without the questions.
menu_editors() {
  echo "Which code editors and coding agents would you like to install?"
  menu_item "1. Visual Studio Code (snap; prints the download page without snap)" "cmd:code"
  menu_item "2. Cursor (prints the download page)" "cmd:cursor"
  menu_item "3. Claude Code (CLI)" "cmd:claude"
  menu_item "4. Codex (OpenAI, CLI)" "cmd:codex"
  menu_item "5. OpenCode (CLI)" "cmd:opencode"
  menu_item "6. Hermes Agent (Nous Research, CLI)" "cmd:hermes"
  menu_item "7. Orca (runs Codex/Claude/Cursor as observable lanes for an orchestrator; npm)" "npm:orcastrator"
  menu_item "8. Paperclip (orchestrator: a local web UI that runs teams of agents with budgets; npm, Node 24.11+)" "npm:paperclipai"
  menu_item "9. Gas Town (orchestrator: gt runs many Claude Code/Codex agents in tmux; pinned release binaries)" "cmd:gt" "cmd:bd" "cmd:dolt"
  echo "10. None (Default)"
}

# ChatGPT, Claude and Perplexity have no Linux desktop app
menu_ai_apps() {
  echo "Which AI apps would you like to install?"
  menu_item "1. Ollama (local models)" "cmd:ollama"
  menu_item "2. LM Studio (prints the download page)" "cmd:lm-studio|cmd:lms"
  echo "3. None (Default)"
}

# Drive and Lumo have no Linux app.
# Proton Lumo has no Linux install line here on purpose: its .deb/.rpm links are
# unpinned and unsigned with no published checksums, there is no signed Proton
# repository or verified Flathub publisher, and AUR/snap packaging is unofficial.
# DIRECTION.md forbids unpinned manual install lines. Proton publishing checksums
# or signed repositories, a verified Flathub publisher, or an owner's explicit
# exception would change this; until then use lumo.proton.me in a browser.
menu_proton() {
  echo "Which Proton apps would you like to install?"
  menu_item "1. Proton VPN" "deb:proton-vpn-gnome-desktop"
  menu_item "2. Proton Mail (includes Calendar)" "deb:proton-mail"
  menu_item "3. Proton Pass" "deb:proton-pass"
  menu_item "4. Proton Meet" "deb:proton-meet"
  menu_item "5. Proton Authenticator" "deb:proton-authenticator"
  menu_item "6. Proton Mail Bridge (paid plans; prints the download page)" "deb:protonmail-bridge"
  echo "7. All of the above"
  echo "8. None (Default)"
  echo "   Drive, Lumo (AI), Wallet and Docs have no Linux app: use drive.proton.me, lumo.proton.me"
}

# Digital Force Protection, from Irregularpedia's Quick DFP guide and Privacy Guides
menu_dfp() {
  echo "Digital Force Protection (DFP): which security and privacy tools would you like?"
  echo "See https://irregularpedia.org/cybersecurity/prevention/quick-dfp"
  echo "  Password managers"
  menu_item "  1. KeePassXC (offline vault file)" "deb:keepassxc"
  menu_item "  2. Bitwarden (synced vault; Flathub, verified publisher)" "flatpak:com.bitwarden.desktop"
  menu_item "  3. 1Password (synced vault, paid; Flathub, verified publisher)" "flatpak:com.onepassword.OnePassword"
  echo "  Encryption"
  menu_item "  4. Cryptomator (encrypted vaults inside cloud drives; Flathub, verified publisher)" "flatpak:org.cryptomator.Cryptomator"
  menu_item "  5. VeraCrypt (encrypted volumes; prints the download page)" "cmd:veracrypt"
  menu_item "  6. GnuPG with the desktop password prompt (pinentry-gnome3)" "deb:gnupg" "deb:pinentry-gnome3"
  echo "  Keys and 2FA"
  menu_item "  7. YubiKey tools (ykman)" "deb:yubikey-manager"
  echo "  Network and monitoring"
  menu_item "  8. OpenSnitch outbound firewall (Linux counterpart of LuLu)" "deb:opensnitch" "deb:python3-opensnitch-ui"
  menu_item "  9. Lynis and rkhunter (security audit and rootkit scan)" "deb:lynis" "deb:rkhunter"
  echo "  Privacy"
  menu_item "  10. Metadata scrubbing and AES archives (exiftool, mat2, 7-Zip)" "deb:libimage-exiftool-perl" "deb:mat2" "deb:7zip"
  menu_item "  11. Tor Browser (Flathub, verified publisher)" "flatpak:org.torproject.torbrowser-launcher"
  echo "  12. All of the above"
  echo "  13. None (Default)"
}

# --installed: every menu with its marks, and the groups nobody is asked about
# item by item. Reads only; nothing is installed or changed.
show_installed() {
  echo "What this setup offers. [installed] marks what is already on this machine;"
  echo "an unmarked line is not installed. Nothing is installed or changed."
  echo ""
  echo "Installed on every run, without a question:"
  installed_summary "Command-line tools" "${TERMINAL_DEBS[@]/#/deb:}" "cmd:sops" "cmd:tailscale" "cmd:uv"
  echo "Installed when you say yes to desktop apps:"
  installed_summary "Desktop apps" "deb:libsecret-tools" "deb:signal-desktop" "deb:transmission-gtk" \
    "flatpak:md.obsidian.Obsidian" "flatpak:chat.simplex.simplex" "flatpak:im.riot.Riot"
  local menu
  for menu in menu_editors menu_vibe_coding menu_ai_apps menu_proton menu_dfp; do
    echo ""
    "$menu"
  done
  echo ""
  menu_item "Mullvad apps (Mullvad VPN, Mullvad Browser)" "deb:mullvad-vpn" "deb:mullvad-browser"
  if secrets_ready; then
    echo "Encrypted secrets (secret: sops + age)  [installed]"
  else
    echo "Encrypted secrets (secret: sops + age)"
  fi
}

gather_user_preferences() {
  echo "======================================"
  echo "Initial Linux Setup - User Preferences"
  echo "======================================"
  echo ""
  print_menu_help
  echo ""

  if has_desktop; then
    echo -n "A desktop session was detected. Install desktop apps? (y/n)(Default: y): "
    read INSTALL_DESKTOP_APPS
    INSTALL_DESKTOP_APPS=${INSTALL_DESKTOP_APPS:-y}
  else
    echo "No desktop session detected: only command-line tools will be offered."
    INSTALL_DESKTOP_APPS="n"
  fi
  echo ""

  # Code Editor and Coding Agent Selection
  menu_editors
  echo -n "Enter your choice (1-10)(Default: 10) (multiple choices separated by commas): "
  read editor_choice
  EDITOR_CHOICES=($(parse_choices "${editor_choice:-10}"))

  echo ""
  ask_vibe_coding
  echo ""

  # AI Apps Selection
  menu_ai_apps
  echo -n "Enter your choice (1-3)(Default: 3) (multiple choices separated by commas): "
  read ai_choice
  AI_CHOICES=($(parse_choices "${ai_choice:-3}"))

  echo ""

  if [[ "$INSTALL_DESKTOP_APPS" == "y" ]]; then
    # Proton Apps Selection
    menu_proton
    echo -n "Enter your choice (1-8)(Default: 8) (multiple choices separated by commas): "
    read proton_choice
    PROTON_CHOICES=($(parse_choices "${proton_choice:-8}"))
    if has_choice 7 "${PROTON_CHOICES[@]}"; then
      PROTON_CHOICES=(1 2 3 4 5 6)
    fi

    echo ""
    installed_state "deb:mullvad-vpn" "deb:mullvad-browser"
    if [[ "$INSTALLED_STATE" == "all" ]]; then
      echo "Mullvad apps (Mullvad VPN, Mullvad Browser) are already installed. Nothing to ask."
      INSTALL_MULLVAD="n"
    else
      echo -n "Do you want to install Mullvad apps (Mullvad VPN, Mullvad Browser)? (y/n)(Default: n): "
      read INSTALL_MULLVAD
      INSTALL_MULLVAD=${INSTALL_MULLVAD:-n}
    fi

    echo ""
    echo "Microsoft Office, Outlook and Teams have no Linux desktop apps: use office.com and teams.microsoft.com."
    echo ""
  fi

  menu_dfp
  echo -n "Enter your choice (1-13)(Default: 13) (multiple choices separated by commas): "
  read dfp_choice
  DFP_CHOICES=($(parse_choices "${dfp_choice:-13}"))
  if has_choice 12 "${DFP_CHOICES[@]}"; then
    DFP_CHOICES=(1 2 3 4 5 6 7 8 9 10 11)
  fi

  echo ""
  echo "Recommended security hardening (linux/harden.sh; preview it with: $SCRIPT_DIR/harden.sh):"
  echo "ufw firewall (SSH stays allowed), automatic security updates, kernel/network sysctls,"
  echo "SSH keys-only (only once you have ~/.ssh/authorized_keys), unused kernel modules off,"
  echo "core dumps off, sudo logging, persistent journal, Wi-Fi MAC randomization."
  echo -n "Apply it? (y/n)(Default: y): "
  read APPLY_SETTINGS
  APPLY_SETTINGS=${APPLY_SETTINGS:-y}

  if [[ "$(basename "${SHELL:-}")" != "zsh" ]]; then
    echo ""
    echo -n "Make zsh your login shell? The dotfiles are written for it. (y/n)(Default: y): "
    read MAKE_ZSH_DEFAULT
    MAKE_ZSH_DEFAULT=${MAKE_ZSH_DEFAULT:-y}
  fi

  echo ""
  ask_secrets

  echo ""
  echo -n "Replace your shell config files (~/.zshrc, ~/.zsh_*) with links to this repo's versions? Backups are kept. (y/n)(Default: y): "
  read SYNC_ANSWER
  SYNC_ANSWER=${SYNC_ANSWER:-y}

  echo ""
  echo "======================================"
  echo "Preferences saved. Starting installation..."
  echo "======================================"
  echo ""
}

install_terminal_apps() {
  apt_install "${TERMINAL_DEBS[@]}"
  install_sops
  run_vendor_installer "Tailscale" tailscale https://tailscale.com/install.sh sh
  # uv/uvx: the aws wrapper in .zsh_aws and Python tools run through it (installs to ~/.local/bin)
  run_vendor_installer "uv" uv https://astral.sh/uv/install.sh sh
  if ! command -v glab &>/dev/null; then
    note_next_step "glab (GitLab CLI) has no Debian/Ubuntu package everywhere: https://gitlab.com/gitlab-org/cli/-/releases (check the .deb against its checksums file)"
  fi
  if ! command -v kubectl &>/dev/null; then
    note_next_step "kubectl is not in Debian/Ubuntu repos: https://kubernetes.io/docs/tasks/tools/install-kubectl-linux/"
  fi
}

# sops isn't packaged by Debian or Ubuntu: the official release binary, pinned
# and checked against the release's sha256 list before it is installed
SOPS_VERSION="3.13.3"
install_sops() {
  local arch base tmp name
  if command -v sops &>/dev/null; then
    echo "sops is already installed ($(command -v sops))."
    return 0
  fi
  arch=$(dpkg --print-architecture 2>/dev/null || echo amd64)
  name="sops-v$SOPS_VERSION.linux.$arch"
  base="https://github.com/getsops/sops/releases/download/v$SOPS_VERSION"
  if is_dry_run; then
    echo "  [dry-run] download $name, check it against sops-v$SOPS_VERSION.checksums.txt, install to ~/.local/bin/sops"
    return 0
  fi
  tmp=$(mktemp -d)
  if curl -fsSL "$base/$name" -o "$tmp/$name" &&
     curl -fsSL "$base/sops-v$SOPS_VERSION.checksums.txt" -o "$tmp/checksums.txt" &&
     (cd "$tmp" && grep " $name\$" checksums.txt | sha256sum --check --status -); then
    install -D -m 0755 "$tmp/$name" "$HOME/.local/bin/sops" && echo "Installed sops $SOPS_VERSION to ~/.local/bin."
  else
    note_problem "sops $SOPS_VERSION: download or checksum check failed; not installed"
  fi
  rm -rf "$tmp"
}

# Gas Town (github.com/gastownhall/gastown): `gt` coordinates many Claude Code /
# Codex agents in tmux, with Beads (`bd`) tracking work in Dolt. No apt package,
# so pinned release tarballs, each checked against the sha256 recorded here (gt's
# and bd's match their projects' checksums files). gt 1.2.x accepts exactly
# bd 1.0.4 and needs Dolt >= 2.0.7. All three need only libc.
GASTOWN_VERSION="1.2.1"
BEADS_VERSION="1.0.4"
DOLT_VERSION="2.7.2"
gastown_sha256() {
  case "$1" in
    gastown_1.2.1_linux_amd64.tar.gz) echo cc81f0a55c1f30986759ec8a924e232316c1532900d61af241965ebc0127eb05 ;;
    gastown_1.2.1_linux_arm64.tar.gz) echo 955066db97c1782935bf6413fd5ad9dc3c699a76a5b38eb34c0f192484a240d4 ;;
    beads_1.0.4_linux_amd64.tar.gz) echo 643e602e27f666c8726abff0f22001e2b5883988fa960204bde20a3129d448a5 ;;
    beads_1.0.4_linux_arm64.tar.gz) echo 48cdf571cd8b64bae81da829c1309e402bc12e6a4cc6b87606dfc9220b7ece60 ;;
    dolt-linux-amd64.tar.gz) echo 72825a65d96bf0a0967ec408ad43bc21afc9b1c899b84cb84344a35f567fb11f ;;
    dolt-linux-arm64.tar.gz) echo 5498898fdb4b93ce69deb9e32fb9e0fbaceb734657e6013afc0e914ae9c10afe ;;
  esac
}
# Usage: _fetch_checked URL NAME MEMBER DEST  (download, verify, extract one file)
_fetch_checked() {
  local url="$1" name="$2" member="$3" dest="$4" tmp sum
  sum=$(gastown_sha256 "$name")
  [[ -n "$sum" ]] || { note_problem "Gas Town: no pinned checksum for $name"; return 1; }
  tmp=$(mktemp -d)
  if curl -fsSL "$url" -o "$tmp/$name" &&
     echo "$sum  $tmp/$name" | sha256sum --check --status - &&
     tar -xzf "$tmp/$name" -C "$tmp" "$member"; then
    mkdir -p "$(dirname "$dest")" && install -m 0755 "$tmp/$member" "$dest"
  else
    note_problem "Gas Town: $name failed to download or its checksum did not match; not installed"
    rm -rf "$tmp"; return 1
  fi
  rm -rf "$tmp"
}
install_gastown() {
  local arch bin="$HOME/.local/bin"
  arch=$(dpkg --print-architecture 2>/dev/null || echo amd64)
  if [[ "$arch" != amd64 && "$arch" != arm64 ]]; then
    note_problem "Gas Town: no release binaries for $arch"; return 1
  fi
  if is_dry_run; then
    echo "  [dry-run] gt $GASTOWN_VERSION, bd $BEADS_VERSION, dolt $DOLT_VERSION ($arch): download, check pinned sha256, install to ~/.local/bin"
    return 0
  fi
  apt_install tmux git sqlite3
  if [[ -x "$bin/gt" ]]; then
    echo "gt is already in ~/.local/bin."
  else
    _fetch_checked "https://github.com/gastownhall/gastown/releases/download/v$GASTOWN_VERSION/gastown_${GASTOWN_VERSION}_linux_$arch.tar.gz" \
      "gastown_${GASTOWN_VERSION}_linux_$arch.tar.gz" gt "$bin/gt" || return 1
  fi
  if [[ -x "$bin/bd" ]]; then
    echo "bd is already in ~/.local/bin."
  else
    _fetch_checked "https://github.com/steveyegge/beads/releases/download/v$BEADS_VERSION/beads_${BEADS_VERSION}_linux_$arch.tar.gz" \
      "beads_${BEADS_VERSION}_linux_$arch.tar.gz" bd "$bin/bd" || return 1
  fi
  if command -v dolt &>/dev/null; then
    echo "dolt is already installed ($(command -v dolt))."
  else
    _fetch_checked "https://github.com/dolthub/dolt/releases/download/v$DOLT_VERSION/dolt-linux-$arch.tar.gz" \
      "dolt-linux-$arch.tar.gz" "dolt-linux-$arch/bin/dolt" "$bin/dolt" || return 1
  fi
  note_next_step "Gas Town: gt install ~/gt --git && cd ~/gt && gt up && gt doctor. Its workers run Claude Code with permissions skipped and a daemon keeps running (gt down stops it)"
}

install_editors_and_agents() {
  if has_choice 10 "${EDITOR_CHOICES[@]}"; then
    echo "No code editor or agent selected. Skipping."
    return
  fi
  for choice in "${EDITOR_CHOICES[@]}"; do
    case $choice in
      1)
        if command -v code &>/dev/null; then
          echo "Visual Studio Code is already installed."
        elif command -v snap &>/dev/null; then
          # Microsoft publishes this snap
          as_root snap install code --classic || note_problem "VS Code: snap install failed"
        else
          note_next_step "VS Code: install the .deb from https://code.visualstudio.com/download"
        fi
        ;;
      2) note_next_step "Cursor: download it from https://cursor.com/downloads" ;;
      3) run_vendor_installer "Claude Code" claude https://claude.ai/install.sh bash ;;
      4) run_vendor_installer "Codex" codex https://chatgpt.com/codex/install.sh sh ;;
      5) run_vendor_installer "OpenCode" opencode https://opencode.ai/v2/install bash ;;
      6)
        run_vendor_installer "Hermes Agent" hermes https://hermes-agent.nousresearch.com/install.sh bash
        note_next_step "Hermes: run 'hermes setup' (providers), then 'hermes-setup --apply' (computer use, Kanban, approvals, skill)" ;;
      7)
        apt_install nodejs npm
        # ~/.local prefix: no sudo, and ~/.local/bin is on PATH via the dotfiles
        install_orca "$HOME/.local"
        ;;
      8)
        apt_install nodejs npm
        install_paperclip "$HOME/.local"
        ;;
      9) install_gastown ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

install_ai_apps() {
  for choice in "${AI_CHOICES[@]}"; do
    case $choice in
      1) run_vendor_installer "Ollama" ollama https://ollama.com/install.sh sh ;;
      2) note_next_step "LM Studio: download it from https://lmstudio.ai/download" ;;
      3) ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

install_desktop_apps() {
  if [[ "$INSTALL_DESKTOP_APPS" != "y" ]]; then
    echo "Skipping desktop apps."
    return
  fi
  echo "Installing desktop apps..."
  # secret-tool: lets `secret` keep its device key in the Secret Service (GNOME Keyring, KeePassXC)
  apt_install libsecret-tools
  install_signal
  apt_install transmission-gtk
  flatpak_install md.obsidian.Obsidian "Obsidian"
  flatpak_install chat.simplex.simplex "SimpleX Chat"
  # Element's Flathub package is community-maintained; Element's own apt repo
  # is at https://element.io/download
  flatpak_install im.riot.Riot "Element (community Flathub package)"

  for choice in "${PROTON_CHOICES[@]}"; do
    case $choice in
      1) install_protonvpn ;;
      2) install_proton_deb "Proton Mail" proton-mail https://proton.me/download/mail/linux/version.json ;;
      3) install_proton_deb "Proton Pass" proton-pass https://proton.me/download/PassDesktop/linux/x64/version.json ;;
      4) install_proton_deb "Proton Meet" proton-meet https://proton.me/download/meet/linux/version.json ;;
      5) install_proton_deb "Proton Authenticator" proton-authenticator https://proton.me/download/authenticator/linux/version.json ;;
      6) note_next_step "Proton Mail Bridge: download it from https://proton.me/mail/bridge#download" ;;
      8) ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done

  if [[ "$INSTALL_MULLVAD" == "y" ]]; then
    install_mullvad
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
      1) apt_install keepassxc ;;
      2)
        flatpak_install com.bitwarden.desktop "Bitwarden"
        note_next_step "Bitwarden: set Settings > Security > Key derivation function to Argon2id"
        ;;
      3) flatpak_install com.onepassword.OnePassword "1Password" ;;
      4) flatpak_install org.cryptomator.Cryptomator "Cryptomator" ;;
      5) note_next_step "VeraCrypt: download it from https://veracrypt.fr/en/Downloads.html" ;;
      6) apt_install gnupg pinentry-gnome3 ;;
      7) apt_install yubikey-manager ;;
      8) apt_install opensnitch python3-opensnitch-ui ;;
      9) apt_install lynis rkhunter ;;
      10) apt_install libimage-exiftool-perl mat2 7zip ;;
      11) flatpak_install org.torproject.torbrowser-launcher "Tor Browser" ;;
      *) echo "Invalid choice: $choice" ;;
    esac
  done
}

configure_linux_settings() {
  if [[ "$APPLY_SETTINGS" != "y" ]]; then
    echo "Skipping security settings."
    return
  fi
  if is_dry_run; then
    echo "[dry-run] Skipping security settings."
    return
  fi
  echo "Applying security hardening..."
  # linux/harden.sh applies ufw, automatic updates, sysctls, SSH, modules, core
  # dumps, sudo, journald and more, and re-checks each. Run it with no
  # arguments any time for a read-only report.
  local harden_output line
  harden_output=$("$SCRIPT_DIR/harden.sh" --apply)
  echo "$harden_output"
  while IFS= read -r line; do
    case "$line" in
      MANUAL*) note_next_step "Hardening: ${line#MANUAL }" ;;
      FAIL*) note_problem "Hardening: ${line#FAIL   }" ;;
    esac
  done <<< "$harden_output"

  if [[ "$MAKE_ZSH_DEFAULT" =~ ^[Yy] ]] && command -v zsh &>/dev/null; then
    # sudo, so chsh doesn't ask for the password again
    sudo chsh -s "$(command -v zsh)" "$USER" &&
      note_next_step "zsh is your login shell from your next login"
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

  if ! command -v apt-get &>/dev/null; then
    if is_dry_run; then
      echo "[dry-run] No apt-get here; continuing to show the flow."
    else
      echo "❌ This script supports Debian and Ubuntu (apt). Install packages by hand on other distros,"
      echo "   then run $SCRIPT_DIR/install.sh to sync the dotfiles."
      exit 1
    fi
  fi
  [[ -f /etc/os-release ]] && . /etc/os-release
  echo "Detected: ${PRETTY_NAME:-$(uname -s)} on $(uname -m)"

  gather_user_preferences

  is_dry_run || start_sudo_keepalive

  echo "Starting initial install..."
  install_terminal_apps
  install_editors_and_agents
  install_ai_apps
  install_desktop_apps
  install_dfp_tools
  install_vibe_coding
  setup_shell_tools
  setup_secrets
  write_bookmarks_file
  configure_linux_settings

  if is_dry_run; then
    echo "[dry-run] Skipping the dotfile sync."
  else
    echo "Syncing zsh dotfiles to your home directory..."
    SYNC_ANSWER="$SYNC_ANSWER" "$SCRIPT_DIR/install.sh" ||
      note_problem "dotfile sync failed: run $SCRIPT_DIR/install.sh"
  fi

  print_summary
}

# Run only when executed, so the functions can be sourced for testing
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  main "$@"
fi
