#!/usr/bin/env bash
# Run the testnet nodes on a small Ubuntu server instead of this computer.
#
#   bash scripts/cloud.sh key                 make an SSH key and copy its public half
#   bash scripts/cloud.sh setup  <server IP>  install the code there; run again to update
#   bash scripts/cloud.sh move   <server IP>  hand the nodes over to the server
#   bash scripts/cloud.sh status <server IP>  is it running, and when was the last round
#   bash scripts/cloud.sh logs   <server IP>  follow the output (Ctrl+C only closes the view)
#   bash scripts/cloud.sh back   <server IP>  stop the server and bring the nodes back here
#
# The wallet is ea-test unless WALLET says otherwise. Coldkeys never leave this computer.
set -euo pipefail
cd "$(dirname "$0")/.."

WALLET=${WALLET:-ea-test}
KEY=$HOME/.ssh/hwnet_server
MARK=deploy/running-on-server
DATA=/var/lib/hwnet
SSH=(ssh -i "$KEY" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new
     -o ConnectTimeout=15 -o ServerAliveInterval=20 -o LogLevel=ERROR)

die() { echo "$*" >&2; exit 1; }
on_server() { "${SSH[@]}" -n "root@$IP" "$@"; }
send() { "${SSH[@]}" "root@$IP" "$@"; }  # the same, with something on stdin
sure() { local a; read -r -p "$1 [y/N] " a; [ "$a" = y ] || [ "$a" = Y ] || die "Stopped. Nothing was changed."; }

make_key() {
  mkdir -p "$HOME/.ssh" && chmod 700 "$HOME/.ssh"
  [ -f "$KEY" ] || ssh-keygen -q -t ed25519 -N "" -C hwnet-server -f "$KEY"
  echo "Public key, safe to paste into the server provider's page:"
  cat "$KEY.pub"
  if command -v pbcopy >/dev/null; then pbcopy < "$KEY.pub"; echo "(already copied, just paste it)"; fi
}

system_proxy() {  # the SOCKS proxy from macOS network settings, as host:port
  command -v scutil >/dev/null || return 0
  scutil --proxy | awk '$1=="SOCKSEnable"{on=$3} $1=="SOCKSProxy"{h=$3} $1=="SOCKSPort"{p=$3} END{if(on==1&&h&&p)print h":"p}'
}

connect() {  # straight to the server, or through the local proxy when that is blocked
  [ -f "$KEY" ] || die "No SSH key yet. First run: bash scripts/cloud.sh key"
  local problem proxy
  problem=$(on_server true 2>&1) && return
  proxy=${PROXY:-$(system_proxy)}
  if [ -n "$proxy" ]; then
    echo "No direct connection; trying the proxy $proxy"
    SSH+=(-o "ProxyCommand=nc -X 5 -x $proxy %h %p")
    problem=$(on_server true 2>&1) && return
  fi
  die "Cannot log in to $IP: $problem"
}

setup() {
  send "bash -s -- '$WALLET'" < scripts/server-setup.sh
}

move() {
  on_server "test -f /etc/systemd/system/hwnet.service" || die "First run: bash scripts/cloud.sh setup $IP"
  if on_server "systemctl is-active -q hwnet"; then die "The nodes already run on $IP. See: bash scripts/cloud.sh status $IP"; fi
  if pgrep -f 'hwnet\.(deploy run|cli (miner|validator))' >/dev/null; then
    die "The nodes still run on this computer. Press Ctrl+C in their window, then run this again."
  fi
  local python=python3
  [ ! -x .venv/bin/python ] || python=.venv/bin/python
  BUNDLE=$(mktemp)
  trap 'rm -f "$BUNDLE"' EXIT
  "$python" -m hwnet.deploy pack --wallet "$WALLET" --out "$BUNDLE"
  sure "Copy these to $IP and start the nodes there?"
  send "umask 077; runuser -u hwnet -- tar -x -C $DATA -f -" < "$BUNDLE"
  echo "$IP" > "$MARK"  # from here on, 'run' refuses to start on this computer
  on_server "systemctl enable -q --now hwnet hwnet-check.timer"
  sleep 15
  status
  echo "Done. This computer may sleep or shut down now."
}

status() {
  send bash -s <<'REMOTE'
echo "service     $(systemctl is-active hwnet), since $(systemctl show hwnet -p ActiveEnterTimestamp --value)"
echo "restarts    $(systemctl show hwnet -p NRestarts --value)"
echo "memory      $(free -m | awk '/^Mem/{print $3" of "$2" MB used"}')"
cd /var/lib/hwnet
for d in state/*/; do
  last=$(ls -t "$d"report-*.json 2>/dev/null | head -1)
  [ -z "$last" ] || echo "last round  $(basename "$d"): $(basename "$last" .json), $(( ($(date +%s) - $(stat -c %Y "$last")) / 60 )) min ago"
done
echo "--- latest output"
journalctl -u hwnet -n 8 --no-pager -o cat
REMOTE
}

logs() { on_server "journalctl -u hwnet -n 40 -f -o cat"; }

back() {
  sure "Stop the nodes on $IP and bring their state back here?"
  on_server "systemctl disable -q --now hwnet-check.timer hwnet; ! systemctl is-active -q hwnet" || die "The server did not stop. Nothing was changed here."
  on_server "tar -c -C $DATA -f - state" | tar -x -o -f - state
  rm -f "$MARK"
  echo "Stopped on the server. To run here again: caffeinate -i python -m hwnet.deploy run --wallet $WALLET"
}

IP=${2:-}
case "${1:-}" in
  key) make_key ;;
  setup|move|status|logs|back)
    [[ $IP =~ ^[0-9.]+$ ]] || die "Add the server's IP address, for example: bash scripts/cloud.sh $1 203.0.113.7"
    connect
    "$1" ;;
  *) sed -n '2,11p' "$0"; exit 1 ;;
esac
