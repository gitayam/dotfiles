#!/usr/bin/env bash
# Regression tests for the dotfiles: syntax, shell startup, dots, git-wip,
# git-inventory, storage-cleanup, ssh-doctor, harden.sh logic and the setup dry runs.
# Runs on macOS (bash 3.2 compatible) and Linux; CI runs it on both.
#
#   tests/run.sh            all tests
#   tests/run.sh -v         also print each failing test's output
#
# Every test works in a scratch directory; nothing in $HOME is touched.

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERBOSE=0; [[ "${1:-}" == "-v" ]] && VERBOSE=1
WORK=$(mktemp -d "${TMPDIR:-/tmp}/dotfiles-tests.XXXXXX")
PASSED=0; FAILED=0; FAILURES=()
OS=$(uname -s)
export GIT_AUTHOR_NAME=test GIT_AUTHOR_EMAIL=test@example.invalid
export GIT_COMMITTER_NAME=test GIT_COMMITTER_EMAIL=test@example.invalid
# A scratch global git config: tests never read or write your ~/.gitconfig
export GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 GIT_CONFIG_GLOBAL="$WORK/gitconfig"
printf '[init]\n\tdefaultBranch = main\n' > "$GIT_CONFIG_GLOBAL"

# check <name> <command...>: passes when the command exits 0
check() {
  local name="$1"; shift
  local out
  if out=$("$@" 2>&1); then
    PASSED=$((PASSED + 1)); printf 'ok    %s\n' "$name"
  else
    FAILED=$((FAILED + 1)); FAILURES+=("$name"); printf 'FAIL  %s\n' "$name"
    [[ $VERBOSE -eq 1 ]] && printf '%s\n' "$out" | sed 's/^/      /'
  fi
}
# expect <name> <pattern> <command...>: passes when the output matches the pattern
expect() {
  local name="$1" pattern="$2"; shift 2
  local out
  out=$("$@" 2>&1)
  if grep -qE -- "$pattern" <<< "$out"; then
    PASSED=$((PASSED + 1)); printf 'ok    %s\n' "$name"
  else
    FAILED=$((FAILED + 1)); FAILURES+=("$name"); printf 'FAIL  %s\n' "$name"
    [[ $VERBOSE -eq 1 ]] && printf '%s\n' "$out" | sed 's/^/      /'
  fi
}

# A scratch HOME whose zsh files are links to this checkout, like a synced machine
make_home() {
  local h="$WORK/home-$1" f
  mkdir -p "$h/Git"
  ln -sfn "$REPO" "$h/Git/dotfiles"
  for f in "$REPO"/shared/zsh/.zsh_* "$REPO/shared/zsh/.zshrc"; do
    [[ "$f" == *.original ]] && continue
    ln -sfn "$f" "$h/${f##*/}"
  done
  echo "$h"
}

echo "== Syntax"
syntax_bash() {
  local f bad=0
  for f in "$REPO"/macos/*.sh "$REPO"/linux/*.sh "$REPO"/shared/setup/*.sh "$REPO"/tests/*.sh \
           "$REPO"/shared/bin/git-wip "$REPO"/shared/bin/git-sync-all "$REPO"/shared/bin/secret \
           "$REPO"/shared/bin/claude-switch "$REPO"/shared/bin/claude-z "$REPO"/shared/bin/oz "$REPO"/shared/bin/hermes-setup "$REPO"/shared/vibe/run-litellm.sh \
           "$REPO"/scripts/install-claude-aliases.sh "$REPO"/shared/zsh/.zsh_*; do
    [[ "$f" == *.original ]] && continue
    bash -n "$f" || { echo "bash -n failed: $f"; bad=1; }
  done
  return $bad
}
check "bash parses every script and .zsh_* file (Linux loader)" syntax_bash
if command -v zsh >/dev/null; then
  syntax_zsh() {
    local f bad=0
    for f in "$REPO"/shared/zsh/.zsh_* "$REPO/shared/zsh/.zshrc" "$REPO/shared/zsh/claude-aliases.zsh"; do
      [[ "$f" == *.original ]] && continue
      zsh -n "$f" || { echo "zsh -n failed: $f"; bad=1; }
    done
    return $bad
  }
  check "zsh parses every zsh file" syntax_zsh
fi
check "launchd plists are valid XML" python3 -c "import plistlib,sys; [plistlib.load(open(f,'rb')) for f in sys.argv[1:]]" "$REPO"/shared/launchd/*.plist
check "git-inventory compiles" python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$REPO/shared/bin/git-inventory"
check "company Hermes routes, isolation and backup behavior" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_hermes.py
check "company model probe oracles and endpoint boundaries" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_model_probe.py
check "Paperclip Hermes callbacks, routes and termination gates" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_paperclip.py
check "Paperclip request graph ownership and unknown-write recovery" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_graph.py
check "Paperclip read-only audit detects drift and preserves active work" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_audit.py
check "board intake installs only with decomposition off and removes only its own job" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_intake.py
check "the intake guard parks only raw dashboard cards" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_guard.py
check "the sleep compensator shifts only running workers by the slept time" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_sleep_compensate.py
check "repository map cleans remotes and stays outside checkouts" python3 -B -m unittest discover -s "$REPO/scripts" -p test_map_repositories.py
check "board report counts attempts and card audit keeps notes out of commands" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_board_tools.py
check "open-cards report classes every open card and splits waiting time" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_blocks.py
check "stack heal repairs only what it names, only when nothing runs, and not twice in a row" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_heal.py
check "landing report tells a squash merge from unlanded work and writes nothing in a checkout" python3 -B -m unittest discover -s "$REPO/scripts" -p test_work_landing.py
check "issue strategy collection coverage and portable installation" python3 -B -m unittest discover -s "$REPO/scripts" -p test_issue_strategy.py
check "storage-cleanup compiles" python3 -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" "$REPO/shared/bin/storage-cleanup"
if command -v node >/dev/null; then
  check "secrets scripts parse" bash -c "node --check '$REPO/typescript/sync-secrets.js' && node --check '$REPO/typescript/get-secrets.js'"
  check "orca-lanes parses" node --check "$REPO/shared/bin/orca-lanes"
  OL=$(mktemp -d); printf '{"name":"orcastrator","version":"0.0.1"}' > "$OL/package.json"
  expect "orca-lanes refuses an unqualified Orca version" 'built against orcastrator' \
    env ORCA_PACKAGE_DIR="$OL" node "$REPO/shared/bin/orca-lanes" agents
  rm -rf "$OL"
  if [[ "$(npm ls -g --depth=0 --json orcastrator 2>/dev/null)" == *'"version": "0.2.25"'* ]]; then
    expect "orca-lanes registers the extra harnesses" 'agy.*agy-edit.*alibaba.*claude-edit.*deepseek.*dsh.*opencode.*vibe' \
      bash -c "'$REPO/shared/bin/orca-lanes' agents 2>/dev/null | tr -d '\\n'"
    orca_agy_stub() {
      local d="$WORK/agy-stub"
      mkdir -p "$d/bin" "$d/repo" "$d/home"
      cat > "$d/bin/agy" <<'AGYEOF'
#!/bin/sh
for a in "$@"; do
  if [ "$a" = "--conversation" ]; then
    printf '{"conversation_id":"11111111-1111-1111-1111-111111111111","status":"ERROR","response":"","error":"conversation \\"11111111-1111-1111-1111-111111111111\\" not found"}\n'
    exit 0
  fi
done
printf '{"event":"init","conversation_id":"11111111-1111-1111-1111-111111111111"}\n'
printf '{"event":"result","result":{"conversation_id":"11111111-1111-1111-1111-111111111111","status":"SUCCESS","response":"stub-ok","usage":{"input_tokens":10,"output_tokens":2}}}\n'
AGYEOF
      chmod +x "$d/bin/agy"
      local out lid rc
      out=$(HOME="$d/home" ORCA_AGY_BINARY="$d/bin/agy" "$REPO/shared/bin/orca-lanes" dispatch --agent agy --cwd "$d/repo" "ping" 2>/dev/null) || return 1
      grep -q '"status":"completed"' <<<"$out" && grep -q 'stub-ok' <<<"$out" || return 1
      lid=$(printf '%s\n' "$out" | head -n 1 | node -e "console.log(JSON.parse(require('fs').readFileSync(0,'utf8')).laneId)")
      out=$(HOME="$d/home" ORCA_AGY_BINARY="$d/bin/agy" "$REPO/shared/bin/orca-lanes" resume "$lid" "again" 2>&1)
      rc=$?
      [[ $rc -eq 4 ]] && grep -q 'continuity_unverified' <<<"$out"
    }
    check "orca-lanes agy: stream-json dispatch succeeds and exit-0 missing conversation fails continuity" orca_agy_stub
  fi
fi

echo "== Shell startup"
H=$(make_home startup)
if command -v zsh >/dev/null; then
  # Silent and error-free: banners and errors on every shell start were removed
  startup_silent() {
    local out
    # -d: this repo's .zshrc only, not the distro's /etc/zsh files
    out=$(env -i HOME="$H" TERM=xterm PATH=/usr/bin:/bin:/usr/sbin:/sbin zsh -d -i -c exit </dev/null 2>&1)
    [[ -z "$out" ]] || { echo "$out"; return 1; }
  }
  check "zsh -i starts silently with the repo .zshrc" startup_silent
  # Re-sourcing must not trip over aliases that became functions
  resource_clean() {
    local out
    out=$(env -i HOME="$H" TERM=xterm PATH=/usr/bin:/bin zsh -c \
      'alias run-kp="kp --db"; alias vcheck=x; alias dbash=x; source ~/.zshrc </dev/null; source ~/.zshrc </dev/null' 2>&1)
    [[ -z "$out" ]] || { echo "$out"; return 1; }
  }
  check "re-sourcing .zshrc over old aliases is clean" resource_clean
  wave_completion_scope() {
    local shell_os="$1" data_home="$2" home prefix plugin
    home=$(make_home "wave-completion-$shell_os-$data_home")
    prefix="$home/brew"
    if [[ "$shell_os" == darwin* ]]; then
      plugin="$prefix/opt/fzf-tab/share/fzf-tab/fzf-tab.zsh"
    elif [[ "$data_home" == custom ]]; then
      data_home="$home/custom data"
      plugin="$data_home/dotfiles/fzf-tab/fzf-tab.zsh"
    else
      plugin="$home/.local/share/dotfiles/fzf-tab/fzf-tab.zsh"
    fi
    mkdir -p "${plugin%/*}" "$home/bin"
    printf '#!/bin/sh\nexit 0\n' > "$home/bin/fzf"
    chmod +x "$home/bin/fzf"
    printf 'print -r -- fzf-tab-loaded\nenable-fzf-tab() { :; }\n' > "$plugin"

    local terminal out
    for terminal in Apple_Terminal waveterm; do
      out=$(env -i HOME="$home" HOMEBREW_PREFIX="$prefix" XDG_DATA_HOME="$data_home" \
        PATH="$home/bin:/usr/bin:/bin" TERM=xterm TERM_PROGRAM="$terminal" \
        zsh -f -i -c 'OSTYPE=$1; source ~/.zshrc; source ~/.zshrc' wave-test "$shell_os" </dev/null 2>&1) || return 1
      if [[ "$terminal" == waveterm ]]; then
        [[ "$out" == fzf-tab-loaded ]] || { echo "$out"; return 1; }
      else
        [[ -z "$out" ]] || { echo "$out"; return 1; }
      fi
    done
  }
  check "Wave zsh uses the Homebrew plugin path on macOS" wave_completion_scope darwin ''
  check "Wave zsh uses the XDG plugin path on Linux" wave_completion_scope linux-gnu custom
  check "Wave zsh falls back to the default Linux path for a relative XDG_DATA_HOME" wave_completion_scope linux-gnu relative
fi
bash_loads() {
  local f err=""
  for f in aliases aws functions developer apps network transfer security utils docker handle_files encryption git linux_compat; do
    err+=$(env -i HOME="$H" PATH=/usr/bin:/bin bash -c "source '$H/.zsh_$f'" 2>&1 >/dev/null)
  done
  [[ -z "$err" ]] || { echo "$err"; return 1; }
}
check "bash sources every .zsh_* file without errors" bash_loads

echo "== dots"
dots_lint() {
  local out
  out=$(env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_functions; dots --lint' | grep -v claude-aliases)
  [[ -z "$out" ]] || { echo "undocumented: $out"; return 1; }
}
check "every command outside claude-aliases has a description" dots_lint
expect "dots search finds genpin" '^genpin' env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_functions; dots password'
expect "dots -s shows a function's description" "without converting it" env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_functions; dots -s vcheck'
if command -v zsh >/dev/null; then
  expect "dots -s works in zsh too" "without converting it" env -i HOME="$H" PATH=/usr/bin:/bin zsh -c 'source ~/.zsh_functions; dots -s vcheck'
fi
expect "dots -s on a shared/bin command shows its usage" 'secret run PROFILE' env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_functions; dots -s secret'
expect "vcheck checks without converting" '\[false\]' env -i HOME="$H" PATH=/usr/bin:/bin bash -c \
  'source ~/.zsh_functions; check_video_format() { echo "[$2]"; }; vcheck x.mp4'

echo "== download_video"
# A fake yt-dlp: logs its arguments, "downloads" an empty file named from the -o template,
# fails with Reddit's login error when FAKE_NEED_COOKIES is set and no cookies were given,
# and rewrites any --cookies file like the real one does
mkdir -p "$WORK/fakebin" "$WORK/dl" "$WORK/dlz"
cat > "$WORK/fakebin/yt-dlp" <<'EOF'
#!/bin/bash
echo "$*" >> "$FAKE_LOG"
args=("$@"); pf=""; out=""; cookies=0
for ((i = 0; i < ${#args[@]}; i++)); do
  case "${args[i]}" in
    --print-to-file) pf="${args[i+2]}" ;;
    -o) out="${args[i+1]}" ;;
    --cookies) cookies=1; echo "# rewritten" >> "${args[i+1]}" ;;
    --cookies-from-browser) cookies=1 ;;
  esac
done
if [[ -n "${FAKE_NEED_COOKIES:-}" && $cookies -eq 0 ]]; then
  echo "ERROR: [Reddit] 1y5hsju: Account authentication is required. Use --cookies-from-browser or --cookies for the authentication." >&2
  exit 1
fi
f=$(printf '%s' "$out" | sed 's/%(title)\.100B/My Clip./; s/%(ext)s/mp4/')
: > "$f"; echo "$f" >> "$pf"
EOF
chmod +x "$WORK/fakebin/yt-dlp"
printf '# Netscape HTTP Cookie File\n' > "$WORK/cookies.txt"
dlv() {  # dlv SHELL [setup;] ARGS...: run download_video with the fake yt-dlp and no uv
  local sh="$1" pre="$2"; shift 2
  env -i HOME="$H" PATH="$WORK/fakebin:/usr/bin:/bin" FAKE_LOG="$WORK/fake.log" FAKE_NEED_COOKIES="${NEED:-}" \
    "$sh" -c "source ~/.zsh_functions; $pre download_video \"\$@\"" dlv "$@"
}
expect "download_video takes options after the URL" 'Final file: .*/dl/my_clip\.mp4' \
  dlv bash '' https://www.reddit.com/r/x/s/abc -d "$WORK/dl" -q 720p
if command -v zsh >/dev/null; then
  expect "download_video works in zsh (options before the URL)" 'Final file: .*/dlz/my_clip\.mp4' \
    dlv zsh '' -d "$WORK/dlz" https://www.reddit.com/r/x/s/abc
fi
dlv_login_wall() { NEED=1 dlv "$@"; }
expect "download_video retries a login wall with browser cookies" 'Download complete \(brave cookies\)' \
  dlv_login_wall bash '_dlv_cookie_browsers() { echo brave; };' https://www.reddit.com/r/x/s/abc -d "$WORK/dl"
expect "download_video explains a login wall it can't pass" 'Still needs a login' \
  dlv_login_wall bash '_dlv_cookie_browsers() { :; };' https://www.reddit.com/r/x/s/abc -d "$WORK/dl"
cookie_file_untouched() {
  dlv bash '' https://example.com/v --cookies "$WORK/cookies.txt" -d "$WORK/dl" >/dev/null 2>&1 &&
    grep -q -- '--cookies' "$WORK/fake.log" && ! grep -q rewritten "$WORK/cookies.txt"
}
check "download_video gives yt-dlp a copy of the cookie file" cookie_file_untouched
expect "download_video rejects an unknown option" 'Unknown option: --bogus' dlv bash '' --bogus https://example.com/v
check "video-sniff is valid Python" python3 -I -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())' "$REPO/shared/bin/video-sniff"

