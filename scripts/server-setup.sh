#!/usr/bin/env bash
# Runs on the server, sent there by scripts/cloud.sh. Ubuntu 24.04, as root. Safe to repeat.
set -euo pipefail

main() {
  local wallet=$1 app=/opt/hwnet data=/var/lib/hwnet
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  . /etc/os-release
  [ "$ID $VERSION_ID" = "ubuntu 24.04" ] || { echo "This server runs $PRETTY_NAME; please choose Ubuntu 24.04."; exit 1; }

  echo "1/4 system packages (a new server may first finish its own setup)"
  if command -v cloud-init >/dev/null; then cloud-init status --wait >/dev/null || true; fi
  apt-get -o DPkg::Lock::Timeout=600 -qq update
  apt-get -o DPkg::Lock::Timeout=600 -qq install -y git python3-venv ufw unattended-upgrades >/dev/null

  echo "2/4 code"
  if [ -d "$app/.git" ]; then git -C "$app" pull -q --ff-only; else git clone -q "${REPO:-https://github.com/chengxiaoyu168/hwnet.git}" "$app"; fi
  [ -x "$app/.venv/bin/python" ] || python3 -m venv "$app/.venv"
  "$app/.venv/bin/pip" install -q --disable-pip-version-check -r "$app/requirements.txt"

  echo "3/4 service and firewall"
  id hwnet >/dev/null 2>&1 || useradd --system --home-dir "$data" --shell /usr/sbin/nologin hwnet
  install -d -o hwnet -g hwnet -m 700 "$data"

  # the miners listen on 127.0.0.1, so SSH is the only port that has to be open
  ufw allow OpenSSH >/dev/null
  ufw --force enable >/dev/null
  # we got in with a key; passwords are what bots try all day
  echo "PasswordAuthentication no" > /etc/ssh/sshd_config.d/00-hwnet.conf
  systemctl reload ssh 2>/dev/null || true

  cat > /etc/systemd/system/hwnet.service <<UNIT
[Unit]
Description=hwnet testnet nodes
Wants=network-online.target
After=network-online.target
ConditionPathExists=$data/deploy/test.json

[Service]
User=hwnet
WorkingDirectory=$data
Environment=HOME=$data PYTHONPATH=$app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ExecStart=$app/.venv/bin/python -m hwnet.deploy run --wallet $wallet
Restart=always
RestartSec=30
NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$data

[Install]
WantedBy=multi-user.target
UNIT

  # a connection can hang without an error: restart when a validator has finished no round for 3 hours
  cat > /usr/local/bin/hwnet-check <<'CHECK'
#!/usr/bin/env bash
set -euo pipefail
limit=10800
systemctl is-active -q hwnet || exit 0
started=$(( $(systemctl show hwnet -p ActiveEnterTimestampMonotonic --value) / 1000000 ))
now=$(cut -d. -f1 /proc/uptime)
(( now - started > limit )) || exit 0
for d in /var/lib/hwnet/state/*/; do
  if [ -z "$(find "$d" -name 'report-*.json' -mmin -$((limit / 60)) -print -quit)" ]; then
    echo "no finished round in $d for 3 hours, restarting"
    exec systemctl restart hwnet
  fi
done
CHECK
  chmod 755 /usr/local/bin/hwnet-check
  printf '[Unit]\nDescription=Restart hwnet when it hangs\n\n[Service]\nType=oneshot\nExecStart=/usr/local/bin/hwnet-check\n' > /etc/systemd/system/hwnet-check.service
  printf '[Unit]\nDescription=Check hwnet every 15 minutes\n\n[Timer]\nOnBootSec=15min\nOnUnitActiveSec=15min\n\n[Install]\nWantedBy=timers.target\n' > /etc/systemd/system/hwnet-check.timer
  systemctl daemon-reload
  systemctl try-restart hwnet

  echo "4/4 connection to the testnet"
  cd "$app"
  .venv/bin/python -c "from hwnet import chain; print('testnet block', chain.connect('test').block)"
  echo "The server is ready."
}

# read the whole script before anything below can swallow the rest of it from stdin
main "$@" </dev/null
