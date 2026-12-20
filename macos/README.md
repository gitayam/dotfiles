# Shell Configuration Files

This directory contains a modular shell configuration for ZSH that separates functionality into dedicated files for better organization and maintainability.

## Files Structure

- `.zshrc` - Main shell configuration file that loads all modular files
- `.zsh_aliases` - Basic shell aliases for common commands
- `.zsh_functions` - General utility functions for file operations
- `.zsh_git` - Git-related functions and aliases
- `.zsh_apps` - Application launcher functions
- `.zsh_network` - Network-related utilities
- `.zsh_transfer` - File transfer utilities
- `.zsh_security` - Security-related functions (encryption, virus scanning)
- `.zsh_utils` - Miscellaneous utility functions
- `.zsh_docker` - Docker-related aliases and functions

## Installation

1. Copy these files to your home directory
2. Run the `check_zsh_config.sh` script to verify that all files are properly set up
3. Source your `.zshrc` file: `source ~/.zshrc`

## iPhone Mirroring

The shared Claude and Codex installers already include `iphone-use`. To check
those links, add local Hermes or install just this skill, run the helper from
the dotfiles root on a Mac. Choose only the clients you use. It reads a trusted
sibling [vibe-coding](https://git.juntogroups.org/public-repos/vibe-coding)
checkout by default. Pass `--source /path/to/vibe-coding` if it lives elsewhere.

```sh
python3 -I macos/iphone_skill.py claude codex hermes
# Review the source and destinations before applying.
python3 -I macos/iphone_skill.py claude codex hermes --apply
python3 -I macos/iphone_skill.py claude codex hermes
```

Expect `OK` for each selected link on the last run. The helper uses
`~/.claude/skills`, `~/.agents/skills` and `~/.hermes/skills/apple`, honoring
`CLAUDE_HOME`, `AGENTS_HOME` and `HERMES_HOME`. It checks for an existing
Codex copy under `CODEX_HOME` (default `~/.codex`). Use local profiles only.
A conflicting directory, foreign link or broken link stops the batch before
creation. Review the existing copy before choosing a source. Linux skips this step.

Start a fresh client session and check skill discovery. The helper only links
instructions. Pairing, MCP registration and Mac permissions are separate,
owner-controlled steps. See `skills/iphone-use/references/mac.md` in the shared
checkout and the [setup lessons](../docs/LESSONS_LEARNED.md#iphone-mirroring).

## Maintenance

- To add new functionality, add it to the appropriate modular file
- Run the `check_zsh_config.sh` script periodically to ensure your configuration is up to date

## Helper Scripts

- `check_zsh_config.sh` - Verifies that all modular files are properly set up
- `initial_macos_setup.sh` - New-Mac bootstrap (re-runnable; every list defaults to None; `--installed` shows what is already installed and changes nothing; `DRY_RUN=1` previews installs). Linux: `linux/initial_linux_setup.sh`