echo "== shell functions"
mac_ok() {
  local fn; fn=$(sed -n '/^gen_mac_addr() {/,/^}/p' "$REPO/shared/zsh/.zsh_network")
  bash -c "_has_python_mac_manager(){ return 1; }; $fn"$'\n''for i in $(seq 200); do m=$(gen_mac_addr); b=$((16#${m:0:2})); (( (b & 1) == 0 && (b & 2) == 2 )) || exit 1; done'
}
check "random MACs are unicast and locally administered" mac_ok
media_name() { env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_transfer; clean_media_name "Show_Name_S01E02_720p_HDTV.mp4"'; }
expect "clean_media_name works with the system sed/perl" '^Show_Name_S01E02$' media_name
password_once() {
  local out pid
  # SIGPIPE ignored, as on CI runners: `tr < /dev/urandom | head` then never
  # ended. A watchdog turns a hang back into a failure.
  env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'trap "" PIPE; source ~/.zsh_encryption
    for t in chars numbers hex; do generate_password -p $t -l 20 -q >/dev/null; done
    generate_password -p chars -l 20' > "$WORK/gp.out" 2>"$WORK/gp.err" &
  pid=$!
  ( sleep 20; kill $pid 2>/dev/null ) >/dev/null 2>&1 &
  wait $pid || return 1
  out=$(cat "$WORK/gp.out")
  [[ ${#out} -eq 20 ]] && ! grep -qF -- "$out" "$WORK/gp.err"
}
check "generate_password ends with SIGPIPE ignored and prints the password once" password_once
ugr_safe() {
  local d="$WORK/ugr"; mkdir -p "$d/root"
  git init -q --bare "$d/r.git"
  local n; for n in a 'b$(touch PWNED)'; do
    git clone -q "$d/r.git" "$d/root/$n" 2>/dev/null; git -C "$d/root/$n" commit -q --allow-empty -m i
    git -C "$d/root/$n" push -q origin HEAD 2>/dev/null
  done
  local out
  out=$(cd "$d" && env -i HOME="$H" PATH=/usr/bin:/bin GIT_CONFIG_GLOBAL="$GIT_CONFIG_GLOBAL" GIT_CONFIG_NOSYSTEM=1 bash -c \
    'source ~/.zsh_developer >/dev/null 2>&1; start=$PWD; update_git_repos --search-path "$1" 2>&1; [[ "$PWD" == "$start" ]] && echo CWD-KEPT' _ "$d/root")
  # It must actually have run (both repos), not merely have done nothing harmful
  [[ $(grep -c 'Updating repository' <<< "$out") -eq 2 ]] && grep -q CWD-KEPT <<< "$out" &&
    [[ ! -e "$d/PWNED" && ! -e "$d/root/PWNED" ]] &&
    # ask git: the file stores it as [safe] directory = ..., not "safe.directory"
    [[ -z "$(git config --global --get-all safe.directory)" ]]
}
check "update_git_repos: no code from folder names, cwd kept, no safe.directory pile-up" ugr_safe

stack_notice() {
  local d="$WORK/stack" sh out rc=0
  mkdir -p "$d/bin"
  printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "$STACK_LOG"\nprintf "  → Selected release available: stable v9.9.9 (abc123)\\n"\n' > "$d/bin/hermes"
  chmod +x "$d/bin/hermes"
  for sh in bash zsh; do
    command -v $sh >/dev/null || continue
    : > "$d/calls.log"
    out=$(env -i HOME="$H" PATH=/usr/bin:/bin STACK_LOG="$d/calls.log" HERMES_BIN="$d/bin/hermes" $sh -c \
      'source ~/.zsh_apps >/dev/null 2>&1; stack_update_notice gh llama.cpp node@24' 2>&1)
    [[ $(grep -c 'llama.cpp was upgraded' <<<"$out") -eq 1 ]] || { echo "$sh: llama.cpp notice wrong: $out"; rc=1; }
    [[ $(grep -c 'Node was upgraded' <<<"$out") -eq 1 ]] || { echo "$sh: Node notice wrong: $out"; rc=1; }
    [[ $(grep -c 'a newer Hermes release is offered' <<<"$out") -eq 1 ]] || { echo "$sh: no Hermes notice: $out"; rc=1; }
    grep -q 'v9.9.9' <<<"$out" || { echo "$sh: no version in the notice: $out"; rc=1; }
    ! grep -q 'gh' <<<"$out" || { echo "$sh: printed for gh: $out"; rc=1; }
    grep -qv -- '^update --check$' "$d/calls.log" && { echo "$sh: hermes was called with: $(cat "$d/calls.log")"; rc=1; }
    [[ "$(grep -c . "$d/calls.log")" -eq 1 ]] || { echo "$sh: hermes not called exactly once with only update --check: $(cat "$d/calls.log")"; rc=1; }
  done
  printf '#!/bin/sh\nprintf "%%s\\n" "$*" >> "$STACK_LOG"\nprintf "✓ Up to date with the latest release (stable v9.9.9).\\n"\n' > "$d/bin/hermes"
  out=$(env -i HOME="$H" PATH=/usr/bin:/bin STACK_LOG="$d/calls.log" HERMES_BIN="$d/bin/hermes" bash -c \
    'source ~/.zsh_apps >/dev/null 2>&1; stack_update_notice gh' 2>&1)
  local rc_up=$?
  [[ -z "$out" && $rc_up -eq 0 ]] || { echo "up-to-date hermes printed or failed: rc=$rc_up out=$out"; rc=1; }
  out=$(env -i HOME="$H" PATH=/usr/bin:/bin STACK_LOG="$d/calls.log" HERMES_BIN=/nonexistent/hermes bash -c \
    'source ~/.zsh_apps >/dev/null 2>&1; stack_update_notice' 2>&1)
  local rc_none=$?
  [[ -z "$out" && $rc_none -eq 0 ]] || { echo "missing hermes printed or failed: rc=$rc_none out=$out"; rc=1; }
  return $rc
}
check "stack_update_notice: prints for stack formulae and an offered Hermes release, runs only update --check, prints nothing otherwise" stack_notice

zip_aes() {
  local d="$WORK/zip" sz
  sz=$(command -v 7zz || command -v 7z)
  mkdir -p "$d" && echo data > "$d/f.txt"
  (cd "$d" && printf 'pw-test\npw-test\n' | env -i HOME="$H" PATH="$PATH" bash -c 'source ~/.zsh_encryption; secure_zip out.zip f.txt' >/dev/null 2>&1) || return 1
  "$sz" l -slt "$d/out.zip" | grep -q 'Method = .*AES-256'
}
if command -v 7zz >/dev/null || command -v 7z >/dev/null; then
  check "secure_zip makes AES-256 archives with 7-Zip" zip_aes
fi
zip_warns() {
  local d="$WORK/zipw"; mkdir -p "$d/bin" && echo data > "$d/f.txt"
  # Hide 7-Zip so the ZipCrypto fallback runs; it must say it is weak
  (cd "$d" && env -i HOME="$H" PATH=/usr/bin:/bin bash -c 'source ~/.zsh_encryption; secure_zip out.zip f.txt' </dev/null 2>&1) | grep -q 'ZipCrypto encryption is weak'
}
if ! [[ -x /usr/bin/7zz || -x /usr/bin/7z || -x /bin/7z ]]; then
  check "secure_zip warns when it falls back to weak ZipCrypto" zip_warns
fi

echo "== secret (sops + age)"
if command -v sops >/dev/null && command -v age-keygen >/dev/null; then
  SEC="$WORK/secret"; mkdir -p "$SEC/h1" "$SEC/h2"
  d1() { HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file "$REPO/shared/bin/secret" "$@"; }
  d2() { HOME="$SEC/h2" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file "$REPO/shared/bin/secret" "$@"; }
  secret_import() {
    d1 init >/dev/null || return 1
    printf '# c\nexport API_TOKEN="abc def"\nPLAIN=x=y\nbad key=1\n' > "$SEC/plain.env"
    d1 import ai "$SEC/plain.env" >/dev/null 2>&1 || return 1
    [[ "$(d1 list ai | tr '\n' ' ')" == "API_TOKEN PLAIN " ]] &&
      ! grep -q 'abc def' "$SEC/store/ai.env" &&
      [[ "$(d1 get ai API_TOKEN)" == "abc def" && "$(d1 get ai PLAIN)" == "x=y" ]]
  }
  check "secret: import normalizes a .env and stores only ciphertext" secret_import
  secret_run_scoped() {
    [[ "$(d1 run ai -- sh -c 'echo "$API_TOKEN"')" == "abc def" ]] && [[ -z "${API_TOKEN:-}" ]]
  }
  check "secret: run injects values into that command only" secret_run_scoped
  secret_run_missing_profile() {
    local out; out=$(d1 run nosuch -- sh -c 'echo RAN' 2>/dev/null) && return 1
    [[ "$out" != *RAN* ]]
  }
  check "secret: run refuses to start the command without its profile" secret_run_missing_profile
  secret_set_stdin() { printf 'n3w\n' | d1 set ai NEW >/dev/null && [[ "$(d1 get ai NEW)" == "n3w" ]]; }
  check "secret: set reads the value from stdin" secret_set_stdin
  secret_devices() {
    d2 init >/dev/null
    local p2; p2=$(d2 pubkey)
    d2 get ai API_TOKEN >/dev/null 2>&1 && return 1            # not a recipient yet
    d1 add-device h2 "$p2" >/dev/null || return 1
    [[ "$(d2 get ai API_TOKEN)" == "abc def" ]] || return 1    # can decrypt after add
    d1 remove-device h2 >/dev/null || return 1
    ! d2 get ai API_TOKEN >/dev/null 2>&1                      # and not after removal
  }
  check "secret: add-device grants, remove-device revokes" secret_devices
  secret_pq_device() {
    ! d1 add-device badpq "age1pq1short" >/dev/null 2>&1 || return 1
    local pqk="$SEC/h3-key.txt"
    if age-keygen -pq -o "$pqk" >/dev/null 2>&1; then
      local p3; p3=$(age-keygen -y "$pqk" 2>/dev/null) || return 1
      d3() { HOME="$SEC/h3" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file SECRET_KEY_FILE="$pqk" "$REPO/shared/bin/secret" "$@"; }
      mkdir -p "$SEC/h3"
      d3 get ai API_TOKEN >/dev/null 2>&1 && return 1
      d1 add-device h3 "$p3" >/dev/null || return 1
      [[ "$(d3 get ai API_TOKEN)" == "abc def" ]] || return 1
      d1 remove-device h3 >/dev/null || return 1
      ! d3 get ai API_TOKEN >/dev/null 2>&1
    fi
  }
  check "secret: add-device accepts post-quantum age keys and rejects truncated ones" secret_pq_device
  # age 1.4 makes post-quantum keys unless told otherwise: init keeps the classic X25519 kind,
  # short to share and the same as existing stores
  secret_init_classic() { [[ "$(d1 pubkey)" =~ ^age1[02-9ac-hj-np-z]{58}$ ]]; }
  check "secret: init makes a classic X25519 key" secret_init_classic
  secret_set_needs_decrypt() {
    local before; before=$(d1 list ai | tr '\n' ' ')
    printf 'x\n' | d2 set ai OTHER >/dev/null 2>&1 && return 1   # h2 is no longer a recipient
    [[ "$(d1 list ai | tr '\n' ' ')" == "$before" && "$(d1 get ai API_TOKEN)" == "abc def" ]]
  }
  check "secret: set on a device that can't decrypt keeps the profile" secret_set_needs_decrypt
  secret_skips_references() {
    printf 'REAL=v\nREF=${OTHER}\nLIT='"'"'a$b'"'"'\n' > "$SEC/refs.env"
    d1 import refs "$SEC/refs.env" 2>"$SEC/refs.err" >/dev/null || return 1
    grep -q 'skipped REF' "$SEC/refs.err" && [[ "$(d1 list refs | tr '\n' ' ')" == "REAL LIT " ]] && [[ "$(d1 get refs LIT)" == 'a$b' ]]
  }
  check "secret: import skips \${VAR} references (stored as text before)" secret_skips_references
  secret_git_history() {
    command -v git >/dev/null || return 0
    git -C "$SEC/store" log --format=%s | grep -q '^secret: import ai' &&
      git -C "$SEC/store" log --format=%s | grep -q '^secret: set ai NEW' &&
      [[ -z "$(git -C "$SEC/store" status --porcelain)" ]]
  }
  check "secret: every change is committed in the store's git history" secret_git_history
  # cc-vibe: the profile wins over a plaintext file that can't be sourced, and
  # the preflight hands the key to curl through a header file, not argv
  claude_switch_vibe_profile() {
    local fake="$SEC/fakebin" log="$SEC/curl.argv" sh rc=0
    mkdir -p "$fake"
    printf '#!/bin/sh\nprintf "%%s\\n" "$@" >> "%s"\n' "$log" > "$fake/curl"; chmod +x "$fake/curl"
    printf 'DF_API_KEY=${MISTRAL_API_KEY:?unset}\n' > "$SEC/vibe-plain.env"
    printf 'VIBE_API_KEY_FILE=%s\nVIBE_BASE_URL=http://127.0.0.1:9\nVIBE_MODEL=m\nVIBE_MODEL_NAME=n\n' \
      "$SEC/vibe-plain.env" > "$SEC/backends.env"
    printf 'mk-test-123' | d1 set vibe LITELLM_MASTER_KEY >/dev/null || return 1
    for sh in bash zsh; do
      command -v $sh >/dev/null || continue
      : > "$log"
      HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file CLAUDE_BACKENDS_CONFIG="$SEC/backends.env" \
        PATH="$fake:$REPO/shared/bin:$PATH" $sh -c \
        'source "$1" vibe >/dev/null 2>&1 && [ "$ANTHROPIC_AUTH_TOKEN" = mk-test-123 ]' $sh "$REPO/shared/bin/claude-switch" ||
        { echo "$sh: switch_vibe did not take the key from the profile"; rc=1; }
      grep -q '/v1/messages' "$log" || { echo "$sh: preflight never ran"; rc=1; }
      ! grep -q 'mk-test-123' "$log" || { echo "$sh: key on curl's command line"; rc=1; }
    done
    return $rc
  }
  check "claude-switch vibe: profile key, never in curl argv" claude_switch_vibe_profile
  # deepseek: key from the profile, never in curl argv; Pro via DEEPSEEK_MODEL;
  # switching back to cloud clears every override it set
  claude_switch_deepseek() {
    local fake="$SEC/fakebin" log="$SEC/curl.argv" rc=0 out
    printf 'ds-test-456' | d1 set deepseek DEEPSEEK_API_KEY >/dev/null || return 1
    printf '#!/bin/sh\nprintf "%%s\\n" "$@" >> "%s"\nprintf "%%s" "${FAKE_HTTP_CODE:-200}"\n' "$log" > "$fake/curl"
    : > "$log"
    out=$(HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file CLAUDE_BACKENDS_CONFIG="$SEC/backends.env" \
      FAKE_HTTP_CODE=402 PATH="$fake:$REPO/shared/bin:$PATH" zsh -fc 'source "$1" deepseek; echo "url:${ANTHROPIC_BASE_URL-}"' _ "$REPO/shared/bin/claude-switch" 2>&1)
    [[ "$out" == *"no balance (HTTP 402)"* && "$out" != *"url:http"* ]] || { echo "402: $out"; rc=1; }
    out=$(HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file CLAUDE_BACKENDS_CONFIG="$SEC/backends.env" \
      PATH="$fake:$REPO/shared/bin:$PATH" zsh -fc '
        source "$1" deepseek >/dev/null 2>&1 || exit 3
        echo "flash:$ANTHROPIC_AUTH_TOKEN:$ANTHROPIC_MODEL:$ANTHROPIC_DEFAULT_OPUS_MODEL"
        DEEPSEEK_MODEL=deepseek-v4-pro source "$1" deepseek >/dev/null 2>&1 || exit 4
        echo "pro:$ANTHROPIC_MODEL"
        source "$1" cloud >/dev/null 2>&1
        echo "cloud:${ANTHROPIC_BASE_URL-}${ANTHROPIC_DEFAULT_OPUS_MODEL-}${CLAUDE_CODE_SUBAGENT_MODEL-}${ANTHROPIC_MODEL-}"' _ "$REPO/shared/bin/claude-switch") ||
      { echo "switch failed: $out"; return 1; }
    [[ "$out" == *"flash:ds-test-456:deepseek-flash[1m]:deepseek-v4-pro[1m]"* ]] || { echo "flash: $out"; rc=1; }
    [[ "$out" == *"pro:deepseek-v4-pro[1m]"* ]] || { echo "pro: $out"; rc=1; }
    [[ "$out" == *$'cloud:\n'* || "$out" == *"cloud:" ]] || { echo "cloud left overrides: $out"; rc=1; }
    grep -q 'api.deepseek.com/anthropic/v1/messages' "$log" || { echo "preflight never ran"; rc=1; }
    ! grep -q 'ds-test-456' "$log" || { echo "key on curl's command line"; rc=1; }
    return $rc
  }
  # alibaba: key from the profile, never in curl argv; the Coding Plan backend
  # wants its own key and refuses the pay-as-you-go one
  claude_switch_alibaba() {
    local fake="$SEC/fakebin" log="$SEC/curl.argv" rc=0 out
    printf 'sk-ws-test-789' | d1 set alibaba DASHSCOPE_API_KEY >/dev/null || return 1
    printf '#!/bin/sh\nprintf "%%s\\n" "$@" >> "%s"\nprintf "\\n%%s" "${FAKE_HTTP_CODE:-200}"\n' "$log" > "$fake/curl"
    : > "$log"
    out=$(HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file CLAUDE_BACKENDS_CONFIG="$SEC/backends.env" \
      PATH="$fake:$REPO/shared/bin:$PATH" zsh -fc '
        source "$1" alibaba >/dev/null 2>&1 || exit 3
        echo "payg:$ANTHROPIC_AUTH_TOKEN:$ANTHROPIC_MODEL:$ANTHROPIC_DEFAULT_HAIKU_MODEL"' _ "$REPO/shared/bin/claude-switch" 2>&1) ||
      { echo "switch failed: $out"; return 1; }
    [[ "$out" == *"payg:sk-ws-test-789:qwen3.8-max:qwen3.8-flash"* ]] || { echo "payg: $out"; rc=1; }
    out=$(HOME="$SEC/h1" SECRETS_DIR="$SEC/store" SECRET_KEY_BACKEND=file CLAUDE_BACKENDS_CONFIG="$SEC/backends.env" \
      PATH="$fake:$REPO/shared/bin:$PATH" zsh -fc 'source "$1" alibaba-coding; echo "coding:${ANTHROPIC_AUTH_TOKEN-}"' _ "$REPO/shared/bin/claude-switch" 2>&1)
    [[ "$out" == *"DASHSCOPE_CODING_API_KEY is not in the secret profile"* && "$out" != *"coding:sk-"* ]] || { echo "coding: $out"; rc=1; }
    grep -q 'dashscope-intl.aliyuncs.com/apps/anthropic/v1/messages' "$log" || { echo "preflight never ran"; rc=1; }
    ! grep -q 'sk-ws-test-789' "$log" || { echo "key on curl's command line"; rc=1; }
    return $rc
  }
  command -v zsh >/dev/null && check "claude-switch alibaba: profile key, plan keys kept apart" claude_switch_alibaba
  # Output goes to a file and is checked by structure only
  secret_aws_credentials() {
    printf 'AKIATESTTESTTESTTEST' | d1 set awst AWS_ACCESS_KEY_ID >/dev/null &&
      printf 'sec/ret+x' | d1 set awst AWS_SECRET_ACCESS_KEY >/dev/null || return 1
    d1 aws-credentials awst > "$SEC/aws.json" 2>/dev/null || return 1
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if d=={"Version":1,"AccessKeyId":"AKIATESTTESTTESTTEST","SecretAccessKey":"sec/ret+x"} else 1)' "$SEC/aws.json" || return 1
    printf 'x' | d1 set awsbad AWS_ACCESS_KEY_ID >/dev/null || return 1
    ! d1 aws-credentials awsbad > "$SEC/aws-bad.json" 2>/dev/null && [[ ! -s "$SEC/aws-bad.json" ]]
  }
  check "secret: aws-credentials prints credential_process JSON, fails without both keys" secret_aws_credentials
  command -v zsh >/dev/null && check "claude-switch deepseek: profile key, Pro model, 402 named, cloud clears it" claude_switch_deepseek
  secret_no_plaintext_files() { ! ls -a "$SEC/store" | grep -qE '^\.tmp|\.dec$|\.plain$'; }
  check "secret: no plaintext or temp files left in the store" secret_no_plaintext_files
fi

echo "== Claude Code launchers"
CZT="$(mktemp -d)"
# Fakes: nc says every port is up, curl serves a vLLM model list, claude prints its env
mkdir -p "$CZT/bin"
printf '#!/bin/sh\nexit 0\n' > "$CZT/bin/nc"
printf '#!/bin/sh\necho "{\\"data\\":[{\\"id\\":\\"openai/gpt-oss-120b\\",\\"max_model_len\\":49152},{\\"id\\":\\"glm-5.3-flash\\",\\"max_model_len\\":262144},{\\"id\\":\\"DavidAU/Qwen3.6-27B-Fable-711-FP8\\",\\"max_model_len\\":32768}]}"\n' > "$CZT/bin/curl"
printf '#!/bin/sh\necho "args=$*"; env | grep -E "^(ANTHROPIC|CLAUDE_CODE)_" | sort\n' > "$CZT/bin/claude"
chmod +x "$CZT"/bin/*
claude_z_server_env() {
  local out1 out2
  out1=$(PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" 1 -p x 2>/dev/null) || return 1
  out2=$(PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" 2 -p x 2>/dev/null) || return 1
  [[ "$out1" == *"ANTHROPIC_DEFAULT_SONNET_MODEL=glm-5.3-flash"* && "$out1" == *"CLAUDE_CODE_SUBAGENT_MODEL=glm-5.3-flash"* ]] || { echo "z1 tiers: $out1"; return 1; }
  [[ "$out1" == *"CLAUDE_CODE_MAX_CONTEXT_TOKENS=262144"* && "$out1" != *"SIMPLE_SYSTEM_PROMPT"* ]] || { echo "z1 window: $out1"; return 1; }
  [[ "$out2" == *"CLAUDE_CODE_MAX_CONTEXT_TOKENS=49152"* && "$out2" == *"CLAUDE_CODE_SIMPLE_SYSTEM_PROMPT=1"* && "$out2" == *"CLAUDE_CODE_MAX_OUTPUT_TOKENS=8192"* ]] || { echo "z2 window: $out2"; return 1; }
  [[ "$out2" != *"ANTHROPIC_SMALL_FAST_MODEL"* ]] || { echo "deprecated var set"; return 1; }
}
check "claude-z: every tier and subagent uses the served model; window from vLLM" claude_z_server_env
claude_z_registry() {
  # An empty home: a work-only device's ~/.config/ai-policy/device-models.conf replaces
  # the repository registry in claude-z, and holds only the two organization rows
  local out rc=0 home="$CZT/home"; mkdir -p "$home"
  out=$(HOME="$home" PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" ensure qwen 2>/dev/null)
  [[ "$out" == "8003 huihui-ai/Huihui-Qwen3.8-27B-abliterated nothink" ]] || { echo "ensure alias: $out"; rc=1; }
  out=$(HOME="$home" PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" ensure 1 2>/dev/null)
  [[ "$out" == "8001 glm-5.3-flash -" ]] || { echo "ensure 1: $out"; rc=1; }
  out=$(HOME="$home" PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" 2f -p x 2>&1); [[ $? -eq 2 && "$out" == *"zq 2f"* && "$out" != *"args="* ]] || { echo "32K not refused: $out"; rc=1; }
  out=$(HOME="$home" PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" embed -p x 2>&1); [[ "$out" == *"embed model"* && "$out" != *"args="* ]] || { echo "embed not refused: $out"; rc=1; }
  HOME="$home" PATH="$CZT/bin:$PATH" bash "$REPO/shared/bin/claude-z" nope 2>/dev/null | grep -q "args=nope" || { echo "unknown first arg not passed to claude"; rc=1; }
  return $rc
}
check "claude-z: registry keys and aliases; 32K and non-chat models refused for Claude Code" claude_z_registry
cc_cloud_is_clean() {
  local sh out rc=0
  for sh in bash zsh; do
    command -v $sh >/dev/null || continue
    out=$(PATH="$CZT/bin:$PATH" ANTHROPIC_BASE_URL=http://127.0.0.1:8001 CLAUDE_CODE_SUBAGENT_MODEL=glm \
      $sh -c 'alias cc=claude-z; source "$1"; source "$1"; cc -p x' _ "$REPO/shared/zsh/claude-aliases.zsh" 2>&1) ||
      { echo "$sh: $out"; rc=1; continue; }
    [[ "$out" == *"args=--dangerously-skip-permissions --teammate-mode auto -p x"* ]] || { echo "$sh flags: $out"; rc=1; }
    [[ "$out" != *"ANTHROPIC_BASE_URL"* && "$out" != *"SUBAGENT_MODEL"* ]] || { echo "$sh leaked: $out"; rc=1; }
  done
  return $rc
}
check "cc: cloud run drops self-hosted variables; re-sourcing over old aliases is clean" cc_cloud_is_clean
rm -rf "$CZT"

echo "== ai-policy"
AP="$REPO/shared/bin/ai-policy"
APW="$WORK/ai-policy"; mkdir -p "$APW"
ap_repo() { mkdir -p "$APW/$1" && git -C "$APW/$1" init -q && git -C "$APW/$1" remote add origin "$2"; }
ap_repo ic https://github.com/irregularchat/probe.git
ap_repo zf git@github.com:zenithflowinc/probe.git
ap_repo icgl ssh://git@100.87.20.88:2224/irregulars/irregularchat-monorepo.git
ap_repo own https://git.irregularchat.com/sac/own-project.git
ap_decisions() {
  local rc=0 c
  c() { "$AP" check --cwd "$APW/$1" "${@:3}" 2>/dev/null; [[ $? -eq $2 ]] || { echo "$1 ${*:3}: expected $2"; rc=1; }; }
  c ic 3 --model qwen3.8-max
  c ic 3 --model opencode-go/qwen3.7-plus
  c ic 3 --model qwen3.6:latest
  c ic 3 --model deepseek-v4-pro --base-url https://dashscope-intl.aliyuncs.com/apps/anthropic
  c ic 3 --model alibaba/glm-5.3
  c zf 3 --model qwen3.8-max                                 # endpoint unknown: stays denied
  c zf 3 --model huihui-ai/Huihui-Qwen3.8-27B-abliterated   # fine-tune: family after a prefix
  c zf 0 --model qwen4-35b-a3b --base-url http://127.0.0.1:8080/v1   # ZenithFlow: local Qwen allowed
  c zf 3 --model qwen4-35b-a3b --base-url https://dashscope-intl.aliyuncs.com/compatible-mode/v1
  c zf 3 --model qwen4-35b-a3b --provider custom:alibaba
  c zf 3 --model qwen4-35b-a3b --base-url https://openrouter.ai/api/v1
  c ic 3 --model qwen4-35b-a3b --base-url http://127.0.0.1:8080/v1   # IrregularChat: Qwen nowhere
  c zf 0 --model openai/gpt-oss-120b
  c zf 0 --model translategemma:12b
  c icgl 3 --model Qwen/Qwen2.5-72B-Instruct
  c ic 0 --model claude-opus-5-5
  c ic 0 --model deepseek-v4-pro --base-url https://api.deepseek.com/anthropic
  c icgl 3 --model kimi-k2.7-code --provider custom:alibaba   # Hermes provider id for Alibaba Cloud
  c icgl 0 --model kimi-k2.7-code --provider custom:lumo
  c own 0 --model qwen3.8-max --base-url https://dashscope-intl.aliyuncs.com/apps/anthropic
  return $rc
}
check "ai-policy: Alibaba denied in IrregularChat/ZenithFlow repos; ZenithFlow allows Qwen only on a self-hosted endpoint" ap_decisions
ap_reflection() {
  "$AP" classify --model beam-free | grep -q '"vendor:reflection"' || return 1
  "$AP" classify --model opencode-go/beam-free | grep -q '"vendor:reflection"' || return 1
  "$AP" classify --model Beam-1.0-501B-A23B --base-url https://api.reflection.ai/openai/v1 | grep -q '"service:reflection-api"' || return 1
  "$AP" check --cwd "$APW/ic" --model beam-free >/dev/null 2>&1
}
check "ai-policy: Beam resolves to vendor reflection (direct and via OpenCode) and is allowed" ap_reflection
ap_hook() {
  printf '{"cwd":"%s"}' "$APW/ic" | env -u ANTHROPIC_MODEL ANTHROPIC_BASE_URL=https://dashscope-intl.aliyuncs.com/apps/anthropic "$AP" claude-hook 2>/dev/null
  [[ $? -eq 2 ]] || return 1
  printf '{"cwd":"%s"}' "$APW/ic" | env -u ANTHROPIC_BASE_URL -u ANTHROPIC_MODEL "$AP" claude-hook || return 1
  printf '{"cwd":"%s"}' "$APW/own" | env -u ANTHROPIC_MODEL AI_POLICY_FILE=/nonexistent "$AP" claude-hook 2>/dev/null
  [[ $? -eq 2 ]]
}
check "ai-policy: Claude hook blocks (exit 2) on a denied backend and on an unreadable policy" ap_hook
ap_scan() {
  printf 'const model = env.M || "qwen3.6:latest"\n' > "$APW/ic/ai.ts"
  printf 'We tried Qwen once.\n' > "$APW/ic/notes.md"
  git -C "$APW/ic" add ai.ts notes.md
  local out; out=$("$AP" scan "$APW/ic" 2>/dev/null) && return 1
  [[ "$out" == *"ai.ts:1: vendor:alibaba"* && "$out" != *notes.md* ]] || { echo "$out"; return 1; }
  "$AP" scan "$APW/own" >/dev/null 2>&1 || return 1
  printf 'const model = env.M || "qwen4-35b-a3b"\n' > "$APW/zf/ai.ts"   # conditional rule: not a finding
  git -C "$APW/zf" add ai.ts && "$AP" scan "$APW/zf" >/dev/null 2>&1
}
check "ai-policy: scan finds Qwen in tracked code, skips docs, unrestricted repos and conditional rules" ap_scan
ap_install() {
  local h="$APW/home"; mkdir -p "$h/.claude"; printf '{"theme":"dark"}' > "$h/.claude/settings.json"
  HOME="$h" "$AP" install >/dev/null && HOME="$h" "$AP" install >/dev/null || return 1
  python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); e=d["hooks"]["UserPromptSubmit"]; sys.exit(0 if d["theme"]=="dark" and len(e)==1 else 1)' "$h/.claude/settings.json" &&
    [[ -L "$h/.config/opencode/plugins/ai-policy" ]] && HOME="$h" "$AP" install --check >/dev/null
}
check "ai-policy: install adds the hook once and links the OpenCode plugin" ap_install
check "ai-policy: the shipped policy parses" "$AP" explain --cwd "$APW/ic"
if command -v node >/dev/null; then
  check "ai-policy OpenCode plugin parses" node --check "$REPO/shared/opencode/plugins/ai-policy/server.js"
fi

check "paperclip-wait: usage exits 0; unreachable API exits 3" bash -c '
  python3 "$1" --help >/dev/null &&
  { PAPERCLIP_API_URL=http://127.0.0.1:9 python3 "$1" SAC-1 1 >/dev/null 2>&1; [ $? -eq 3 ]; }' _ "$REPO/shared/bin/paperclip-wait"

if [[ "$(uname -s)" == Darwin ]]; then
  # Fake HOME and a launchctl stub: the step must never touch the real service
  paperclip_node_pin() {
    local h; h="$(mktemp -d)"; mkdir -p "$h/Library/LaunchAgents" "$h/.local/bin" "$h/.paperclip" "$h/stub"
    printf '#!/bin/sh\necho "$*" >> "%s/launchctl.log"\n[ "$1" = print ] && exit 1\nexit 0\n' "$h" > "$h/stub/launchctl"; chmod +x "$h/stub/launchctl"
    /usr/libexec/PlistBuddy -c "Add :Label string ing.paperclip.paperclipai" "$h/Library/LaunchAgents/ing.paperclip.paperclipai.plist" >/dev/null
    printf '#!/bin/sh\nexport PATH=/opt/homebrew/Cellar/node/1.0.0_1/bin:"$PATH"\nexec /opt/homebrew/Cellar/node/1.0.0_1/bin/node x.js "$@"\n' > "$h/.local/bin/paperclipai"
    local step; step="$(awk '/^# 5c\./,/^# 5d\./' "$REPO/scripts/install-claude-aliases.sh" | sed '$d')"
    HOME="$h" DOTFILES="$REPO" PATH="$h/stub:$PATH" bash -c "$step" >/dev/null || return 1
    if [ -x /opt/homebrew/opt/node/bin/node ]; then
      grep -q '/opt/homebrew/opt/node/bin/node x.js' "$h/.local/bin/paperclipai" && ! grep -q Cellar "$h/.local/bin/paperclipai" || { echo "shim not repointed"; return 1; }
    fi
    /usr/libexec/PlistBuddy -c "Print :EnvironmentVariables:PATH" "$h/Library/LaunchAgents/ing.paperclip.paperclipai.plist" >/dev/null || { echo "no PATH added"; return 1; }
    [ "$(grep -c '^bootstrap' "$h/launchctl.log")" -eq 1 ] || { echo "expected one reload"; cat "$h/launchctl.log"; return 1; }
    HOME="$h" DOTFILES="$REPO" PATH="$h/stub:$PATH" bash -c "$step" >/dev/null || return 1
    [ "$(grep -c '^bootstrap' "$h/launchctl.log")" -eq 1 ] || { echo "rerun reloaded again"; return 1; }
    rm -rf "$h"
  }
  check "installer: Paperclip PATH added and Node pin repointed, one reload, rerun is a no-op" paperclip_node_pin
fi

# Tunnels exec autossh; without it launchd restarts a failing job forever. uname and
# launchctl are stubbed so the step runs (and must load nothing) on any OS.
tunnels_need_autossh() {
  local h; h="$(mktemp -d)"; mkdir -p "$h/stub" "$h/Library/LaunchAgents"
  printf '#!/bin/sh\necho Darwin\n' > "$h/stub/uname"
  printf '#!/bin/sh\necho "$*" >> "%s/launchctl.log"\n' "$h" > "$h/stub/launchctl"
  chmod +x "$h/stub/uname" "$h/stub/launchctl"
  local step; step="$(awk '/^# 5b\./,/^# 5c\./' "$REPO/scripts/install-claude-aliases.sh" | sed '$d')"
  local out; out=$(HOME="$h" DOTFILES="$REPO" PATH="$h/stub:/usr/bin:/bin" bash -c "$step" 2>&1)
  grep -q "autossh is not installed" <<<"$out" || { echo "no warning: $out"; return 1; }
  [[ ! -e "$h/launchctl.log" && -z "$(ls "$h/Library/LaunchAgents")" ]] || { echo "loaded a tunnel anyway"; return 1; }
  rm -rf "$h"
}
check "installer: no autossh, no tunnel jobs and a clear warning" tunnels_need_autossh

# Private agent-config rules and skills win over vibe-coding's public ones of the same name;
# without a checkout the run only adds a next step (cloning it would prompt for credentials).
agent_config_links() {
  local d; d="$(mktemp -d)"
  mkdir -p "$d/home" "$d/agent-config/rules" "$d/agent-config/skills/ops" "$d/vibe-coding/rules"
  echo private > "$d/agent-config/rules/shared.md"; echo s > "$d/agent-config/skills/ops/SKILL.md"
  echo public > "$d/vibe-coding/rules/shared.md"; echo p > "$d/vibe-coding/rules/public-only.md"
  git -C "$d/agent-config" init -q; git -C "$d/vibe-coding" init -q
  HOME="$d/home" bash -c '
    REPO_ROOT="$1/dotfiles"; source "$2/shared/setup/common.sh"
    VIBE_CODING_CHOICES=(1); install_vibe_coding >/dev/null
    [[ "$(readlink "$HOME/.claude/rules/shared.md")" == "$1/agent-config/rules/shared.md" ]] || { echo "public rule won"; exit 1; }
    [[ "$(readlink "$HOME/.claude/skills/ops")" == "$1/agent-config/skills/ops" ]] || { echo "skill not linked"; exit 2; }
    [[ -L "$HOME/.claude/rules/public-only.md" ]] || { echo "public-only rule missing"; exit 3; }
    rm -rf "$1/agent-config" "$HOME/.claude"; NEXT_STEPS=()
    VIBE_CODING_CHOICES=(1); install_vibe_coding >/dev/null
    [[ "$(readlink "$HOME/.claude/rules/shared.md")" == "$1/vibe-coding/rules/shared.md" ]] || { echo "fallback missing"; exit 4; }
    [[ "${NEXT_STEPS[*]}" == *agent-config* ]] || { echo "no next step"; exit 5; }
  ' _ "$d" "$REPO" || return 1
  rm -rf "$d"
}
check "setup: private agent-config links first, public fallback plus a next step without it" agent_config_links

echo "== git wip"
wip_setup() {
  local d="$WORK/wip"
  rm -rf "$d"; mkdir -p "$d"
  git init -q --bare "$d/remote.git"
  git clone -q "$d/remote.git" "$d/work" 2>/dev/null
  git -C "$d/work" commit -q --allow-empty -m init
  git -C "$d/work" push -q origin HEAD 2>/dev/null
  echo "$d/work"
}
W=$(wip_setup)
wip_refuses_env() {
  echo ok > "$W/keep.txt"; git -C "$W" add keep.txt
  echo "X=1" > "$W/.env"
  (cd "$W" && "$REPO/shared/bin/git-wip") && return 1
  # Refused, and the index is exactly as before: keep.txt staged, .env not
  [[ "$(git -C "$W" diff --cached --name-only)" == "keep.txt" ]] || return 1
  rm -f "$W/.env"
}
check "git wip refuses .env and restores the index" wip_refuses_env
wip_refuses_key() {
  printf 'key = "AKIA%s"\n' ABCDEFGHIJKLMNOP > "$W/cfg.py"
  local out; out=$(cd "$W" && "$REPO/shared/bin/git-wip" 2>&1) && return 1
  grep -q "AWS access key id" <<< "$out" || return 1
  ! grep -q ABCDEFGHIJKLMNOP <<< "$out"  # names the kind, never the value
  local rc=$?; rm -f "$W/cfg.py"; return $rc
}
check "git wip refuses an AWS-shaped value without printing it" wip_refuses_key
wip_commits() {
  echo "X=" > "$W/.env.example"
  (cd "$W" && "$REPO/shared/bin/git-wip" "tested") >/dev/null || return 1
  [[ "$(git -C "$W" log -1 --format=%s)" == "wip: tested" ]] &&
    [[ "$(git -C "$W" rev-parse HEAD)" == "$(git -C "$W" rev-parse '@{u}')" ]]
}
check "git wip commits and pushes (.env.example allowed)" wip_commits

echo "== git-inventory"
inv_setup() {
  local d="$WORK/inv"
  rm -rf "$d"; mkdir -p "$d/roots"
  git init -q --bare "$d/remote.git"
  git init -q "$d/roots/clean"; git -C "$d/roots/clean" commit -q --allow-empty -m i
  git -C "$d/roots/clean" remote add origin "$d/remote.git"; git -C "$d/roots/clean" push -q origin HEAD 2>/dev/null
  git init -q "$d/roots/noremote"; git -C "$d/roots/noremote" commit -q --allow-empty -m i
  git init -q "$d/roots/secret"; git -C "$d/roots/secret" commit -q --allow-empty -m i
  git -C "$d/roots/secret" remote add origin "https://user:TOKENVALUE@example.invalid/r.git"
  git -C "$d/roots/clean" worktree add -q "$d/outside-wt" -b wt 2>/dev/null
  echo dirty > "$d/outside-wt/new.txt"
  mkdir -p "$d/roots/broken/.git"
  echo "$d"
}
I=$(inv_setup)
inv_run() { (cd "$I" && "$REPO/shared/bin/git-inventory" roots --json "$I/inv.json"); }
expect "git-inventory flags a repo with no remote" 'noremote .*no remote' inv_run
expect "git-inventory finds a dirty worktree outside the roots" 'worktree .*outside-wt.*1 untracked' inv_run
expect "git-inventory reports a broken repo instead of passing it" 'broken .*could not be read' inv_run
inv_redacts() { inv_run >/dev/null; ! grep -q TOKENVALUE "$I/inv.json"; }
check "git-inventory redacts credentials in remote URLs" inv_redacts

echo "== storage-cleanup"
# sc_project <dir> [nm-file]: an old project with a node_modules, everything dated 2020
sc_project() {
  mkdir -p "$1/node_modules/pkg"; echo '{}' > "$1/package.json"; echo x > "$1/node_modules/pkg/${2:-index.js}"
  find "$1" -exec touch -t 202001010000 {} +
}
sc_setup() {
  local d="$WORK/sc"
  rm -rf "$d"; mkdir -p "$d/home" "$d/roots" "$d/outside/keep"
  sc_project "$d/roots/old"
  sc_project "$d/roots/new"; touch "$d/roots/new/package.json"
  # linked: node_modules is a symlink to data elsewhere, which must survive
  mkdir -p "$d/roots/linked"; echo '{}' > "$d/roots/linked/package.json"; touch -t 202001010000 "$d/roots/linked/package.json"
  echo keep > "$d/outside/keep/file"; ln -s "$d/outside/keep" "$d/roots/linked/node_modules"
  echo "$d"
}
SC=$(sc_setup)
sc_cmd() { HOME="$SC/home" "$REPO/shared/bin/storage-cleanup" "$@"; }
sc_run() { sc_cmd --only node-modules --root "$SC/roots" "$@"; }
expect "storage-cleanup dry run lists only the stale project" 'remove 1 of 2 node_modules' sc_run
sc_dry_keeps() { sc_run >/dev/null; [[ -d "$SC/roots/old/node_modules/pkg" ]]; }
check "storage-cleanup dry run deletes nothing" sc_dry_keeps
expect "storage-cleanup counts overlapping roots once" 'remove 1 of 2 node_modules' \
  sc_run --root "$SC/roots/old"
sc_apply() {
  sc_run --apply >/dev/null && [[ ! -e "$SC/roots/old/node_modules" && -d "$SC/roots/new/node_modules/pkg" \
    && -L "$SC/roots/linked/node_modules" && -f "$SC/outside/keep/file" ]]
}
check "storage-cleanup --apply removes stale node_modules only, never through a symlink" sc_apply

# Each layout below must be kept; the run must report nothing to remove
sc_keeps() { local r="$1"; shift; sc_cmd --only node-modules --root "$r" "$@" | grep -q 'remove [0-9]' && return 1; return 0; }
K="$WORK/sc-keep"; rm -rf "$K"
sc_project "$K/clone"; mkdir -p "$K/clone/node_modules/pkg/.git"
check "storage-cleanup keeps a node_modules that holds a git clone" sc_keeps "$K/clone"
sc_project "$K/edited"; echo patched > "$K/edited/node_modules/pkg/fix.js"
check "storage-cleanup keeps a node_modules edited recently" sc_keeps "$K/edited"
mkdir -p "$K/tools/.nvm/lib/node_modules/npm" "$K/tools/ext/node_modules/x"; echo x > "$K/tools/ext/node_modules/x/a.js"
find "$K/tools" -exec touch -t 202001010000 {} +
check "storage-cleanup ignores node_modules with no package.json or under hidden folders" sc_keeps "$K/tools"
sc_project "$K/tracked"; git -C "$K/tracked" init -q; git -C "$K/tracked" add -A; git -C "$K/tracked" commit -q -m i
find "$K/tracked" -path '*/.git' -prune -o -exec touch -t 202001010000 {} +
check "storage-cleanup keeps a node_modules committed to git" sc_keeps "$K/tracked"
sc_project "$K/locked"; mkdir -p "$K/locked/src/private"; chmod 000 "$K/locked/src/private"
check "storage-cleanup keeps a project it cannot fully read" sc_keeps "$K/locked"
chmod 755 "$K/locked/src/private"
sc_project "$K/running"; printf 'sleep 30\n' > "$K/running/serve.sh"; touch -t 202001010000 "$K/running/serve.sh"
bash "$K/running/serve.sh" & SC_PID=$!
check "storage-cleanup keeps a project a running program uses" sc_keeps "$K/running"
kill "$SC_PID" 2>/dev/null; wait "$SC_PID" 2>/dev/null

F="$WORK/sc-fail"; rm -rf "$F"; sc_project "$F/p"; chmod 555 "$F/p/node_modules/pkg"
sc_fail() { local out rc; out=$(sc_cmd --only node-modules --root "$F" --apply 2>&1); rc=$?
  [[ $rc -eq 1 ]] && grep -q 'FAILED *node-modules' <<< "$out"; }
check "storage-cleanup reports a deletion it could not finish and exits 1" sc_fail
chmod -R u+w "$F"
sc_refuses() {
  local h="$WORK/sc-home"; rm -rf "$h"
  mkdir -p "$h/.claude/projects" "$h/Library/Mobile Documents/x" "$h/Library/CloudStorage/d/y" "$h/proj/node_modules" "$h/Documents"
  ln -s "$h/proj" "$h/link"
  HOME="$h" PYTHONDONTWRITEBYTECODE=1 python3 - "$REPO/shared/bin/storage-cleanup" "$h" <<'PY'
import importlib.machinery, importlib.util, os, sys
loader = importlib.machinery.SourceFileLoader("sc", sys.argv[1])
sc = importlib.util.module_from_spec(importlib.util.spec_from_loader("sc", loader))
loader.exec_module(sc)
h = os.path.realpath(sys.argv[2])
for p in (h, h + "/.claude", h + "/Documents", h + "/Library", h + "/Library/Mobile Documents/x",
          h + "/Library/CloudStorage/d/y", h + "/link", "/"):
    errs = sc.remove(p)
    assert errs and "refused" in errs[0], (p, errs)
    assert os.path.lexists(p), p
assert sc.remove(h + "/proj/node_modules") == [] and not os.path.exists(h + "/proj/node_modules")
PY
}
check "storage-cleanup refuses home, protected, cloud-synced and symlinked paths" sc_refuses
expect "storage-cleanup rejects --node-modules below 1 day" 'at least 1' sc_run --node-modules 0
expect "storage-cleanup rejects an unknown category" 'unknown categories: bogus' sc_cmd --only bogus
if command -v npm >/dev/null; then
  mkdir -p "$SC/home/.npm/_npx/abc"; printf 'sleep 30\n' > "$SC/home/.npm/_npx/abc/mcp.sh"
  bash "$SC/home/.npm/_npx/abc/mcp.sh" & SC_PID=$!
  expect "storage-cleanup skips the npx cache while a program runs from it" 'SKIPPED: 1 running' sc_cmd --only npx
  kill "$SC_PID" 2>/dev/null; wait "$SC_PID" 2>/dev/null
fi

echo "== hermes-setup"
# A fake hermes that keeps config values and enabled toolsets in files under $HERMES_HOME
HS="$WORK/hermes"; mkdir -p "$HS/bin" "$HS/home/.hermes/tools" "$HS/home/.hermes/skills"
cat > "$HS/bin/hermes" <<'FAKE'
#!/usr/bin/env bash
s="$HERMES_HOME"
case "$1 $2" in
  "config get") cat "$s/.cfg-$3" 2>/dev/null || echo false ;;
  "config set") echo "$4" > "$s/.cfg-$3" ;;
  "tools list") for t in computer_use kanban; do
                  [ -f "$s/.on-$t" ] && echo "  ✓ enabled  $t  x" || echo "  ✗ disabled  $t  x"; done ;;
  "tools enable") touch "$s/.on-${!#}" ;;
  "kanban init") touch "$s/kanban.db" ;;
  "status "*) echo "  Gateway:      ✗ stopped" ;;
  "computer-use status") [ -n "$FAKE_CUA" ] && echo "cua-driver: installed at $FAKE_CUA (9.9.9)"
                         echo "  ✓ Runtime contract ready (Hermes PM pin)." ;;
  "computer-use permissions") echo "  ✅ Accessibility"; echo "  ✅ Screen Recording" ;;
  "computer-use screen") echo "stopped" ;;
