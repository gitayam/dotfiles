#!/bin/sh
# sandbox-exec for DeepSeek Harness's PATH. dsh's sandbox-local plugin runs each bash
# command as `sandbox-exec -p PROFILE -- bash -c ...`, finding sandbox-exec on PATH. This
# runs the real /usr/bin/sandbox-exec with dsh's own file-write profile plus rules that
# refuse outbound network except loopback (TCP/UDP to 127.0.0.1 and ::1; Unix-domain
# sockets too, which stops DNS) and refuse LaunchServices and Apple Events, so `open URL`
# and osascript cannot hand a URL to an unconfined browser or terminal.
# Only dsh's form is accepted; anything else fails with dsh's runner-failure signature
# ("sandbox-exec: "), so dsh reports the sandbox unavailable instead of running unconfined.
# Keep this file outside every workspace, /tmp and $TMPDIR: dsh lets commands write there.
NET='(deny network-outbound) (allow network-outbound (remote ip "localhost:*")) (deny appleevent-send) (deny mach-lookup (global-name-regex #"^com\.apple\.(coreservices\.launchservicesd|lsd\.)"))'
if [ "$1" = "-p" ] && [ $# -ge 4 ] && [ "$3" = "--" ]; then
  profile=$2
  shift 2
  [ -n "${NETSHIM_LOG:-}" ] && printf '%s pid=%s %s\n' "$(date '+%H:%M:%S')" "$$" "$*" >> "$NETSHIM_LOG"
  exec /usr/bin/sandbox-exec -p "$profile $NET" "$@"
fi
echo "sandbox-exec: network shim refused unexpected arguments" >&2
exit 71
