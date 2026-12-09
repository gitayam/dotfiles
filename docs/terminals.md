# Terminals offered by the setup scripts

Both setup scripts ask a terminals question after the coding menu. Enter picks None.
This page records why each terminal is in or out, and where each install comes from.

Checked on 2026-12-09. Versions and dates come from each project's GitHub releases (or
its own release feed). Homebrew data comes from formulae.brew.sh. Distro versions come
from sources.debian.org and Launchpad.

## In the menus

| Terminal | macOS | Linux (Debian/Ubuntu) | Why it is offered |
|---|---|---|---|
| Warp | `warp` cask | Warp's signed apt repo (desktop only) | The owner's pick. Agent features are built in. |
| Ghostty | `ghostty` cask | Ubuntu's `ghostty` package where apt has one (26.04+). Otherwise a next step with the install page. | Fast and native, with splits. Its config is reused by cmux. |
| herdr | `herdr` formula | herdr's own SHA-256-checking installer, into `~/.local/bin` | Not a terminal. It keeps agent panes alive across detaches and SSH drops. |
| Wave Terminal | `wave` cask, plus zsh completion formulae | Pinned .deb with a recorded SHA-256 (desktop only) | The owner's pick. See [wave-terminal.md](wave-terminal.md). |
| iTerm2 (new, macOS only) | `iterm2` cask | none | The most complete native macOS terminal. Native tmux (`tmux -CC`), a Python API, triggers and an optional AI plugin. Release 3.7.9 on 2026-11-20. |
| kitty (new) | `kitty` cask | distro `kitty` (desktop only) | GPU-rendered, with splits and layouts. Remote control and kittens make it scriptable, and it has its own graphics and keyboard protocols. Release 0.51.1 on 2026-11-23. |
| cmux (new, macOS only) | `cmux` cask | none (macOS 14+ only) | Built for coding agents on libghostty. Vertical tabs, attention rings fed by OSC 9/99/777 and `cmux notify`, a scriptable browser pane, and layout restore. Release 0.65.2.2 on 2026-10-27. |
| Zellij (new) | `zellij` formula | Pinned musl release tarball with a recorded SHA-256, into `~/.local/bin` | A multiplexer that runs in any terminal and over SSH. Layouts, floating panes, session resurrection, WASM plugins and an opt-in web client. Release 0.46.1 on 2026-11-24. |
| Alacritty (new, Linux only) | none: Homebrew disabled the cask on 2026-09-01 (it fails Gatekeeper) | distro `alacritty` (desktop only) | A minimal, fast GPU terminal that pairs with Zellij or tmux. Release 0.17.0 on 2026-04-06. |

Distro versions, as of the check date:

| Package | Ubuntu 24.04 | Ubuntu 26.04 | Debian 13 |
|---|---|---|---|
| `kitty` | 0.32.2 | 0.45.0 | 0.41.1 |
| `alacritty` | 0.13.2 | 0.16.1 | 0.15.1 |
| `ghostty` | none | 1.3.0 | none |

All of these lag upstream, and Ubuntu 24.04's kitty is the oldest. The distro package
was still chosen. It meets the source order in CLAUDE.md, it is signed by the distro and
updated with the system, and the features the menu describes are present in each of
these versions. kitty's own installer goes to `~/.local/kitty.app` and leaves the PATH
links and desktop entry to the user. It is documented as `curl | sh`, and its page does
not say whether it verifies checksums.

Pins to refresh (Linux): `ZELLIJ_VERSION` and its two tarball digests in
`linux/initial_linux_setup.sh`. The digests are the GitHub release asset digests.
They were re-checked by downloading both tarballs. The binary inside each one matched
the project's `.sha256sum` file.

## Considered and left out