esac
FAKE
chmod +x "$HS/bin/hermes"
printf 'providers:\n  z1:\n    models:\n      glm-5.3-flash: {}\nmodel:\n  provider: z1\n' > "$HS/home/.hermes/config.yaml"
# HERMES_SETUP_CUA_APP always points into the scratch dir: no test may touch the real /Applications
hs_run() { env -u DISPLAY -u WAYLAND_DISPLAY HOME="${HS_HOME:-$HS/home}" HERMES_HOME="${HS_HOME:-$HS/home}/.hermes" \
             DOTFILES="$REPO" HERMES_SETUP_CUA_APP="$HS/Applications/CuaDriver.app" \
             PATH="$HS/bin:$PATH" bash "$REPO/shared/bin/hermes-setup" "$@"; }
hs_report_changes_nothing() {
  local before; before=$(cat "$HS/home/.hermes/config.yaml")
  ! hs_run >/dev/null && [ "$(cat "$HS/home/.hermes/config.yaml")" = "$before" ] &&
    [ ! -e "$HS/home/.hermes/kanban.db" ] && [ ! -e "$HS/home/.hermes/.on-kanban" ]
}
check "hermes-setup without --apply reports failures and changes nothing" hs_report_changes_nothing
expect "hermes-setup reports the missing supports_vision" 'FAIL +glm-5.3-flash lacks supports_vision' hs_run
hs_apply() {
  hs_run --apply >/dev/null || return 1
  grep -A1 '^      glm-5.3-flash:$' "$HS/home/.hermes/config.yaml" | grep -q '^        supports_vision: true$' &&
    ls "$HS/home/.hermes"/config.yaml.backup.* >/dev/null 2>&1 &&
    [ -e "$HS/home/.hermes/.on-kanban" ] && [ -e "$HS/home/.hermes/.on-computer_use" ] &&
    [ -e "$HS/home/.hermes/kanban.db" ] && [ "$(cat "$HS/home/.hermes/.cfg-memory.write_approval")" = true ] &&
    [ -L "$HS/home/.hermes/skills/autonomous-ai-agents/coding-stack" ]
}
check "hermes-setup --apply sets vision (with a backup), toolsets, kanban, approvals and the skill" hs_apply
hs_idempotent() {
  local before; before=$(cat "$HS/home/.hermes/config.yaml")
  hs_run --apply >/dev/null && [ "$(cat "$HS/home/.hermes/config.yaml")" = "$before" ] &&
    [ "$(grep -c supports_vision "$HS/home/.hermes/config.yaml")" = 1 ]
}
check "hermes-setup --apply twice changes nothing more" hs_idempotent
# macOS: cua-driver starts its shared daemon only from /Applications/CuaDriver.app, and Hermes
# keeps the app under ~/.hermes/tools, so the setup keeps a link to the build Hermes selected
HS_LINK="$HS/Applications/CuaDriver.app"; mkdir -p "$HS/Applications"
for v in 9.9.8 9.9.9; do
  mkdir -p "$HS/home/.hermes/tools/cua-driver-$v-darwin-arm64/CuaDriver.app/Contents/MacOS"
  printf '#!/bin/sh\n' > "$HS/home/.hermes/tools/cua-driver-$v-darwin-arm64/CuaDriver.app/Contents/MacOS/cua-driver"
  chmod +x "$HS/home/.hermes/tools/cua-driver-$v-darwin-arm64/CuaDriver.app/Contents/MacOS/cua-driver"
