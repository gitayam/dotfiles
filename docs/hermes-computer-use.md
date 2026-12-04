# Hermes computer use: using it, checking it, fixing it

Hermes can drive the desktop of the machine its gateway runs on: read a window's
accessibility tree, take a screenshot, click, type. It does this through
[`cua-driver`](https://github.com/trycua/cua), which Hermes installs and pins itself.
This page is for the Mac setup in this repository (personal and work-only). Hermes's own
page is `website/docs/user-guide/features/computer-use.md` in its checkout.

Measured on Hermes 0.23.6 with cua-driver 0.52.0 on macOS 27, 2026-12-03. Re-check a
version before relying on a sentence that names one.

## Use it

```bash
hermes -t computer_use chat          # one session with the toolset on
```

`hermes-setup --apply` turns the `computer_use` toolset on for the `cli` platform (the
CLI, Hermes.app and the dashboard), so a plain `hermes chat` or a chat in the app has it
too. Ask for something concrete: "capture Finder and tell me which folder is open",
"open Notes and write a line". Captures of one app (`app="Finder"`) cost far less than
the whole screen.

Three things decide what a session may do:

| Setting | Effect |
|---|---|
| `approvals.mode: off`, `--yolo` or `/yolo` | The driver runs **unrestricted**: no prompt before a click or keystroke. Hermes starts a private driver for the session. Its own page advises this only where you accept the full compromise of the accounts on screen |
| Ordinary approvals (the default) | Each click, keystroke, drag or scroll asks first. Uses the driver's shared daemon |
| `computer_use.permission_mode: bounded` with a manifest | A reviewed list of apps and tools, approved once at launch; anything else fails closed |

The model needs to read images for screenshot captures (`supports_vision: true` on the
model, or an auxiliary vision model). A text-only model still works on the accessibility
tree (`mode="ax"`), more slowly and blind to anything an app draws itself.

Unattended runs (board workers, cron, `hermes -z`) refuse clicks and typing when nobody
can answer the approval, unless approvals are off for that profile. Captures still work.

## Check it

```bash
hermes-setup                               # this repository's check; changes nothing
hermes computer-use status                 # driver selected, "Runtime contract ready"
hermes computer-use permissions status     # Accessibility, Screen Recording
hermes computer-use doctor                 # the driver's own check list; exit 0 is healthy
```

A healthy Mac prints `PASS  /Applications/CuaDriver.app → current driver app` and
`PASS  CuaDriver has Accessibility and Screen Recording` from `hermes-setup`, two ✅
from `permissions status`, and `ok` from `doctor`.

## Fix it

Run `hermes-setup` first; it names most of these. `hermes-setup --apply` repairs the
ones a script can.

| What you see | Cause | Fix |
|---|---|---|
| `doctor`: `cua-driver mcp produced no response for 'initialize'`, mentioning `/Applications/CuaDriver.app`; `permissions status` shows `•` and exits 1; `cua-driver permissions status --json` says the app "isn't installed in Applications" | The driver starts its shared daemon from `/Applications/CuaDriver.app` and nowhere else. Hermes keeps the app under `~/.hermes/tools/cua-driver-<version>-…/` and makes no link | `hermes-setup --apply` links `/Applications/CuaDriver.app` to the app Hermes selected. By hand: `ln -sfn <that app> /Applications/CuaDriver.app` |
| The same, after a Hermes update | The update installed a newer driver; the link still names the old build | On a work Mac with the repair job installed (`scripts/setup_work_heal.py`, see [company-hermes.md](company-hermes.md)) the link is repointed within ten minutes. Otherwise `hermes-setup` fails with "points at another driver build"; `--apply` repoints it. Stop a shared daemon of the old build when no session uses it: `pkill -f 'cua-driver serve$'` |
| `permissions status` shows ❌ | macOS has not granted the driver | `hermes computer-use permissions grant`, switch **CuaDriver** on under Accessibility and under Screen & System Audio Recording, then restart a driver that started before the grant |
| System Settings shows CuaDriver on, the status still says ❌ | A grant written for an older signing identity | `tccutil reset Accessibility com.trycua.driver; tccutil reset ScreenCapture com.trycua.driver`, then grant again |
| `cua-driver: not installed`, while `hermes pm doctor` lists it | Two `hermes` on `PATH`: an old Homebrew formula ahead of the managed install | `which -a hermes`. Use the managed one (`~/.local/bin/hermes`). To remove the formula, keep its dependencies and read what would go before letting it: `HOMEBREW_NO_AUTOREMOVE=1 brew uninstall hermes-agent`, then `brew autoremove --dry-run`. A plain `brew uninstall` removes the formula's unused dependencies with it; on 2026-12-03 that took Node, which the Paperclip service was running on (see [company-hermes.md](company-hermes.md)) |
| `computer_use backend unavailable: cua-driver is not installed` | The download failed or was skipped | `hermes computer-use install` |
| The model never calls the tool | The toolset is off for this platform, or the session is older than the change | `hermes tools list --platform cli`; `hermes tools enable --platform cli computer_use`; start a new session |
| Works in your own chat, refused in a board worker | Nobody can answer the approval, or the role's model reads no images | By design. Give the role a model that reads images and decide its approvals deliberately, or keep desktop work in an attended session |
| A click does nothing | A dialog you did not see holds the input, or the element numbers are from an older capture | Capture again, then act |

What a grant belongs to: Accessibility and Screen Recording are given to the driver's
own identity (`com.trycua.driver`), not to the terminal or to Hermes. macOS matches a
grant by bundle identifier and signing team, so one grant covers every release of the
driver: a new driver version alone does not need a new grant.

## What went wrong on 2026-12-03, and how it was found

Computer use had worked on 2026-11-17. A Hermes update four days later brought driver
0.52.0, which moved the shared daemon to `/Applications/CuaDriver.app`. Nothing used
computer use for sixteen days, so nothing failed where a person would see it.

1. `hermes computer-use status` said "not installed". That answer came from an old
   Homebrew `hermes` that was first on `PATH`; the managed launcher said "installed,
   Runtime contract ready". The first finding was the tool's mistake, not the system's.
2. `hermes computer-use doctor` failed and `permissions status` could not say whether
   the grants existed. The driver's own `permissions status --json` gave the reason in
   one line: the app is missing from `/Applications`.
3. The grants were intact: the system privacy database held both rows from
   2026-11-17, and the old and new driver builds have the same designated requirement
   (`codesign -d -r-`).
4. Starting the driver the way Hermes's private mode does (through the tools copy, on
   a private socket) and asking for its health report passed Accessibility, Screen
   Recording and accessibility-tree access. So sessions with approvals off still
   worked, and only the shared daemon was broken: the diagnostics and every session
   with ordinary approvals.