| Terminal | Latest release | License | macOS path | Linux path | Why it is out |
|---|---|---|---|---|---|
| WezTerm | Last stable 20240203-110809; nightly only since then (2026-11-23). Commits are still daily. | MIT | `wezterm` cask (2024 build); `wezterm@nightly` has no checksum | apt.fury.io/wez (stable 2024 or nightly) | It has had no stable release for almost two years. The only current builds are unversioned nightlies that can't be pinned. Revisit when it ships a new stable release. |
| Rio | 0.5.32 (2026-11-15) | MIT | `rio` cask | GitHub .deb files (X11 and Wayland) plus `checksums.txt` | Still pre-1.0, with a much smaller community (about 7.8k stars). kitty and Ghostty already cover GPU rendering and splits. |
| Tabby | 1.0.238 (2026-10-07) | MIT | `tabby` cask | GitHub .deb | An Electron app whose strength is SSH and serial profiles. Wave already fills the Electron slot. |
| Contour | 0.8.0.9335 (2026-10-23) | Apache-2.0 | `contour` cask | GitHub .deb for Ubuntu 26.04 only | A small project (about 3k stars), and its Linux build covers one release. |
| foot | 1.28.0 (Debian sid) | MIT | none | distro `foot` | Wayland only. Fine if you want it: `apt install foot`. |
| Ptyxis, GNOME Console, Konsole | Ptyxis 50.1, Console 51.0, Konsole 26.08.3 (Debian sid) | GPL | none | distro | Each one is the desktop's default terminal and is already installed with it. |
| Superset | desktop-v2.0.16 (2026-12-08) | MIT | no Homebrew cask | none | A workspace for many agents, not a terminal. It belongs in the coding menu, if anywhere. |
| Alacritty on macOS | 0.17.0 | Apache-2.0 | cask disabled (`fails_gatekeeper_check`, 2026-09-01) | n/a | No install path that meets the repo's rules. |

## Feature notes

| | GPU | Splits/tabs | Scripting | Agent-relevant |
|---|---|---|---|---|
| Warp | yes | yes | workflows, MCP | built-in agents |
| Ghostty | yes (Metal/OpenGL) | yes | config; libghostty | desktop notifications (OSC 9/777) |
| Wave | yes (Electron/WebGL) | block layout | `wsh`, widgets | AI blocks, remote connections |
| iTerm2 | yes (Metal) | yes, plus tmux -CC | Python API, triggers | AI plugin (opt-in), notifications |
| kitty | yes (OpenGL) | layouts, tabs | remote control, kittens (Python) | OSC 99 notifications, graphics protocol |
| cmux | via libghostty | vertical tabs, panes | `cmux` CLI, browser API | attention rings and notifications built for agents |
| Zellij | n/a (runs in a terminal) | panes, floating panes, tabs | layouts (KDL), WASM plugins, CLI actions | sessions survive disconnects; web client |
| Alacritty | yes (OpenGL) | none (use Zellij or tmux) | TOML config, IPC | none |

## Sources

- Ghostty: https://github.com/ghostty-org/ghostty (tag v1.4.0), https://ghostty.org/docs/install/binary
- iTerm2: https://iterm2.com/appcasts/final_modern.xml, https://formulae.brew.sh/cask/iterm2
- kitty: https://github.com/kovidgoyal/kitty/releases, https://sw.kovidgoyal.net/kitty/binary/
- cmux: https://github.com/manaflow-ai/cmux (LICENSE, releases), https://formulae.brew.sh/cask/cmux
- Zellij: https://github.com/zellij-org/zellij/releases/tag/v0.46.1, https://formulae.brew.sh/formula/zellij
- Alacritty: https://github.com/alacritty/alacritty/releases, https://formulae.brew.sh/cask/alacritty (disabled)
- WezTerm: https://github.com/wezterm/wezterm/releases, https://wezterm.org/install/linux.html
- Rio: https://github.com/raphamorim/rio/releases
- Tabby: https://github.com/Eugeny/tabby/releases
- Contour: https://github.com/contour-terminal/contour/releases
- Warp: https://github.com/warpdotdev/Warp, https://formulae.brew.sh/cask/warp
- Wave: https://github.com/wavetermdev/waveterm/releases
- herdr: https://github.com/herdrdev/herdr/releases
- Superset: https://github.com/superset-sh/superset/releases
- Distro versions: https://sources.debian.org/ (kitty, rust-alacritty, foot, ptyxis,
  gnome-console, konsole), Launchpad's published sources for noble and resolute (kitty,
  rust-alacritty, ghostty)
- Overviews: https://cmux.com/compare/best-terminal-for-ai-coding-agents,
  https://www.warp.dev/articles/best-terminal-for-ai-coding-agents (both from vendors)