done
hs_app() { echo "$HS/home/.hermes/tools/cua-driver-$1-darwin-arm64/CuaDriver.app"; }
hs_mac() { HERMES_SETUP_OS=Darwin hs_run "$@"; }
hs_link_reported() {
  local out; out=$(hs_mac 2>&1)
  grep -qE 'FAIL +.*/Applications/CuaDriver\.app missing' <<<"$out" && [ ! -e "$HS_LINK" ] && [ ! -L "$HS_LINK" ]
}
check "hermes-setup (macOS) reports a missing CuaDriver.app link and does not create it" hs_link_reported
hs_link_applied() {
  hs_mac --apply >/dev/null 2>&1
  [ "$(readlink "$HS_LINK")" = "$(hs_app 9.9.9)" ] && hs_mac 2>&1 | grep -qE 'PASS +.*CuaDriver\.app → current driver app'
}
check "hermes-setup --apply links CuaDriver.app to the newest driver app, and then passes" hs_link_applied
hs_link_follows_selection() {
  local out sel; sel="$(hs_app 9.9.8)/Contents/MacOS/cua-driver"
  out=$(FAKE_CUA="$sel" hs_mac 2>&1)
  grep -qE 'FAIL +.*points at another driver build' <<<"$out" || { echo "stale link not reported: $out"; return 1; }
  [ "$(readlink "$HS_LINK")" = "$(hs_app 9.9.9)" ] || { echo "report-only moved the link"; return 1; }
  FAKE_CUA="$sel" hs_mac --apply >/dev/null 2>&1
  [ "$(readlink "$HS_LINK")" = "$(hs_app 9.9.8)" ]
}
check "hermes-setup follows the driver Hermes selected: a stale link fails, --apply repoints it" hs_link_follows_selection
hs_link_keeps_real_app() {
  rm -f "$HS_LINK"; mkdir -p "$HS_LINK/Contents"
  local out; out=$(hs_mac --apply 2>&1)
  [ -d "$HS_LINK/Contents" ] && [ ! -L "$HS_LINK" ] && grep -qE 'INFO +.*separate copy' <<<"$out"
}
check "hermes-setup leaves a real CuaDriver.app in place" hs_link_keeps_real_app
hs_link_macos_only() {
  rm -rf "$HS_LINK"
  HERMES_SETUP_OS=Linux hs_run --apply >/dev/null 2>&1
  [ ! -e "$HS_LINK" ] && [ ! -L "$HS_LINK" ]
}
check "hermes-setup makes no CuaDriver.app link on Linux" hs_link_macos_only
# A work-only device: setup_work_hermes.py gives vision to the local model, not to glm
hs_work_vision() {
  local w="$WORK/hermes-work" out
  mkdir -p "$w/.hermes" "$w/.config/ai-policy"; : > "$w/.config/ai-policy/device-models.conf"
  printf 'providers:\n  server1:\n    models:\n      glm-5.3-flash:\n        supports_vision: false\n' > "$w/.hermes/config.yaml"
  out=$(HS_HOME="$w" hs_run 2>&1)
  ! grep -q 'supports_vision' <<<"$out" && grep -qE 'INFO +work-only device' <<<"$out" ||
    { echo "$out"; return 1; }
  rm -f "$w/.config/ai-policy/device-models.conf"
  HS_HOME="$w" hs_run 2>&1 | grep -qE "FAIL +add 'supports_vision: true'"
}
check "hermes-setup leaves vision to the company installer on a work-only device, and still fails elsewhere" hs_work_vision