5. One symbolic link fixed it: `permissions status` went from unknown (exit 1) to two
   ✅ (exit 0), `doctor` from no answer to `ok`. A capture from an attended session
   confirmed it end to end.

`hermes-setup` now checks the link, follows the driver Hermes selected rather than the
newest folder, and leaves a real app in `/Applications` alone.

The same evening the link was pointed at the old build on purpose: the repair job's
script named the fault without changing it in report mode, repointed it with `--apply`,
and `doctor` answered `ok` again.

## Claude Code on the same Mac: is there an equivalent fault?

No. Claude Code's computer use is built differently, so the missing-app fault cannot
occur there; it has its own, different, ways to be unavailable. Checked 2026-12-03 on
Claude Code 2.1.331 against its documentation
(<https://code.claude.com/docs/en/computer-use.md>).

| | Hermes | Claude Code (terminal) |
|---|---|---|
| What drives the desktop | `cua-driver`, a separate signed app Hermes installs | A built-in MCP server named `computer-use`; no helper app or fixed path is documented |
| Turned on by | The `computer_use` toolset | `/mcp` → `computer-use` → Enable, per project; off by default |
| Who holds the macOS grants | `com.trycua.driver` | The terminal app is the one the troubleshooting names for Screen Recording |
| Unattended use | Captures only, unless approvals are off | Not supported in `-p` mode; one session holds the machine at a time |
| Who can have it | Any tool-calling model | A research preview for Pro, Max and Ultra plans signed in through claude.ai; not Team or Enterprise, not Bedrock, Vertex or Foundry |

What to check when it is missing or failing, in this order:

1. `/status`: the plan and sign-in. On a Team or Enterprise account the documentation
   says the server is not offered, and no local repair changes that.
2. `/mcp`: whether `computer-use` is listed and enabled for this project.
3. System Settings → Privacy & Security: the terminal app under Screen Recording and
   Accessibility. After a change, quit Claude Code fully and start a new session.
4. "In use by another Claude session": one session holds a lock from first use until
   it exits. End that session.

On the work-only Mac this was checked on, the account is an Enterprise one, the server
is enabled in no project, and the terminal and the Claude desktop app both hold
Accessibility and Screen Recording. So nothing there is broken; by the documentation
it is not available on that plan. Whether `/mcp` lists it was not looked at from inside
a session.

## What this does not show

- A click or keystroke was not exercised in the check above, only captures and the
  driver's health report.
- The link was tested as a symbolic link to the tools copy. A copy made by the
  driver's own installer is left alone and was not tested beside Hermes's pin.
- Nothing here was run on Linux or Windows; their requirements are on Hermes's page.
