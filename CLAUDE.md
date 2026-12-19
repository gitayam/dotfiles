# Dotfiles — Personal Configs + Ansible Remote Ops

This repo is **dual-purpose**:

1. **Local dev environment** — zsh configs, git aliases, AWS CLI helper functions (33 on macOS / 20 on Linux), Cloudflare file-sharing scripts, Python/TypeScript utilities (`macos/`, `linux/`, `shared/`, `scripts/`, `python/`, `typescript/`, `development/`).
2. **Remote ops automation** — one big Ansible playbook (`ansible/system_management.yml`, 1.5k lines) for system updates, git pulls, Docker image upgrades, and per-service workflows across a small fleet (`ansible/inventory/`).

The two halves are independent. Local install runs `./install.sh` per platform; remote ops runs `ansible-playbook`.

> ⚠️ **Check the target before any ansible run (verified 2026-12-19).**
> - `proxmox-main` is the johncloud colo Proxmox at `100.87.20.88`; the default `tailscale.yml` points there (fixed 2026-12-19). The retired home-LAN box (`100.107.228.108` / `192.168.4.222`) is gone from every inventory.
> - Its real service list is private: `~/Git/ai-coding-env/servers/johncloud/ansible/services.yaml`. Pass it with `-e services_inventory_file=...`; the public `custom/services.yaml` here is an outdated example. The upgrade runbook is in the same folder (`README.md`).
> - Obelisk (`192.168.1.19`) was decommissioned on 2026-06-22. The Mac mini (`100.76.128.36`) is on the tailnet but usually offline. `ai-coding-env/scripts/` has no Mac mini or GCP relay scripts; those hosts are managed by hand.
> - Bringing macOS hosts under ansible would need inventory plus a playbook (Homebrew/softwareupdate aren't in `system_management.yml`).

---

## Ansible Quick Reference

**Entry point:** `ansible/system_management.yml` (interactive prompts for host, user, sudo pass — or pass via `-l` / `-e`).

**Inventory** (`ansible/inventory/`):
| File | Hosts | Notes |
|---|---|---|
| `tailscale.yml` | `proxmox-main` (100.87.20.88) | Default — Tailscale-routed |
| `local_network.yml` | `irregularchat-information` (192.168.4.4), `econ_proxmox` (192.168.4.164), `econ_matrix` (192.168.4.3) | LAN-direct |
| `proxmox-upgrade.yml` | `proxmox-main` (100.87.20.88) | Same host as `tailscale.yml` now; kept for old commands |
| `custom/services.yaml` | Public example list (outdated) | `allservices` and `services_drift_check` read `services_inventory_file`, which defaults to this file; use the private list for proxmox-main |
| `custom/vars.yaml` | `ssh_keys`, `log_path`, `search_path` (default `/home`), `exclude_path` (default `/home/discourse`), `authentik_version` | Required — see `vars.yaml.template` |

**Live state notes** (verified 2026-12-19): `ansible proxmox-main -m ping` succeeds; `irregularchat-information` has been intermittently offline (DNS-related — see `ansible/USAGE_GUIDE.md`). Always `ansible <host> -m ping` before anything heavy.

### Task → tag mapping

| Intent | Command |
|---|---|
| System packages (apt) — full | `ansible-playbook system_management.yml -l <host> --tags 'update,upgrade,cleanup'` |
| Security-only system updates | `--tags 'security,update'` |
| Pull all git repos under `/home` | `--tags git` (recursive find, **excludes `/home/discourse`**) |
| Update ONE docker service | `--tags docker_quick -e 'compose_path=/home/<service>'` (fastest, <1 min) |
| Update ALL docker services on host | `--tags docker_compose_update` (⚠️ 30+ min, 47 services) |
| Pull all docker images | `--tags docker_pull` (⚠️ hours, 143 images) |
| Per-service workflows (auto-targets the right host) | `--tags authentik` / `cryptpad` / `vaultwarden` / `researchtools` / `searxng` / `clapper` |
| SSH hardening | `--tags 'ssh_hardening,hardening'` |
| Monitoring tools install | `--tags monitoring` |
| Backup script + cron | `--tags backup` |
| Push a file to a host | `--tags send -e 'src=<local> dest=<remote>'` |
| Run an arbitrary shell command | `--tags custom_command -e 'cmd=...'` |
| Run a local script on remote | `--tags run_script -e 'script_path=<local>'` |
| Fresh-install bundle | `--tags fresh_install` (ssh + packages + perf + monitoring + apps) |

> The playbook has `service_tag_host_map` — e.g. `authentik` and `cryptpad` auto-target `irregularchat-information`; `researchtools`, `vaultwarden`, `searxng` auto-target `proxmox-main`. You don't need `-l <host>` when using a service tag, though you can override.

### Service-specific update workflows (hardcoded in the playbook)

| Service | What it does |
|---|---|
| `authentik` | Backs up compose, wgets latest `docker-compose.yml` from `docs.goauthentik.io`, `compose pull && up -d` |
| `cryptpad` | `git pull` → copy config → `install-onlyoffice.sh` → `npm ci` → `pm2 restart cryptpad` |
| `vaultwarden` | Runs `/home/vaultwarden/docker-cmd.sh` |
| `searxng` | `git stash` → `git pull` → `git stash pop` → `compose pull && up -d` |
| `researchtools` | `git pull` (if tracking set) → `compose pull` → `compose up -d --build` |
| `clapper` | `compose pull && up -d` |

---

## Safety Notes

- **Always dry-run unknown ops first:** `--check` previews changes without applying. Time-intensive ops (`docker_compose_update`, `docker_pull`) should be `--check`-ed even if you've run them before — the change set may surprise you.
- **Recursive git pull behavior:** The `git` tag finds every `.git` directory under `search_path` (default `/home`) and attempts `pull --ff-only → --rebase → merge`. Uncommitted work in a repo can interact badly with this. `/home/discourse` is explicitly excluded because Discourse manages its own repo state via the rebuild script.
- **Docker IPAM is all-or-none in a user-defined bridge.** If you add a new service to a compose file that already pins some services' `ipv4_address`, pin the new one too (or unpin all). See `~/.claude/rules/docker-ops.md`.
- **`docker compose restart` does NOT pick up env var changes** in compose.yml. After editing env: use `up -d` to recreate.
- **Don't commit `.env` or anything in `inventory/custom/vars.yaml`** — `ssh_keys` and sudo configs live there.
- **Production:** Never run an unfamiliar `--tags` combo against production first. Test against a sacrificial host or use `--limit` + `--check`.

---

## Local Config Sync (Mac)

Interactive sync from this repo's `shared/zsh/` (the canonical copies) to `~/.zshrc`, `~/.zsh_*`:

```bash
./macos/install.sh        # Linux: ./linux/install.sh
```

For each differing file it asks before overwriting and keeps a timestamped backup. `scripts/sync_mac_dotfiles.sh` is a stub that runs it. `macos/.zshrc` is a stale copy; edit `shared/zsh/.zshrc`.

The new-Mac bootstrap is `macos/initial_macos_setup.sh` (alias `initial-install`): Homebrew formulae and casks, IrregularChat bookmarks file, macOS security/defaults, then the sync above. All questions come first, then one sudo prompt (kept alive), then it runs unattended with `HOMEBREW_NO_ASK=1`; only the screen-lock delay and FileVault, if chosen, ask for the password again at the very end. Re-runnable; `DRY_RUN=1` asks the questions but only prints brew commands and skips sudo, settings and sync. It skips casks Homebrew has disabled and lists every skipped or failed item, plus next steps, at the end.

Every list in both setup scripts defaults to None (always the last item), so Enter installs nothing from it; the yes/no questions keep their stated defaults. Each menu line is marked `[installed]` or `[partly installed; missing: …]` when the item is already on the machine, and `--installed` prints all the menus with those marks plus a count for the unasked groups, asking and changing nothing. The marks come from `is_present` probes in `shared/setup/common.sh` (`cmd:`, `app:`, `cask:`, `formula:`, `deb:`, `flatpak:`, `npm:`, `path:`), which read only PATH and the filesystem: Homebrew's `Caskroom` and `opt` folders rather than a `brew` call per item. A new menu item needs its probe in the `menu_*` function, and a new macOS cask a line in `cask_app` (its app bundle name). The terminals and personal-agents menus are probed the same way (Homebrew casks/formulae on macOS, `deb:`/`cmd:`/`path:` on Linux; a personal agent is marked when the agent or only its client is present). Every menu drops its None number when real picks are given (`parse_choices ANSWER NONE`), so `1,13` installs 1. Mullvad and `secret init` are not asked about once they are in place.

The Linux counterpart is `linux/initial_linux_setup.sh` (Debian/Ubuntu; same alias on Linux), with the same flow and `DRY_RUN=1` (which also runs on macOS to test the flow). Sources in order: distro apt, vendor apt repos or checksummed .debs (Signal, Warp, Mullvad, Proton VPN, Proton's `version.json` feeds with SHA-512, Wave Terminal), vendor install scripts (Tailscale, Claude Code, Codex, OpenCode, Hermes, OpenClaw, herdr, Ollama), run with stdin closed and checked for their command afterwards, Flathub only for publisher-verified apps (Element is the labelled exception). Anything else becomes a next step with its download page. Orchestrators in the coding menu on both OSes: Orca and Paperclip (npm, pinned; Paperclip also caps its dependency tree with `npm --before`, skips install scripts and runs only embedded PostgreSQL's reviewed symlink step) and Gas Town (Homebrew on macOS; on Linux pinned `gt`/`bd`/`dolt` tarballs checked against sha256 sums in the script, since gt 1.2.x accepts only bd 1.0.4). The coding menu on both OSes also offers the Cline CLI (npm `cline`, pinned with dependencies capped by `--before` and scripts skipped; its background self-update bypasses npm's release-age gate, so `.zshrc` exports `CLINE_NO_AUTO_UPDATE=1`). Hermes is no longer in the coding menu.

A terminals question follows the coding menu on both OSes (Enter picks None): Warp (macOS cask, no longer installed on every run; Linux via Warp's signed apt repo, desktop only), Ghostty (macOS cask; on a Linux desktop Ubuntu's `ghostty` package where apt has one (26.04+), otherwise ghostty.org's install page, as there is no official package), herdr (keeps agent panes alive across detaches/SSH drops inside any terminal; Homebrew formula on macOS, its own SHA-256-checking installer into `~/.local/bin` on Linux) and Wave Terminal (macOS cask plus `fzf`, `fzf-tab`, `zsh-autosuggestions`; on Linux desktops a pinned SHA-256-verified .deb plus a pinned, checksummed `fzf-tab` in `~/.local/share/dotfiles`; `.zshrc` loads them only inside Wave; see [docs/wave-terminal.md](docs/wave-terminal.md)), then iTerm2 and cmux (macOS casks only; cmux needs macOS 14+), kitty (macOS cask; distro apt on Linux desktops), Alacritty (Linux only, distro apt on desktops; Homebrew disabled its cask on 2026-09-01) and Zellij (Homebrew formula; on Linux a pinned static release tarball checked against `zellij_sha256`, into `~/.local/bin`). None is 9 on macOS and 8 on Linux. Why these and not WezTerm, Rio, Tabby and others: [docs/terminals.md](docs/terminals.md), which also lists the pins to refresh. A personal-agents question follows (shared `ask_personal_agents` and `menu_personal_agents` in `shared/setup/common.sh`): Hermes Agent, OpenClaw and ZeroClaw (from agent-orchestrators.com's personal-assistants list), then where they run: **local** (this machine runs it), **client** (it runs on a server; install only the client: Hermes Desktop / OpenClaw.app on macOS, nothing for Hermes or OpenClaw on Linux, `zerocode` for ZeroClaw) or **server** (this machine runs it as a tailnet-only always-on service). `personal_agent_next_steps` prints the per-mode steps (Tailscale Serve, never Funnel or port-forwarding; ZeroClaw's WSS binds 0.0.0.0 so restrict it to `tailscale0`). Installs: Hermes `hermes-agent` formula + `hermes-desktop` cask / its installer on Linux; OpenClaw pinned in `OPENCLAW_VERSION` with `OPENCLAW_BEFORE` (npm `--allow-scripts=openclaw` on macOS, its installer with `OPENCLAW_NO_ONBOARD`/`OPENCLAW_NO_PROMPT`/`npm_config_before` on Linux); ZeroClaw formula on macOS, pinned sha256-checked tarball on Linux. Every (y/n) goes through `is_yes` (Y/yes count), apt runs through `apt_get` (DEBIAN_FRONTEND survives sudo), git through `git_batch` (never prompts), and a dry run on a Mac without Homebrew prints instead of installing it.

Both scripts source `shared/setup/common.sh` (prompt parsing, sudo keepalive, summary, bookmarks file, and the vibe-coding step that clones `git.juntogroups.org/public-repos/vibe-coding` beside this repo and, per menu choice, symlinks only what is missing: Claude Code gets `rules/*.md` in `~/.claude/rules` plus the `looper`, `vibe-orchestrator` and `cloud-escalator` skills, claude-switch goes in `~/.local/bin` unless one is on PATH, and Mistral Vibe gets `vibe-config/skills/*` and `vibe-config/agents/*.toml` in `~/.vibe` (OpenCode's template is copied, not linked). After those links the Claude Code and Vibe choices run vibe-coding's catalog installer, `python3 -I scripts/install.py {claude|vibe} --apply` (`--dry-run` under `DRY_RUN=1`; skipped with a message when the script or python3 is missing), so skills added to its `skills/catalog.json` arrive too. Its links never replace an existing file or link (it prints NEW/OK/SKIP); for Claude Code it also links `~/.claude/CLAUDE.md` and its safety hook when missing and registers that hook in `~/.claude/settings.json`, backing up an existing file first. When the private `sac/agent-config` is already cloned beside this repo, its rules and skills are linked first, so the private version of a shared name wins; it is never cloned by the setup, since that would prompt for credentials). Both setups install the operator tools the helpers call: `autossh` (claude-z tunnels; `install-claude-aliases.sh` skips the tunnels without it), `uv` (the `aws` wrapper), `glab` and `gitleaks` (Linux: apt where packaged, uv's official installer, glab as a next step). Change shared behaviour there, OS-specific package lists in each script. Both have a DFP (Digital Force Protection) menu based on Irregularpedia's Quick DFP guide and Privacy Guides.

OS hardening lives in `macos/harden.sh` and `linux/harden.sh` (alias `harden`). With no arguments they only read and report PASS/FAIL/MANUAL/INFO per control; `--apply` fixes the scriptable ones and re-checks each. macOS controls map to NIST mSCP macOS 27 / CIS levels; anything macOS only honours via a profile or System Settings is reported MANUAL, never claimed. Linux follows CIS Debian 13 / Ubuntu 24.04, KSPP and ssh-audit, writes only `*dotfiles-hardening*` drop-ins, validates sshd/sudoers before they take effect, and deliberately skips settings that break Flatpak, snaps, Docker or IPv6. SSH is only switched to keys-only when `~/.ssh/authorized_keys` exists. The setup scripts call `--apply` and copy FAIL/MANUAL lines into their summary.

---

## Secrets (`secret`: sops + age)

`shared/bin/secret` keeps API keys and `.env` values encrypted in a store (`$SECRETS_DIR`, default `~/Git/secrets`) that belongs in a **private** repo or Syncthing folder, never in this public repo. Values are decrypted only into the one command that needs them.

- **Store:** `devices.txt` (one `name age1…` per device), a generated `.sops.yaml`, and `<profile>.env` files (dotenv; values encrypted, key names readable, so `git diff` stays useful).
- **Device keys:** one standard age X25519 key per device, in the macOS Keychain, the Linux Secret Service (GNOME Keyring/KeePassXC via `secret-tool`), or `~/.config/sops/age/keys.txt` (600) on headless machines. `init` records the backend it used in `~/.config/sops/age/backend`, and falls back to the file if the keyring can't store it.
  - Not Secure Enclave keys: sops 3.13 can't encrypt to `age1tag`/`age1se` recipients without a plugin that only exists for macOS, so Linux devices couldn't add devices or edit.
  - `init` asks `age-keygen` for a classic key (`-pq=false`), because age 1.4 otherwise makes a ~2,000-character post-quantum one. `add-device` also takes a post-quantum `age1pq1…` key (sops 3.13.3 encrypts to both), but a store that mixes kinds is only as quantum-safe as its classic keys; the `age` CLI refuses such a mix.
- **Values never on disk or argv:**
  - the Keychain is written via `security -i` on stdin;
  - `import` and `set` encrypt from stdin;
  - `run` exports in-process and then `exec`s, reading via process substitution because bash writes here-strings to temp files;
  - the one exception is `secret edit`, which uses sops' private temp file.
- **Commands:** `init`, `pubkey`, `devices`, `add-device NAME KEY` (re-encrypts everything), `remove-device NAME` (re-encrypts, then rotate values), `reencrypt`, `import PROFILE FILE`, `set`/`unset PROFILE KEY`, `edit`, `list [PROFILE]` (names only), `get PROFILE KEY`, `run P1[,P2] -- cmd`, `env PROFILE` (for sourced loaders; refuses a terminal), `aws-credentials PROFILE` (AWS `credential_process` JSON; refuses a terminal), `codex-keyring`, `doctor`.
- **New device:** run `secret init` there and share its public key, then run `secret add-device NAME KEY` on a device that can already decrypt.

How each tool should get its credentials:

| Tool | Do this |
|---|---|
| Claude Code, subscription | macOS: nothing (Keychain). Linux: `claude setup-token`, then `secret set ai CLAUDE_CODE_OAUTH_TOKEN`, and start it with `secret run ai -- claude`. |
| Claude Code, API key | `apiKeyHelper: "secret get ai ANTHROPIC_API_KEY"` in `~/.claude/settings.json`. Opt-in only: it outranks the subscription login, so it switches billing to the API. |
| `cc1` / `cc2` / `zq` (private servers) | Nothing: the vLLM servers take no key, and the tunnels use your SSH key. See "Claude Code backends" below. |
| `claude-switch` (legacy, no aliases use it now) | Settings stay in `~/.claude-backends.env`. Tokens move to the profiles `claude` (e.g. `LOCAL_AUTH_TOKEN`), `vibe` (`LITELLM_MASTER_KEY`) and `deepseek` (`DEEPSEEK_API_KEY`), which `claude-switch` overlays when they exist. |
| `claude-switch alibaba` / `alibaba-coding` | `secret set alibaba DASHSCOPE_API_KEY` (pay-as-you-go, Singapore) or `DASHSCOPE_CODING_API_KEY` (Coding Plan, `sk-sp-`). The two keys and endpoints are not interchangeable. |
| `claude-switch deepseek` | `secret set deepseek DEEPSEEK_API_KEY`; `source claude-switch deepseek` points Claude Code at `api.deepseek.com/anthropic` (Flash main, V4 Pro for the opus tier) and `claude-cloud` (or `source claude-switch cloud`) clears it. The `cc-deepseek` aliases are gone; `orca-lanes` has a DeepSeek route. |
| AWS CLI / SDKs | One profile per AWS profile (`aws-irregularchat` with `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`), and in `~/.aws/config` `credential_process = /full/path/shared/bin/secret aws-credentials aws-irregularchat`, so `AWS_PROFILE=…` keeps working with no `~/.aws/credentials`. |
| Codex | `secret codex-keyring` (sets `cli_auth_credentials_store = "keyring"`, with a backup), then log in again. |
| Vibe, OpenCode, AWS, any `.env` | `secret run PROFILE -- tool`. For OpenCode, don't save an account in the app (it outranks env vars). |

Both setup scripts install sops and age (Linux: pinned sops release, checked against its sha256 list) and offer `secret init`. Both `harden.sh` scripts list plaintext credential files with the right migration route for each. `.stignore` keeps `.env` files, keys and backups out of Syncthing: this repo folder is synced, and Syncthing ignores `.gitignore`.

## Claude Code backends

For company workspaces or work-only Macs, read [docs/company-hermes.md](docs/company-hermes.md).
Their private workstation config selects approved local/organization models and
Enterprise Claude; do not run the personal provider catalog installer there.
`setup_work_hermes.py` and `work-ai` maintain that separate setup.

Claude Code is the only coding harness. `shared/zsh/claude-aliases.zsh` defines the launchers:

| Command | Backend |
|---|---|
| `cc` | Anthropic cloud; strips every self-hosted variable for that process |
| `cc1`, `cc2` | Server 1 GLM-5.3-Flash (256K), server 2 gpt-oss-120b (48K), via `claude-z` |
| `ccm <key>`, `ccz` | Any registry chat model with a 40K+ window; first reachable server |
| `zq <key> "prompt"` | Any model directly over its OpenAI API (chat, `translate`, `embed`, the 32K Qwen models) |
| `cc-status` / `claude-z status` | Every model: UP/DOWN, local port, context window |
| `oz …` | Orca lanes on z1 (`OZ_MODEL=2` for server 2) through `orca-lanes`: `--agent claude` read-only, `--agent claude-edit` can edit (Bash denied) |
| `claude-cloud` | Clears self-hosted variables left in this shell by an old `source claude-switch` |

- **Registry:** `shared/llm/models.conf` is the only place a model, port or tunnel target is written. `claude-z` (`shared/bin`, symlinked as `~/.local/bin/claude-z` plus `z1 z2 z2q z2s z2f z2f2 zl`) reads it for tunnels, the Claude Code environment (`claude-z env <key>`) and `zq`. Adding a model means adding a row and a `z<key>` symlink.
- **Tunnels:** launchd jobs `io.zenithflow.tunnel.<ssh-host>` (`shared/launchd/io.zenithflow.tunnel.plist`) run `claude-z tunnel-run <host>`, one autossh per server carrying every model on it. `scripts/install-claude-aliases.sh` installs them, skipping any host this machine has no SSH entry for (no HostName or proxy, and the name doesn't resolve), since launchd would retry it forever. Logs: `~/Library/Logs/zenithflow-tunnel-<host>.log`.
- **Machines differ:** not every Mac reaches the servers. On one without `dl`/`zenithflow` SSH hosts, `cc1`/`cc2`/`zq`/`oz` report the servers DOWN and Paperclip gets only the cloud agent; `cc`, `claude-switch deepseek`/`alibaba` and `orca-lanes` still work. Add the Host blocks and rerun the installer to get the tunnels.
- **What claude-z sets** (for the one `claude` process): base URL, a dummy token, the model, every tier alias and `CLAUDE_CODE_SUBAGENT_MODEL` (so `model: sonnet` agents run on the server), `CLAUDE_CODE_MAX_CONTEXT_TOKENS` from vLLM's `max_model_len`, and below 100K the short system prompt and an output cap of window/6. It refuses windows under 40K: Claude Code's opening prompt is 25–29K (measured).
- **Qwen models** (`nothink` in the registry) have no reasoning parser on the server; `zq` sends `enable_thinking: false` for them only (GLM gets worse with it).
- **`hermes-board-doctor [--board SLUG] [--apply] [--notify TARGET]`** (`shared/bin`): acts on what `hermes kanban diagnostics` only reports. Report-only by default. `--apply`: a card whose assignee is not a profile (`assignees --json` `on_disk: false`, e.g. a planner's invented `developer`) is reassigned when its role maps to exactly one real profile (develop/frontend/backend/engineer/coder → the develop/coder profile; review; plan; research), else left for a person; leaked chat-template tokens are stripped from titles; a blocked card a person answered after the block is unblocked, and pinned with `kanban set-model` first when the answer names a configured provider or model ("try it with z2"), since a worker can't switch its own model. Every change is a card comment; `--notify` posts what still needs a person once via `hermes send`. Exit 1 while something needs a person. Run it from a timer every few minutes per board. Found on a ZenithFlow workstation on 2026-11-17: 24 cards stranded on `developer`/`frontend-developer`, and 8 answered holds still blocked.
- **Cloud Hermes coding board** (Proxmox bot, code in `ai-coding-env`): dispatch is `max_in_progress` 8, 3 per profile, every 10 s; changing it needs a gateway restart that interrupts running cards. Orchestration lessons (healer fault isolation, numbered files by rule, file-area lanes, evidence for reviewer findings, policy-isolated sandboxes): [docs/hermes-coding-board.md](docs/hermes-coding-board.md).
- **Paperclip** (launchd `ing.paperclip.paperclipai`, `127.0.0.1:3100`): agents use the **legacy runner** (`paperclipai agent create --runner legacy`), so they run the real `claude` CLI with the global agents, rules and safety hook. The default Paperclip Runner is its own agent loop, not Claude Code.
  - Agents: `Claude Code Cloud (Opus)` (lead) and `Claude Code z1 (GLM)` (`command: claude`, `env` from `claude-z env 1`, explicit `model`), plus `Hermes GLM (z1)` (explicit `model`, empty `provider`). Heartbeats are off.
  - No z2 agent: gpt-oss posts comments but never marks issues done.
  - `scripts/install-claude-aliases.sh` re-adds the plist PATH that `paperclipai service install` drops.
  - Details: vibe-coding `lessons-learned/self-hosted-claude-code.md`, items 9–13.
- **Hermes:** the CLI and `Hermes.app` (`brew install --cask hermes-desktop`) share `~/.hermes`. Providers `z1`/`z2` point at the tunnel ports (`chat_completions`), z1 is the default, and `h1`/`h2` launch the CLI. The skill `shared/hermes/skills/coding-stack` (linked by `hermes-setup`) teaches it to pick a backend, run `claude-z`, file Paperclip issues, use `oz` and `zq`, and check health. It uses absolute paths because the app starts with a bare PATH. Tested 2026-11-12 with a bare PATH: Hermes had Claude Code on z1 fix a failing test, and completed a Paperclip issue on the z1 agent.
- **`hermes-setup [--apply]`** (`shared/bin`, macOS and Linux; `scripts/install-claude-aliases.sh` runs it with `--apply`): reports PASS/FAIL/MANUAL and, with `--apply`, sets `supports_vision: true` on z1's `glm-5.3-flash` (with a config backup), both write approvals, the `computer_use` and `kanban` toolsets for the `cli` platform (CLI, app and dashboard), `hermes kanban init`, the cua-driver install, its `~/.local/bin/cua-driver` link and (macOS) the `/Applications/CuaDriver.app` link to the driver app Hermes selected, the skill link, and a **fallback chain for every profile** (`shared/hermes/fallback_chain.py`): an empty `fallback_providers` gets the `z1`/`z2` the profile defines, minus its own primary, then `hermes fallback check` (`--live` after apply) proves each entry. Fallback is Hermes's only automatic model switching (on 429, 5xx, auth errors and empty answers); `smart_model_routing` is a leftover wizard key nothing reads. It also warns when a reviewer profile uses the coder's model. It never grants the macOS permissions, installs Linux packages, edits providers, changes an existing chain or replaces a real app in `/Applications`. On a work-only device (`~/.config/ai-policy/device-models.conf`) it leaves the vision setting to `setup_work_hermes.py`. Per-role primaries stay a manual choice: `hermes -p <profile> config set model.default <model>` and `model.provider`.
- **Hermes computer use** (working 2026-11-17; repaired 2026-12-03, see [docs/hermes-computer-use.md](docs/hermes-computer-use.md) for use, checks and fixes): cua-driver 0.52.0 starts its shared daemon only from `/Applications/CuaDriver.app`, while Hermes keeps the app under `~/.hermes/tools`; without the link `hermes computer-use doctor`, `permissions status` and every session with ordinary approvals fail, and only a session with approvals off works. Run `hermes-setup` after a Hermes update. Ask the managed launcher (`~/.local/bin/hermes`): an old Homebrew `hermes` first on `PATH` answered "cua-driver: not installed". Without `supports_vision`, Hermes doesn't know GLM-5.3-Flash can see (it isn't in its catalog), so screenshots went to an auxiliary vision model that isn't configured. On a vision test z1 named the colour of a test image correctly. Accessibility and Screen Recording belong to `CuaDriver.app` (`com.trycua.driver`), not Terminal or Hermes: run `hermes computer-use permissions grant`, then restart a driver that started without them (`pkill -f 'cua-driver serve'`); macOS checks the grant at process start. The "direct ScreenCaptureKit capture" ❌ from `grant` is the optional macOS 26 picker-bypass consent: full-screen and per-window captures worked without it, and repeating `tccutil reset` only drops Screen Recording again. Use z1: Hermes refuses z2 (48K served, 64K minimum). Kanban dispatch runs in the gateway, which Hermes.app starts.
- **Hermes memory:** `memory.write_approval` and `skills.write_approval` are on (`hermes config set … true`): foreground writes ask, background reviews wait in `/memory pending` and `/skills pending`. Set on 2026-11-12 after Hermes, acting as a Paperclip agent, wrote itself a memory entry on re-signing its own Paperclip token to get past an ownership error (removed; backup in `~/.hermes/backups/`). No external memory provider (Honcho) is configured.
- **Bare PATH:** apps and launchd jobs start with `/usr/bin:/bin`, where `python3` is Apple's 3.9. `claude-z`, `oz` and `zq` add their own directory, Homebrew and `~/.local/bin` to PATH, and `zq` uses `parse_intermixed_args` so 3.9 accepts `zq 1 -t 30 "prompt"`.

## Tests

`tests/run.sh` (`-v` prints failing output) checks: every script parses in bash and zsh, the repo `.zshrc` starts silently and re-sources cleanly over old aliases, every `.zsh_*` loads in bash (Linux loader), `dots --lint` is empty, `git wip` refusals and index restore, `git-inventory` detection and redaction, `ssh-doctor` failure paths, the Linux sysctl and SSH-lockout logic against fakes, `harden.sh --check`, and both setup dry runs. It works in a scratch dir with its own git config and never touches `$HOME`. CI (`.github/workflows/tests.yml`) runs it on macOS and Ubuntu on every push, which is the only place `linux/harden.sh --check` and the Linux setup run on real Linux. Run it before pushing; add a test (and see it fail on the broken code) when you fix a bug.

## Workstation tools (git, SSH, tmux, Tailscale)

| Tool | Where | Does |
|---|---|---|
| `git-inventory` / `git inventory` | `shared/bin/git-inventory` | Per repository under `~/Git` and `~/Code`: commits on no remote (per branch), stashes, uncommitted files per checkout incl. linked worktrees anywhere, remotes (credentials redacted). Read-only (`GIT_OPTIONAL_LOCKS=0`). `--attention`, `--fetch`, `--ignored`, `--json FILE` (mode 600). Exit 1 if anything needs attention. Run before migrating or wiping a machine. |
| `storage-cleanup` | `shared/bin/storage-cleanup` | macOS and Linux. Dry run by default; `--apply` cleans through each tool's own command: npm, npx (skipped while anything runs from it, e.g. MCP servers), `pnpm store prune`, yarn 1, `uv cache prune`, `pip cache purge`, `brew cleanup` (with `HOMEBREW_NO_AUTOREMOVE`, previewed with `--dry-run`), `go clean -cache`, node-gyp, Xcode DerivedData. Opt-in: `--node-modules [DAYS]` (≥1, default 14; under `~/Git`/`~/Code` or `--root`), `--playwright`, `--updaters` (Sparkle downloads older than 2 days), `--docker` (local daemon only; dangling images + build cache older than 7 days), `--trash`, `--system` (Linux apt cache + `journalctl --rotate --vacuum-time=14d`, sudo); `--all` = all but `--system`; `--only a,b`. All deletes go through `remove()`, which refuses symlinks, mount points, other filesystems, `$HOME` and its top-level folders, `~/.claude`/`.ssh`/`.config`, and iCloud/`~/Library/CloudStorage`, and reports every file it could not remove (exit 1). A node_modules needs a sibling `package.json`, hidden folders and `~/Library` are not scanned, and it is kept when git tracks it, it holds a git clone, a running process uses the project, anything in it or its project changed within DAYS, or anything is unreadable. Review lists models, emulators, Xcode archives/DeviceSupport, Photos, device backups, cargo/Gradle/Yarn 2+/Bun/CocoaPods caches, other pnpm-major stores and Time Machine local snapshots, never deleting them; `--top` sizes `$HOME` folders. Lessons behind these rules: tw93/Mole issues #823, #1427, #1552, #1870; npkill #9, #81. |
| `git wip [msg]` | `shared/bin/git-wip` | `add -A`, commit `wip: …`, push. Refuses (and restores the index exactly) when staged names look like secrets (.env, keys, keystores) or added lines contain AWS/GitHub/GitLab/Slack/Anthropic/OpenAI/PEM shapes. Hooks run. `--dry-run`, `--no-push`. |
| `shared/.gitconfig` | included last from `~/.gitconfig` | Aliases `wip`/`inventory`, per-forge identity via `includeIf hasconfig:remote.*.url` (`~/.gitconfig-github`, `~/.gitconfig-gitlab`), LFS. No identity, credential helpers or paths: those stay machine-local. |
| `git_sign_setup [key.pub]` | `.zsh_git` | SSH commit/tag signing + `allowed_signers`. |
| `shared/ssh/config.template` | copied to `~/.ssh/config` only if absent | `Include ~/.ssh/config.d/*.conf`, `IgnoreUnknown UseKeychain` first (Linux), `ForwardAgent no`, keep-alives, ControlMaster sockets in `~/.ssh/sockets/%C`. |
| `ssh-doctor [host]` | `.zsh_network` | Permissions as ssh enforces them, config parses, agent has keys, `IdentitiesOnly yes` with missing IdentityFile; with a host, resolved settings + key-only login test. `SSH_DOCTOR_CONFIG=file` checks another config. |
| `ts-expiry [days]` | `.zsh_network` | This machine's and peers' Tailscale key expiry (online/offline, last seen). Finds the CLI inside Tailscale.app too. |
| `ai-policy` | `shared/bin/ai-policy`, `shared/ai-policy/policy.json` | Which AI vendors/services each project may use (Alibaba is denied for IrregularChat and ZenithFlow). Enforced by a Claude Code hook, `orca-lanes` and an OpenCode plugin; `ai-policy install` sets them up, `scan` checks a repo. See `docs/ai-policy.md`. |
| `orca-lanes` | `shared/bin/orca-lanes` | Orca 0.2.25's lane verbs with extra adapters: `claude-edit` (acceptEdits), `alibaba` (Claude Code on Alibaba Model Studio: Qwen, Kimi, GLM, DeepSeek), `deepseek` (Claude Code on DeepSeek), `dsh`, `opencode`, `vibe`. Refuses other Orca versions. Probe results and where it fits: `docs/orca-lanes.md`. |
| `tm [name]` | `.zsh_utils` | `tmux new -A -s main`; config in `shared/tmux/.tmux.conf` (copied only if absent). tmux and mosh are installed by both setup scripts. |

Both setup scripts run `setup_shell_tools` (in `shared/setup/common.sh`) for the SSH/tmux/git pieces; both `harden.sh` scripts report backups (Time Machine age on macOS; scheduled restic/borg/Timeshift/… on Linux, reported as INFO since recency needs the tool's credentials).

## Finding commands (`dots`)

`dots` (in `shared/zsh/.zsh_functions`) indexes every function and alias in the loaded `~/.zsh_*` files plus `claude-aliases.zsh`, straight from the source, so it never goes stale:

| Command | Does |
|---|---|
| `dots` | overview and categories (one per file: shell, git, docker, files, encryption, network, ...) |
| `dots <words>` | search names, alias targets and descriptions (all words must match) |
| `dots -s <name>` | description, usage, file:line and the loaded source; Tab completes names with descriptions |
| `dots -c <category>` / `dots -l` | list a category / everything |
| `dots -i` | fzf picker; Enter puts the command on the prompt |
| `dots --lint` | commands with no description (keep this empty, except `claude-aliases.zsh`) |

Conventions it relies on (keep them when adding code):
- Every user-facing function gets a one-line `# description` directly above it; aliases get a trailing `# description` (an alias to a documented function inherits its description). The first comment line is the summary; section banners (`# -----`) and short headings ("Git aliases") are ignored.
- Names starting with `_` are internal and hidden; functions nested in other functions are skipped.
- Don't shadow real commands except deliberate wrappers (`ls`, `grep`, `du`, `df`, `mkdir`). `reset` and `pyenv` were removed for that reason (`reset_file`, `venv`); `gs` (git status) still hides Ghostscript, so code calls `command gs`.
- These files are also sourced by bash on Linux: keep syntax bash-compatible or guard zsh-only parts with `[[ -n "$ZSH_VERSION" ]]` and `eval`.

## Related Docs

| File | What it covers |
|---|---|
| `ansible/USAGE_GUIDE.md` | Step-by-step playbook invocations + troubleshooting |
| `ansible/ANSIBLE_REVIEW_AND_PLAN.md` | Architecture notes |
| `ansible/SERVICE_AUDIT.md`, `SERVICE_STATUS_AUDIT.md` | Service-by-service state |
| `ansible/DOCKER_COMPOSE_FIX.md` | Compose-specific incident history |
| `docs/model-providers.md` | Every model route (Codex, Lumo, Beam, DeepSeek, OpenCode, local, Mistral): where the credential lives, giving a server its own access |
| `docs/hermes-computer-use.md` | Hermes computer use: using it, the three checks, a fix per symptom, and what Claude Code has instead |
| `docs/terminals.md` | Terminals in the setup menus: versions, install sources, and why others were left out (checked 2026-12-09) |
| `docs/wave-terminal.md` | Optional Wave install, encrypted AI credentials, and launch widgets for local commands and remote Hermes |
| `docs/hermes-coding-board.md` | Cloud Hermes coding board: dispatch sizing and orchestration lessons (2026-11-19/20) |
| `docs/` | Older guides — sift for relevance, some are stale |

## Cross-References

- Claude skill: `~/.claude/skills/host-upgrades/SKILL.md` — invoke this skill when about to run ansible against a host
- Global rule: `~/.claude/rules/remote-ops-safety.md` — ARP test, IPv6 LLA SSH, multi-VPN routing
- Global rule: `~/.claude/rules/docker-ops.md` — IPAM all-or-none, restart vs up -d
- Sibling tooling: `~/Git/ai-coding-env/scripts/` — SSH-driven ops for the colo fleet (separate from this ansible)

### proxmox-main guards (restored 2026-12-19)

- `docker_compose_update` refuses to run there (it ignores the curated list); use `allservices`.
- `allservices` updates services with `enabled: true` and no `mass_update: false`. The rest have their own upgrade path, given in each entry's `upgrade` field.
- `docker_pull` skips `docker system prune --volumes` there; `privacy_security_config` (UFW) is skipped there.
- `security` no longer runs SSH hardening or fail2ban; ask for `ssh_hardening` / `hardening` explicitly.
- `--tags services_drift_check` deploys the daily drift check and the inventory it compares against. Re-run it after editing the service list.