echo "== ssh-doctor"
if command -v ssh-agent >/dev/null; then
  SD="$WORK/sshbad"; mkdir -p "$SD/.ssh"; chmod 755 "$SD/.ssh"
  : > "$SD/.ssh/id_test"; chmod 644 "$SD/.ssh/id_test"
  printf 'Host box\n    HostName 10.9.9.9\n    IdentityFile %s/.ssh/missing\n    IdentitiesOnly yes\n' "$SD" > "$SD/.ssh/config"
  ssh_doctor_bad() {
    bash -c "eval \$(ssh-agent -s) >/dev/null; export HOME='$SD'; source '$REPO/shared/zsh/.zsh_network' >/dev/null 2>&1;
             ssh-doctor; rc=\$?; kill \$SSH_AGENT_PID; exit \$rc"
  }
  expect "ssh-doctor: private key readable by others" 'private key .*id_test is 644' ssh_doctor_bad
  expect "ssh-doctor: agent without keys" 'agent is running but has no keys' ssh_doctor_bad
  expect "ssh-doctor: IdentitiesOnly with a missing key" 'Host box: IdentitiesOnly yes' ssh_doctor_bad
  if [[ "$(uname -s)" == Darwin ]]; then
    expect "ssh-doctor: macOS agent advice keeps the passphrase in the Keychain" 'ssh-add --apple-use-keychain' ssh_doctor_bad
    expect "ssh-doctor: macOS config that won't re-add keys after a reboot" "keys don't come back after a reboot" ssh_doctor_bad
  fi
