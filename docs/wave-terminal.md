# Wave Terminal setup

Choose **Wave Terminal** in the terminal menu of the [macOS bootstrap](../macos/initial_macos_setup.sh) or the [Debian/Ubuntu bootstrap](../linux/initial_linux_setup.sh). The macOS installer uses the `wave` Homebrew cask. The Linux installer uses a pinned, SHA-256-verified package on amd64 and arm64 and respects the desktop-app choice. `DRY_RUN=1` previews the bootstrap. Run `wsh wavepath config` in a local Wave terminal to find the active config directory, usually `~/.config/waveterm`. [Wave installation](https://www.waveterm.dev/download)

## Tab completion and inline suggestions

Choosing Wave in either bootstrap installs `fzf`, `fzf-tab`, and `zsh-autosuggestions`.

- **macOS** installs all three through Homebrew and loads the plugins from that Homebrew installation.
- **Debian/Ubuntu** installs `fzf` and `zsh-autosuggestions` through apt, then installs a checksum-verified `fzf-tab` release under `$XDG_DATA_HOME/dotfiles` if `XDG_DATA_HOME` is absolute, or `~/.local/share/dotfiles` otherwise.

Open a fresh Wave terminal block running zsh with the dotfiles' shell config. If you keep a custom `~/.zshrc`, copy the Wave completion block from the [shared zsh config](../shared/zsh/.zshrc) after `compinit` and before syntax highlighting.

Try typing `git branch ` in a repository and pressing **Tab**. Type part of a branch name to filter, use **Tab** or the arrow keys to move through results, and press **Enter** to insert the selection. Start typing a recent command and press **Right Arrow** to accept its inline history suggestion. Each Wave SSH connection uses the shell configuration and completions on its remote host. [fzf-tab](https://github.com/Aloxaf/fzf-tab) · [zsh-autosuggestions](https://github.com/zsh-users/zsh-autosuggestions) · [Wave connections](https://docs.waveterm.dev/connections)

## Wave AI

Merge a mode into `waveai.json` using the provider's full chat endpoint and exact model ID. For an OpenAI-compatible chat provider, use `openai-chat` and reference the key by its exact name in Wave's encrypted secret store. [Wave AI modes](https://docs.waveterm.dev/waveai-modes)

```json
{
  "team-chat": {
    "display:name": "Team model",
    "ai:provider": "custom",
    "ai:apitype": "openai-chat",
    "ai:endpoint": "https://inference.example.net/v1/chat/completions",
    "ai:model": "replace-with-served-model-id",
    "ai:apitokensecretname": "TEAM_INFERENCE_KEY"
  }
}
```

- Add `TEAM_INFERENCE_KEY` in **Settings → Secrets**. Use `wsh secret list` in a local Wave terminal to check names without printing values. A missing-or-empty error means the active mode could not resolve its named entry. A valid provider key elsewhere on the machine still needs to be imported into Wave. [Wave Secrets](https://docs.waveterm.dev/secrets)
- To choose a default, set `"waveai:defaultmode": "team-chat"` in `settings.json`. `"waveai:showcloudmodes": false` hides Wave's hosted modes in the picker. A tab can remember its own mode, so start a new chat and confirm the picker shows the intended model. Offer only providers approved for the workspaces that use this global picker. [Wave AI settings](https://docs.waveterm.dev/waveai-modes#global-wave-ai-settings)
- Test a short streamed reply and a follow-up in the same conversation before adding a mode to the picker. A model-list check and a first reply can pass while the second turn fails. Pin the served model ID after testing. For example, `mistral-large-latest` moved to Large 4, which sends structured content chunks that Wave 0.14.5 skips because its decoder expects strings. Mistral Small 4 (`mistral-small-2603`) passed two turns with plain-text chunks. Test any extra file or tool capabilities before enabling them. [Wave 0.14.5 streaming decoder](https://github.com/wavetermdev/waveterm/blob/v0.14.5/pkg/aiusechat/openaichat/openaichat-backend.go#L143-L168), [Mistral reasoning and response formats](https://docs.mistral.ai/inference/conversations/reasoning)

## Terminal widgets and Hermes

Put command widgets in `widgets.json`. Explicitly set `"cmd:shell": false` when supplying `cmd:args`. Wave 0.14.5 uses shell mode when that key is omitted and ignores the argument array in that mode. This is how a widget meant to run a Python script opened at `>>>`. After an edit, open a fresh widget block so Wave copies the new command metadata. [Wave 0.14.5 command launcher](https://github.com/wavetermdev/waveterm/blob/v0.14.5/pkg/blockcontroller/shellcontroller.go#L721-L745)

```json
{
  "git-version": {
    "label": "Git version",
    "icon": "code-branch",
    "blockdef": {
      "meta": {
        "view": "term",
        "controller": "cmd",
        "cmd": "/usr/bin/git",
        "cmd:args": ["--version"],
        "cmd:shell": false,
        "cmd:runonce": true
      }
    }
  }
}
```

For remote Hermes, point the widget at a workstation launcher for the existing authenticated dashboard or interactive SSH session. Verify the launcher outside Wave first, then verify the remote profile and a reply in a new session. Check the live Hermes config for the primary, fallback, and selectable providers. A local `hermes chat` process pointed at an inference endpoint still uses the workstation's Hermes profile, tools, and session history.

## Shared and workstation-specific configuration

Share installation, examples, and verified setup steps in this repo. Keep live endpoints, SSH configuration, encrypted Wave state, API keys, and private launchers in the workstation's own setup. Install Wave without changing its AI default automatically.

For a workstation that already has an encrypted credential source, a private sync helper can populate Wave from a local Wave terminal. Wave 0.14.5's `wsh secret set` takes the value as a command-line argument, so use the Secrets UI for manual entry. Any automated importer should transfer values without putting them in argv or output, preserve unrelated entries, and verify both read-back and encrypted persistence. Give `"cmd:jwt": true` only to the widget that needs the Wave session to perform the import. [Wave widget metadata](https://docs.waveterm.dev/customwidgets)