fi

echo "== harden.sh logic"
# Linux sysctl check against a fake /proc/sys: stricter values pass, weaker
# ones and unreadable ones fail (an unreadable key used to pass silently)
sysctl_fake() {
  local P="$WORK/proc-$1" fn
  fn=$(sed -n '/^rp_filter_value()/,/^check_sysctl()/p' "$REPO/linux/harden.sh")
  mkdir -p "$P"
  bash -c "$fn"$'\n''command(){ return 1; }; sysctl(){ echo 0; }; sysctl_settings' | grep -v '^#' | grep -v '\*' |
    while IFS== read -r k v; do mkdir -p "$P/$(dirname "${k//.//}")"; echo "$v" > "$P/${k//.//}"; done
  mkdir -p "$P/net/ipv4/conf/eth0"; echo 1 > "$P/net/ipv4/conf/eth0/rp_filter"
  case "$1" in
    stricter) echo 2 > "$P/kernel/yama/ptrace_scope" ;;
    weak) echo 0 > "$P/kernel/kptr_restrict"; echo 2 > "$P/net/ipv4/conf/eth0/rp_filter"
          chmod 000 "$P/net/core/bpf_jit_harden" ;;
  esac
  # sudo stubbed to fail: CI runners have passwordless sudo, which would read it anyway
  PROC_SYS="$P" bash -c "$fn"$'\n''command(){ return 1; }; sysctl(){ echo 0; }; sudo(){ return 1; }; p=$(sysctl_problems); echo "${p:-PASS}"'
  chmod 644 "$P/net/core/bpf_jit_harden" 2>/dev/null
}
expect "linux sysctl: stricter value passes" '^PASS$' sysctl_fake stricter
expect "linux sysctl: weak kptr_restrict fails" 'kernel.kptr_restrict=0' sysctl_fake weak
expect "linux sysctl: loose per-interface rp_filter fails" 'eth0.rp_filter=2' sysctl_fake weak
expect "linux sysctl: unreadable key is reported, not passed" 'bpf_jit_harden unreadable' sysctl_fake weak
# SSH lockout guard: only a working key allows keys-only SSH
key_problem() {
  local h="$WORK/keys-$1" fn
  mkdir -p "$h/.ssh"; chmod 700 "$h/.ssh"
  case "$1" in
    rsa2048) ssh-keygen -q -t rsa -b 2048 -N '' -f "$h/k" ;;
    *) ssh-keygen -q -t ed25519 -N '' -f "$h/k" ;;
  esac
  cp "$h/k.pub" "$h/.ssh/authorized_keys"; chmod 600 "$h/.ssh/authorized_keys"
  local user=alice; [[ "$1" == root ]] && user=root
  fn=$(sed -n '/^writable_by_others()/,/^check_sshd()/p' "$REPO/linux/harden.sh" | grep -v '^check_sshd')
  TARGET_USER=$user TARGET_HOME=$h bash -c "$fn"$'\n''r=$(ssh_key_problem); echo "${r:-OK}"'
}
expect "linux ssh: ed25519 key allows keys-only" '^OK$' key_problem ed25519
expect "linux ssh: RSA-2048 only is refused" 'RSA key of 3072' key_problem rsa2048
expect "linux ssh: running as root is refused" 'running as root' key_problem root
if [[ "$OS" == Darwin ]]; then
  harden_mac_runs() {
    local err; err=$(/bin/bash "$REPO/macos/harden.sh" 2>&1 >/dev/null)
    [[ -z "$err" ]] || { echo "$err"; return 1; }
  }
  check "macos/harden.sh --check runs without errors" harden_mac_runs
fi
if [[ "$OS" == Linux ]]; then
  harden_linux_runs() {
    local out err; out=$(bash "$REPO/linux/harden.sh" 2>"$WORK/harden.err")
    err=$(cat "$WORK/harden.err")
    grep -q '^Summary:' <<< "$out" && [[ -z "$err" ]] || { echo "$out"; echo "$err"; return 1; }
  }
  check "linux/harden.sh --check runs on real Linux without errors" harden_linux_runs
fi

echo "== Gas Town installer (Linux)"
# Pinned sums are complete; a matching archive installs, a mismatch installs nothing
gastown_fetch_checked() {
  local d="$WORK/gtfetch"; mkdir -p "$d/src"
  printf '#!/bin/sh\necho gt\n' > "$d/src/gt"; chmod +x "$d/src/gt"
  tar -czf "$d/fixture.tar.gz" -C "$d/src" gt
  bash -c '
    source "$1" >/dev/null 2>&1 || exit 1
    d="$2"; problems=0
    for a in amd64 arm64; do
      for n in "gastown_${GASTOWN_VERSION}_linux_$a.tar.gz" "beads_${BEADS_VERSION}_linux_$a.tar.gz" "dolt-linux-$a.tar.gz"; do
        [[ "$(gastown_sha256 "$n")" =~ ^[0-9a-f]{64}$ ]] || { echo "no pinned sum for $n"; exit 6; }
      done
    done
    note_problem() { problems=$((problems + 1)); }
    curl() { local o; while [[ $# -gt 0 ]]; do [[ "$1" == -o ]] && { o="$2"; shift; }; shift; done; cp "$d/fixture.tar.gz" "$o"; }
    good=$(sha256sum "$d/fixture.tar.gz" | cut -d" " -f1)
    gastown_sha256() { case "$1" in good.tar.gz) echo "$good" ;; bad.tar.gz) printf "%064d\n" 0 ;; esac; }
    _fetch_checked https://x/good.tar.gz good.tar.gz gt "$d/out/good" && [[ -x "$d/out/good" ]] || { echo "good archive not installed"; exit 2; }
    _fetch_checked https://x/bad.tar.gz bad.tar.gz gt "$d/out/bad" && { echo "bad archive accepted"; exit 3; }
    [[ ! -e "$d/out/bad" && $problems -eq 1 ]] || { echo "bad archive installed or not reported"; exit 4; }
  ' _ "$REPO/linux/initial_linux_setup.sh" "$d"
}
check "gastown: pinned sums complete; checksum mismatch installs nothing" gastown_fetch_checked

echo "== Hermes fallback chains"
fallback_chain() {
  local h; h="$(mktemp -d)"; mkdir -p "$h/profiles/zf-developer" "$h/profiles/zf-reviewer"
  local providers=$'providers:\n  local:\n    name: local\n  z1:\n    name: z1\n  z2:\n    name: z2\n'
  printf '%smodel:\n  provider: local\n  default: gemma\nfallback_providers: []\n' "$providers" > "$h/config.yaml"
  printf '%smodel:\n  provider: z1\n  default: glm-5.3-flash\n' "$providers" > "$h/profiles/zf-developer/config.yaml"
  printf '%smodel:\n  provider: z1\n  default: glm-5.3-flash\nfallback_providers:\n  - provider: local\n    model: gemma\n' "$providers" > "$h/profiles/zf-reviewer/config.yaml"
  local before; before=$(cat "$h/config.yaml")
  local out; out=$(python3 -I "$REPO/shared/hermes/fallback_chain.py" "$h") && { echo "report passed with empty chains"; return 1; }
  grep -q 'FAIL  profile default' <<<"$out" && grep -q 'PASS  profile zf-reviewer' <<<"$out" || { echo "$out"; return 1; }
  grep -q 'WARN  profile zf-reviewer reviews with the same model as zf-developer' <<<"$out" || { echo "no reviewer warning: $out"; return 1; }
  [ "$(cat "$h/config.yaml")" = "$before" ] || { echo "report changed a file"; return 1; }
  python3 -I "$REPO/shared/hermes/fallback_chain.py" "$h" --apply >/dev/null || { echo "apply left an empty chain"; return 1; }
  grep -q '  - provider: z1' "$h/config.yaml" && grep -q '  - provider: z2' "$h/config.yaml" || { echo "default chain not set"; return 1; }
  ! grep -q '  - provider: z1' "$h/profiles/zf-developer/config.yaml" || { echo "developer chain includes its own primary"; return 1; }
  grep -q '  - provider: z2' "$h/profiles/zf-developer/config.yaml" || { echo "developer chain not set"; return 1; }
  grep -c '^  - provider:' "$h/profiles/zf-reviewer/config.yaml" | grep -qx 1 || { echo "existing chain was changed"; return 1; }
  ls "$h"/config.yaml.backup.* >/dev/null 2>&1 || { echo "no backup"; return 1; }
  rm -rf "$h"
}
check "hermes fallback chains: report only reports; apply fills empty chains without own primary; keeps existing" fallback_chain

echo "== Hermes board doctor"
board_doctor() {
  local d; d="$(mktemp -d)"; mkdir -p "$d/bin" "$d/home"
  printf 'providers:\n  z1:\n    name: z1\n    model: glm-5.3-flash\n  z2:\n    name: z2\n    model: openai/gpt-oss-120b\nmodel:\n  provider: z1\n' > "$d/home/config.yaml"
  cat > "$d/bin/hermes" <<'FAKE'
#!/usr/bin/env python3
import json, os, sys
log = os.environ['FAKE_LOG']; open(log, 'a').write(' '.join(sys.argv[1:]) + '\n')
args = [a for a in sys.argv[1:] if a not in ('kanban',)]
if args[:2] == ['--board', 'zf']: args = args[2:]
cmd = args[0]
out = {
 'assignees': [{'name': 'default', 'on_disk': True}, {'name': 'zf-developer', 'on_disk': True},
               {'name': 'zf-planner', 'on_disk': True}, {'name': 'developer', 'on_disk': False},
               {'name': 'zf-reviewer', 'on_disk': True}, {'name': 'zf-reviewer-2', 'on_disk': True}],
 'diagnostics': [
   {'task_id': 't_orphan', 'title': 'Build it', 'status': 'ready', 'assignee': 'developer',
    'diagnostics': [{'kind': 'stranded_in_ready', 'title': 'Ready for 47m with no worker'}]},
   {'task_id': 't_review', 'title': 'Review it', 'status': 'ready', 'assignee': 'reviewer',
    'diagnostics': [{'kind': 'stranded_in_ready', 'title': 'Ready for 40m with no worker'}]},
   {'task_id': 't_asked', 'title': 'Which page?', 'status': 'blocked', 'assignee': 'zf-planner',
    'diagnostics': [{'kind': 'stuck_in_blocked', 'title': 'Blocked for 2h'}]}],
 'list': [{'id': 't_tokens', 'title': 'Hosted Demo</div>`}<tool_call|><|channel>thought', 'status': 'ready', 'assignee': 'zf-developer'},
          {'id': 't_fresh', 'title': 'Fresh block', 'status': 'blocked', 'assignee': 'zf-developer'}],
 'show': {'events': [{'kind': 'blocked', 'created_at': 100}],
          'comments': [{'author': 'zf-planner', 'body': 'waiting', 'created_at': 110},
                       {'author': 'desktop', 'body': 'ok try it with z2 model', 'created_at': 120}]},
}.get(cmd)
print(json.dumps(out) if out is not None else 'ok')
FAKE
  chmod +x "$d/bin/hermes"
  local out
  out=$(FAKE_LOG="$d/log" HERMES_HOME="$d/home" PATH="$d/bin:$PATH" python3 -I "$REPO/shared/bin/hermes-board-doctor" --board zf) && { echo "report exited 0 with work left"; return 1; }
  grep -q 'would fix: t_orphan: developer -> zf-developer' <<<"$out" || { echo "$out"; return 1; }
  grep -q 'needs a person: t_review: assigned to "reviewer"' <<<"$out" || { echo "ambiguous role not left to a person: $out"; return 1; }
  grep -q 'would fix: t_asked: unblocked (answered by desktop) on z2/openai/gpt-oss-120b as asked' <<<"$out" || { echo "$out"; return 1; }
  grep -q 'would fix: t_tokens: title cleaned ("Hosted Demo")' <<<"$out" || { echo "$out"; return 1; }
  grep -q 'would fix: t_fresh: unblocked (answered by desktop)' <<<"$out" || { echo "fresh blocked card not checked: $out"; return 1; }
  ! grep -qE '^kanban --board zf (reassign|unblock|edit|comment)' "$d/log" || { echo "report mode changed the board"; return 1; }
  : > "$d/log"
  FAKE_LOG="$d/log" HERMES_HOME="$d/home" PATH="$d/bin:$PATH" python3 -I "$REPO/shared/bin/hermes-board-doctor" --board zf --apply >/dev/null
  grep -q '^kanban --board zf reassign t_orphan zf-developer' "$d/log" || { echo "no reassign"; cat "$d/log"; return 1; }
  grep -q '^kanban --board zf unblock t_asked' "$d/log" || { echo "no unblock"; return 1; }
  grep -q '^kanban --board zf set-model t_asked openai/gpt-oss-120b --provider z2' "$d/log" || { echo "model not pinned"; cat "$d/log"; return 1; }
  grep -q '^kanban --board zf edit t_tokens --title Hosted Demo' "$d/log" || { echo "title not cleaned"; return 1; }
  ! grep -q 'reassign t_review' "$d/log" || { echo "guessed an ambiguous role"; return 1; }
  rm -rf "$d"
}
check "hermes board doctor: report changes nothing; apply reassigns orphans, cleans titles, unblocks answers; ambiguous roles go to a person" board_doctor

check "optional local iPhone skill links and conflict handling" python3 -I "$REPO/tests/test_iphone_skill.py"

echo "== Setup dry runs"
# Everything the setup asks comes first; after "Preferences saved" nothing may prompt.
# Every answer must map to a menu entry: "Invalid choice" means numbering drifted.
no_prompts_after() { ! sed -n '/Preferences saved/,$p' "$1" | grep -qE '\(y/n\)|Enter your choice'; }
no_invalid_choice() { ! grep -q 'Invalid choice' "$1"; }
# explain_setup_log LOG: what a failing dry run did, so a CI log says why
explain_setup_log() {
  echo "first prompt after the questions:"
  sed -n '/Preferences saved/,$p' "$1" | grep -m1 -E '\(y/n\)|Enter your choice' || echo "  (none)"
  echo "invalid choices:"
  grep -m5 'Invalid choice' "$1" || echo "  (none)"
  echo "last 15 lines of the log:"
  tail -n 15 "$1"
}
if [[ "$OS" == Darwin ]]; then
  # Answers: editors 9,10,11,12 plus None (13, dropped), every terminal but Warp plus
  # None (9, dropped), all three
  # personal agents run locally, then defaults, Proton None (10), no settings
  # (so no machine-dependent screen-lock/FileVault prompts), secrets, sync.
  MAC_ANSWERS='9,10,11,12,13\n2,3,4,5,6,7,8,9\n1,2,3\n1\n6\n7\n10\n10\nn\n13\n5\nn\ny\ny\n'
  # The answers above need the Mullvad and secrets questions to be asked, so the
  # probes see an empty machine: on a Mac that has Mullvad or secrets set up, the
  # questions were skipped and every later answer landed one question early
  mkdir -p "$WORK/empty-machine"
  empty_machine() {
    HOME="$WORK/empty-machine" SETUP_BREW_PREFIX="" SETUP_APP_DIRS="$WORK/empty-machine" SECRETS_DIR="$WORK/empty-machine/secrets" "$@"
  }
  # A Homebrew with nothing installed, and a PATH without the runner's tools, so the
  # log is the same on a fresh CI runner and on a Mac that has these apps already.
  # install_cask still looks in /Applications itself, so a cask may be reported as
  # already installed instead of queued; installed_cask accepts either.
  mkdir -p "$WORK/empty-brew-bin"
  cat > "$WORK/empty-brew-bin/brew" <<FAKE
#!/bin/sh
case "\$1" in
  list) exit 1 ;;
  info) printf '{"casks":[{"token":"%s","artifacts":[{"app":["%s.app"],"target":"$WORK/empty-machine/%s.app"}]}]}\\n' "\$4" "\$4" "\$4" ;;
esac
exit 0
FAKE
  chmod +x "$WORK/empty-brew-bin/brew"
  # cask_on_its_way LOG TOKEN: queued for the batch install, or already there
  cask_on_its_way() { grep -qE "^Queued $2 for installation\.|^$2 is already installed" "$1"; }
  mac_dry() {
    local log="$WORK/mac.log" status=0 why=()
    printf "$MAC_ANSWERS" | empty_machine env PATH="$WORK/empty-brew-bin:/usr/bin:/bin:/usr/sbin:/sbin" \
      DRY_RUN=1 /bin/bash "$REPO/macos/initial_macos_setup.sh" > "$log" 2>&1 || status=$?
    [[ $status -eq 0 ]] || why+=("the setup exited $status")
    no_prompts_after "$log" || why+=("it asked a question after 'Preferences saved'")
    no_invalid_choice "$log" || why+=("an answer hit 'Invalid choice' (the answers no longer line up)")
    grep -q "paperclipai@" "$log" || why+=("no Paperclip install")
    grep -q "brew install gastown$" "$log" || why+=("no Gas Town install")
    cask_on_its_way "$log" ghostty || why+=("Ghostty neither queued nor installed")
    grep -q "brew install herdr$" "$log" || why+=("no herdr install")
    cask_on_its_way "$log" wave || why+=("Wave neither queued nor installed")
    grep -q "brew install fzf-tab$" "$log" || why+=("no fzf-tab install")
    grep -q "brew install zsh-autosuggestions$" "$log" || why+=("no zsh-autosuggestions install")
    cask_on_its_way "$log" iterm2 || why+=("iTerm2 neither queued nor installed")
    cask_on_its_way "$log" kitty || why+=("kitty neither queued nor installed")
    cask_on_its_way "$log" cmux || why+=("cmux neither queued nor installed")
    grep -q "brew install zellij$" "$log" || why+=("no Zellij install")
    grep -q "cline@" "$log" || why+=("no Cline install")
    cask_on_its_way "$log" antigravity-cli || why+=("Antigravity CLI neither queued nor installed")
    grep -Fq 'Enter your choice (1-13)(Default: 13)' "$log" || why+=("incorrect coding menu range")
    ! grep -qE "^Queued warp |--cask.* warp( |$)" "$log" || why+=("Warp installed without being picked")
    cask_on_its_way "$log" hermes-desktop || why+=("Hermes Desktop neither queued nor installed")
    grep -q "brew install hermes-agent$" "$log" || why+=("no Hermes Agent install")
    grep -q "openclaw@2026.11.6" "$log" || why+=("no pinned OpenClaw install")
    grep -q "brew install zeroclaw$" "$log" || why+=("no ZeroClaw install")
    grep -q "zeroclaw quickstart" "$log" || why+=("no ZeroClaw next step")
    ! grep -q "No code editor" "$log" || why+=("the editor picks were dropped")
    [[ ${#why[@]} -eq 0 ]] && return 0
    printf 'failed: %s\n' "${why[@]}"
    explain_setup_log "$log"
    return 1
  }
  check "macOS setup dry run: exits 0, no prompts after the questions, personal agents local" mac_dry
  mac_dry_no_brew() {
    # Without Homebrew a dry run must not download or run its installer
    local fake="$WORK/no-brew-bin"; mkdir -p "$fake"
    printf '#!/bin/sh\necho "$*" >> "%s/curl.log"\nexit 1\n' "$WORK" > "$fake/curl"; chmod +x "$fake/curl"
    printf "$MAC_ANSWERS" | empty_machine env PATH="$fake:/usr/bin:/bin:/usr/sbin:/sbin" DRY_RUN=1 /bin/bash "$REPO/macos/initial_macos_setup.sh" > "$WORK/mac-nobrew.log" 2>&1 &&
      no_invalid_choice "$WORK/mac-nobrew.log" &&
      grep -q "Would install Homebrew" "$WORK/mac-nobrew.log" &&
      ! grep -qs "Homebrew/install" "$WORK/curl.log" &&
      grep -q '\[dry-run\] brew install --cask antigravity-cli$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install --cask wave$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install fzf$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install fzf-tab$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install zsh-autosuggestions$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install --cask iterm2$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install --cask kitty$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install --cask cmux$' "$WORK/mac-nobrew.log" &&
      grep -q '\[dry-run\] brew install zellij$' "$WORK/mac-nobrew.log" &&
      grep -q "\[dry-run\] brew install --cask hermes-desktop" "$WORK/mac-nobrew.log"
  }
  check "macOS setup dry run without Homebrew: never fetches or runs its installer" mac_dry_no_brew
fi
linux_dry() {
  # Answers: editors 7,8,9,10 plus None (11, dropped), every terminal but Warp plus None
  # (8, dropped), all three personal agents as a server, defaults, no hardening, zsh yes
  # (must still be offered), secrets, sync
  printf '7,8,9,10,11\n2,3,4,5,6,7,8\n1,2,3\n3\n6\n3\n13\nn\ny\ny\ny\n' | env -u DISPLAY -u WAYLAND_DISPLAY -u XDG_CURRENT_DESKTOP HOME="$WORK/linux-home" PATH="/usr/bin:/bin:/usr/sbin:/sbin" SHELL=/bin/bash DRY_RUN=1 bash "$REPO/linux/initial_linux_setup.sh" > "$WORK/linux.log" 2>&1 &&
    no_prompts_after "$WORK/linux.log" && no_invalid_choice "$WORK/linux.log" &&
    grep -Fq 'Enter your choice (1-11)(Default: 11)' "$WORK/linux.log" &&
    grep -q "paperclipai@" "$WORK/linux.log" && grep -q "gt 1.2.1, bd 1.0.4" "$WORK/linux.log" &&
    grep -q "herdr.dev/install.sh" "$WORK/linux.log" && grep -q "ghostty.org" "$WORK/linux.log" &&
    grep -q 'Wave Terminal is a desktop app and desktop apps are off' "$WORK/linux.log" &&
    ! grep -q 'waveterm-linux-.*\.deb' "$WORK/linux.log" &&
    ! grep -qE 'Installing (fzf|zsh-autosuggestions)\.\.\.|download fzf-tab v' "$WORK/linux.log" &&
    grep -q 'kitty is a desktop app and desktop apps are off' "$WORK/linux.log" &&
    grep -q 'Alacritty is a desktop app and desktop apps are off' "$WORK/linux.log" &&
    ! grep -qE 'apt-get install .* (kitty|alacritty|ghostty)$' "$WORK/linux.log" &&
    grep -q 'download Zellij 0\.46\.1 (zellij-.*-unknown-linux-musl\.tar\.gz), check pinned SHA-256' "$WORK/linux.log" &&
    grep -q "cline@" "$WORK/linux.log" &&
    grep -q 'download Antigravity CLI .* (cli_linux_.*\.tar\.gz), check pinned SHA-256, install agy to ~/.local/bin' "$WORK/linux.log" &&
    grep -q "Hermes (server)" "$WORK/linux.log" &&
    grep -q "OPENCLAW_VERSION=2026.11.6 OPENCLAW_NO_ONBOARD=1 OPENCLAW_NO_PROMPT=1" "$WORK/linux.log" &&
    grep -q "ZeroClaw 0.9.0" "$WORK/linux.log" && grep -q "enable-linger" "$WORK/linux.log" &&
    grep -q "zeroclaw service install" "$WORK/linux.log" &&
    grep -q "Would make .* your login shell" "$WORK/linux.log"
}
check "Linux setup dry run: exits 0, no prompts after the questions" linux_dry
linux_dry_desktop_uppercase() {
  # "Y" and "YES" are yes: desktop apps, Warp's repo and Mullvad must follow.
  # OpenClaw as a client installs nothing on Linux, only prints how to connect.
  printf 'Y\n\n1,4,5,6\n2\n2\n6\n3\n\nYES\n13\nn\nn\nn\nn\n' | DISPLAY=:0 SHELL=/bin/bash DRY_RUN=1 bash "$REPO/linux/initial_linux_setup.sh" > "$WORK/linux-desktop.log" 2>&1 &&
    no_prompts_after "$WORK/linux-desktop.log" && no_invalid_choice "$WORK/linux-desktop.log" &&
    grep -q "Adding Warp's apt repository" "$WORK/linux-desktop.log" &&
    grep -qE 'apt-get install .* kitty$|^kitty is already installed' "$WORK/linux-desktop.log" &&
    grep -qE 'apt-get install .* alacritty$|^alacritty is already installed' "$WORK/linux-desktop.log" &&
    grep -q 'waveterm-linux-.*\.deb, check pinned SHA-256, apt install Wave Terminal' "$WORK/linux-desktop.log" &&
    grep -q 'download fzf-tab v.*check pinned SHA-256' "$WORK/linux-desktop.log" &&
    grep -qE 'Installing zsh-autosuggestions\.\.\.|^zsh-autosuggestions is already installed' "$WORK/linux-desktop.log" &&
    grep -q "Adding Mullvad's apt repository" "$WORK/linux-desktop.log" &&
    grep -q "OpenClaw (client)" "$WORK/linux-desktop.log" &&
    ! grep -q "openclaw.ai/install.sh" "$WORK/linux-desktop.log"
}
check "Linux setup dry run: Y/YES answers count as yes; client mode installs nothing" linux_dry_desktop_uppercase
# Ghostty comes from apt only where the release packages it (Ubuntu 26.04+);
# elsewhere it stays a next step. A fake apt-cache decides, not this machine.
linux_ghostty_source() {
  local d="$WORK/ghostty-apt" out
  rm -rf "$d"; mkdir -p "$d/with" "$d/without"
  printf '#!/bin/sh\nprintf "ghostty:\\n  Installed: (none)\\n  Candidate: 1.3.0~us1-0ubuntu1.2\\n"\n' > "$d/with/apt-cache"
  printf '#!/bin/sh\nprintf "N: Unable to locate package %%s\\n" "$2"\n' > "$d/without/apt-cache"
  printf '#!/bin/sh\nexit 1\n' > "$d/with/dpkg-query"
  cp "$d/with/dpkg-query" "$d/without/dpkg-query"
  chmod +x "$d"/*/*
  out=$(PATH="$d/with:/usr/bin:/bin" DRY_RUN=1 bash -c '
    source "$1"; INSTALL_DESKTOP_APPS=y; TERMINAL_CHOICES=(2); install_terminals; printf "next: %s\n" "${NEXT_STEPS[@]}"' _ "$REPO/linux/initial_linux_setup.sh" 2>&1)
  grep -qE 'apt-get install .* ghostty$' <<< "$out" && ! grep -q '^next: Ghostty' <<< "$out" ||
    { echo "with an apt candidate: $out"; return 1; }
  out=$(PATH="$d/without:/usr/bin:/bin" DRY_RUN=1 bash -c '
    source "$1"; INSTALL_DESKTOP_APPS=y; TERMINAL_CHOICES=(2); install_terminals; printf "next: %s\n" "${NEXT_STEPS[@]}"' _ "$REPO/linux/initial_linux_setup.sh" 2>&1)
  ! grep -q 'apt-get install' <<< "$out" && grep -q '^next: Ghostty: .*ghostty.org/docs/install/binary' <<< "$out" ||
    { echo "without an apt candidate: $out"; return 1; }
}
check "Linux setup: Ghostty from apt where the release has it, else the install page" linux_ghostty_source
choices_none_dropped() {
  # shellcheck disable=SC1091
  (REPO_ROOT="$REPO"; source "$REPO/shared/setup/common.sh"
   [[ "$(parse_choices "1,13" 13 | xargs)" == "1" ]] &&
   [[ "$(parse_choices "13" 13 | xargs)" == "13" ]] &&
   [[ "$(parse_choices " 2, 2,3" | xargs)" == "2 3" ]] &&
   is_yes Y && is_yes yes && is_yes YES && ! is_yes n && ! is_yes "" && ! is_yes yesterday)
}
check "setup choices: None is dropped next to real picks; y/Y/yes/YES are yes" choices_none_dropped

# Enter at every question must choose nothing from any list. None is the last
# item of each list, so every prompt's default must equal its highest number.
lists_default_to_none() {
  local log="$1" prompts
  prompts=$(grep -oE '\(1-[0-9]+\)\(Default: [0-9]+\)' "$log")
  [[ $(wc -l <<< "$prompts") -ge 4 ]] || { echo "found too few list prompts"; return 1; }
  sed -E 's/\(1-([0-9]+)\)\(Default: ([0-9]+)\)/\1 \2/' <<< "$prompts" |
    awk '$1 != $2 { print "a list defaults to item " $2 " of " $1; bad = 1 } END { exit bad }' || return 1
  ! grep -E '^ *[0-9]+\. .*\(Default\)' "$log" | grep -v 'None (Default)' | grep -q . ||
    { echo "an item other than None is labelled the default"; return 1; }
  grep -q "No code editor or agent selected" "$log" && grep -q "No DFP tools selected" "$log" &&
    grep -q "No vibe-coding setup selected" "$log" || { echo "an empty answer selected something"; return 1; }
}
if [[ "$OS" == Darwin ]]; then
  mac_defaults_none() {
    DRY_RUN=1 /bin/bash "$REPO/macos/initial_macos_setup.sh" < /dev/null > "$WORK/mac-none.log" 2>&1 || return 1
    lists_default_to_none "$WORK/mac-none.log"
  }
  check "macOS setup: Enter at every list picks None" mac_defaults_none
fi
linux_defaults_none() {
  SHELL=/bin/bash DRY_RUN=1 bash "$REPO/linux/initial_linux_setup.sh" < /dev/null > "$WORK/linux-none.log" 2>&1 || return 1
  lists_default_to_none "$WORK/linux-none.log"
}
check "Linux setup: Enter at every list picks None" linux_defaults_none

echo "== Setup: what is already installed"
# A fake machine: Homebrew prefix, /Applications, npm root, flatpak and dpkg, so the
# marks never depend on what this computer has
fake_machine() {
  local d="$WORK/fake-machine"
  rm -rf "$d"
  mkdir -p "$d/brew/Cellar" "$d/brew/Caskroom/keepassxc" "$d/brew/opt/exiftool" "$d/brew/opt/mat2" \
    "$d/apps/Cursor.app" "$d/apps/Microsoft Word.app" "$d/apps/Mullvad VPN.app" \
    "$d/npm/orcastrator" "$d/brew/Caskroom/antigravity-cli" "$d/flatpak/com.bitwarden.desktop" "$d/bin" "$d/home" \
    "$d/brew/Caskroom/wave" "$d/apps/Hermes.app" "$d/npm/cline" "$d/home/.local/bin" \
    "$d/brew/Caskroom/kitty" "$d/apps/iTerm.app" "$d/brew/opt/zellij"
  echo '{}' > "$d/npm/orcastrator/package.json"
  echo '{}' > "$d/npm/cline/package.json"
  # herdr where its Linux installer puts it (not on PATH); ZeroClaw's client only
  printf '#!/bin/sh\n' > "$d/home/.local/bin/herdr"
  printf '#!/bin/sh\n' > "$d/home/.local/bin/zellij"
  printf '#!/bin/sh\n' > "$d/home/.local/bin/agy"
  printf '#!/bin/sh\n' > "$d/bin/zerocode"
  # dpkg-query knows two packages; gt is the only orchestrator binary present
  printf '#!/bin/sh\ncase "$3" in keepassxc|lynis|warp-terminal|alacritty) printf "install ok installed";; *) exit 1;; esac\n' > "$d/bin/dpkg-query"
  printf '#!/bin/sh\n' > "$d/bin/gt"
  # If --installed ever fell through to the installer, it would meet these
  # instead of the real sudo, Homebrew and downloads
  printf '#!/bin/sh\nexit 1\n' > "$d/bin/sudo"
  printf '#!/bin/sh\nexit 1\n' > "$d/bin/curl"
  printf '#!/bin/sh\nexit 0\n' > "$d/bin/brew"
  chmod +x "$d/bin/dpkg-query" "$d/bin/gt" "$d/bin/sudo" "$d/bin/curl" "$d/bin/brew" "$d/bin/zerocode" "$d/home/.local/bin/herdr" \
    "$d/home/.local/bin/zellij" "$d/home/.local/bin/agy"
  echo "$d"
}
# on_fake DIR COMMAND...: run with every probe pointed at the fake machine
# (DRY_RUN as well, so nothing here can install even by mistake)
on_fake() {
  local d="$1"; shift
  DRY_RUN=1 HOME="$d/home" SECRETS_DIR="$d/home/Git/secrets" SETUP_BREW_PREFIX="$d/brew" SETUP_APP_DIRS="$d/apps" SETUP_NPM_ROOTS="$d/npm" \
    SETUP_FLATPAK_DIRS="$d/flatpak" PATH="$d/bin:/usr/bin:/bin" "$@"
}
FM=$(fake_machine)

probes() {
  on_fake "$FM" bash -c '
    REPO_ROOT="$1"; source "$1/shared/setup/common.sh"
    cask_app() { [[ "$1" == microsoft-word ]] && echo "Microsoft Word.app"; }
    fail() { echo "$1"; exit 1; }
    is_present cask:keepassxc || fail "cask in the Caskroom not found"
    is_present cask:microsoft-word || fail "cask installed outside Homebrew (app bundle) not found"
    is_present cask:bitwarden && fail "absent cask reported present"
    is_present formula:mat2 || fail "formula opt link not found"
    is_present formula:sevenzip && fail "absent formula reported present"
    is_present app:Cursor.app || fail "app bundle not found"
    is_present npm:orcastrator || fail "global npm package not found"
    is_present npm:paperclipai && fail "absent npm package reported present"
    is_present flatpak:com.bitwarden.desktop || fail "flatpak app not found"
    is_present deb:keepassxc || fail "deb package not found"
    is_present deb:rkhunter && fail "absent deb package reported present"
    is_present cmd:gt || fail "command on PATH not found"
    is_present path:"$HOME" || fail "path not found"
    [[ "$(menu_item "1. A" cask:keepassxc)" == "1. A  [installed]" ]] || fail "installed item not marked"
    [[ "$(menu_item "2. B" cask:bitwarden)" == "2. B" ]] || fail "absent item marked"
    [[ "$(menu_item "3. C" "cask:nope|app:Cursor.app")" == "3. C  [installed]" ]] || fail "alternative probe ignored"
    [[ "$(menu_item "4. D" formula:exiftool formula:mat2 formula:sevenzip)" == "4. D  [partly installed; missing: sevenzip]" ]] ||
      fail "partly installed item: $(menu_item "4. D" formula:exiftool formula:mat2 formula:sevenzip)"
    out=$(installed_summary Tools deb:keepassxc deb:rkhunter)
    [[ "$out" == "Tools: 1 of 2 installed"*"not installed: rkhunter" ]] || fail "summary: $out"
  ' _ "$REPO"
}
check "setup probes: cask, app bundle, formula, npm, flatpak, deb, command; marks all/partly/none" probes

# --installed prints the marked menus, asks nothing, and runs no installer
mac_installed() {
  local out
  out=$(on_fake "$FM" /bin/bash "$REPO/macos/initial_macos_setup.sh" --installed < /dev/null) || { echo "exit $?"; return 1; }
  grep -qx "2. Cursor  \[installed\]" <<< "$out" || { echo "Cursor.app not marked"; echo "$out"; return 1; }
  grep -qx "1. Visual Studio Code" <<< "$out" || { echo "VS Code marked or missing"; return 1; }
  grep -qx "  1. KeePassXC (offline vault file)  \[installed\]" <<< "$out" || { echo "KeePassXC not marked"; return 1; }
  grep -q "1. Office (Word, Excel, PowerPoint)  \[partly installed; missing: microsoft-excel microsoft-powerpoint\]" <<< "$out" ||
    { echo "Office not partly marked"; return 1; }
  grep -q "8. Orca .*\[installed\]" <<< "$out" || { echo "Orca not marked"; return 1; }
  grep -q "11. Cline .*\[installed\]" <<< "$out" || { echo "Cline not marked"; return 1; }
  grep -q '^12\. Google Antigravity CLI .*\[installed\]' <<< "$out" || { echo "Antigravity CLI not marked"; return 1; }
  ! grep -q "Hermes Agent (Nous Research, CLI)" <<< "$out" || { echo "Hermes still in the coding menu"; return 1; }
  grep -qx "1. Warp" <<< "$out" || { echo "Warp marked or missing"; return 1; }
  grep -qx "4. Wave Terminal (with fuzzy Tab completion for zsh)  \[partly installed; missing: fzf fzf-tab zsh-autosuggestions\]" <<< "$out" ||
    { echo "Wave not partly marked"; return 1; }
  grep -qx "Which terminals would you like to install?" <<< "$out" || { echo "terminals menu missing"; return 1; }
  grep -q "^5\. iTerm2 .*\[installed\]" <<< "$out" || { echo "iTerm.app not marked"; return 1; }
  grep -q "^6\. kitty .*\[installed\]" <<< "$out" || { echo "kitty cask not marked"; return 1; }
  grep -qE "^7\. cmux .*macOS 14\+\)$" <<< "$out" || { echo "cmux marked or missing"; return 1; }
  grep -q "^8\. Zellij .*\[installed\]" <<< "$out" || { echo "Zellij formula not marked"; return 1; }
  grep -qx "9. None (Default)" <<< "$out" || { echo "None is not item 9"; return 1; }
  grep -q "^1\. Hermes Agent .*\[installed\]" <<< "$out" || { echo "Hermes Desktop not marked"; return 1; }
  grep -qE "^2\. OpenClaw .*Node\)$" <<< "$out" || { echo "OpenClaw marked or missing"; return 1; }
  grep -q "^3\. ZeroClaw .*\[installed\]" <<< "$out" || { echo "ZeroClaw client not marked"; return 1; }
  grep -q "Mullvad apps .*\[partly installed; missing: mullvad-browser\]" <<< "$out" || { echo "Mullvad not partly marked"; return 1; }
  grep -q "^Command-line tools: 0 of " <<< "$out" || { echo "no command-line summary"; return 1; }
  ! grep -qE "Enter your choice|\(y/n\)|Installing|Queued" <<< "$out" || { echo "it asked or installed something"; return 1; }
}
check "macOS setup --installed: marks what is present, asks and installs nothing" mac_installed
linux_installed() {
  local out
  out=$(on_fake "$FM" bash "$REPO/linux/initial_linux_setup.sh" --installed < /dev/null) || { echo "exit $?"; return 1; }
  grep -qx "  1. KeePassXC (offline vault file)  \[installed\]" <<< "$out" || { echo "KeePassXC not marked"; echo "$out"; return 1; }
  grep -q "  2. Bitwarden .*\[installed\]" <<< "$out" || { echo "Bitwarden flatpak not marked"; return 1; }
  grep -q "  9. Lynis and rkhunter .*\[partly installed; missing: rkhunter\]" <<< "$out" || { echo "Lynis not partly marked"; return 1; }
  grep -q "8. Gas Town .*\[partly installed; missing: bd dolt\]" <<< "$out" || { echo "Gas Town not partly marked"; return 1; }
  grep -q "9. Cline .*\[installed\]" <<< "$out" || { echo "Cline not marked"; return 1; }
  grep -q '^10\. Google Antigravity CLI .*\[installed\]' <<< "$out" || { echo "Antigravity CLI not marked"; return 1; }
  grep -q "^1\. Warp .*\[installed\]" <<< "$out" || { echo "Warp deb not marked"; return 1; }
  grep -q "^3\. herdr .*\[installed\]" <<< "$out" || { echo "herdr in ~/.local/bin not marked"; return 1; }
  grep -qE "^4\. Wave Terminal .*desktop only\)$" <<< "$out" || { echo "Wave marked or missing"; return 1; }
  grep -qE "^5\. kitty .*desktop only\)$" <<< "$out" || { echo "kitty marked or missing"; return 1; }
  grep -q "^6\. Alacritty .*\[installed\]" <<< "$out" || { echo "Alacritty deb not marked"; return 1; }
  grep -q "^7\. Zellij .*\[installed\]" <<< "$out" || { echo "Zellij in ~/.local/bin not marked"; return 1; }
  grep -qx "8. None (Default)" <<< "$out" || { echo "None is not item 8"; return 1; }
  grep -qE "^1\. Hermes Agent .*Python\)$" <<< "$out" || { echo "Hermes marked on Linux by a macOS probe"; return 1; }
  grep -q "^3\. ZeroClaw .*\[installed\]" <<< "$out" || { echo "ZeroClaw client not marked"; return 1; }
  grep -qx "3. Claude Code (CLI)" <<< "$out" || { echo "Claude Code marked or missing"; return 1; }
  ! grep -qE "Enter your choice|\(y/n\)|Installing" <<< "$out" || { echo "it asked or installed something"; return 1; }
}
check "Linux setup --installed: marks what is present, asks and installs nothing" linux_installed
setup_bad_option() {
  bash "$REPO/linux/initial_linux_setup.sh" --nope < /dev/null > "$WORK/badopt.log" 2>&1
  [[ $? -eq 2 ]] && grep -q "Unknown option: --nope" "$WORK/badopt.log" && ! grep -q "Enter your choice" "$WORK/badopt.log"
}
check "setup: an unknown option stops before any question" setup_bad_option

# Mullvad and secrets are not asked about again once they are there
skips_answered_questions() {
  local d="$WORK/fake-done" out
  rm -rf "$d"; cp -R "$FM" "$d"
  mkdir -p "$d/apps/Mullvad Browser.app" "$d/home/.config/sops/age" "$d/home/Git/secrets"
  echo file > "$d/home/.config/sops/age/backend"; : > "$d/home/Git/secrets/.sops.yaml"
  out=$(on_fake "$d" bash -c '
    source "$1" >/dev/null 2>&1 || exit 1
    screen_lock_is_immediate() { return 0; }
    fdesetup() { echo "FileVault is On."; }
    gather_user_preferences < /dev/null
    echo "MULLVAD=$INSTALL_MULLVAD SECRETS=$SETUP_SECRETS"
  ' _ "$REPO/macos/initial_macos_setup.sh") || { echo "$out"; return 1; }
  grep -q "Mullvad apps .* are already installed" <<< "$out" && grep -q "secrets .* already set up" <<< "$out" &&
    grep -qx "MULLVAD=n SECRETS=n" <<< "$out" && ! grep -q "install Mullvad apps" <<< "$out" && ! grep -q "Set it up now" <<< "$out" ||
    { echo "$out"; return 1; }
}
check "setup: Mullvad and secrets are not asked about when already there" skips_answered_questions

echo ""
echo "$PASSED passed, $FAILED failed"
for f in "${FAILURES[@]}"; do echo "  failed: $f"; done
[[ "$WORK" == */dotfiles-tests.* ]] && rm -rf "$WORK"
[[ $FAILED -eq 0 ]]
