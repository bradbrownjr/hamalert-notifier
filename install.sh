#!/bin/bash
# Install or update hamalert-notifier as a systemd service.
# Usage: sudo ./install.sh <your server's public host name>
set -euo pipefail
cd "$(dirname "$0")"
HOST="${1:-YOUR-SERVER}"
UNIT=/etc/systemd/system/hamalert.service
LIB=/usr/local/lib/hamalert
CONF=/etc/hamalert
[ "$(id -u)" = 0 ] || { echo "Run with sudo."; exit 1; }
for f in hamalert-notifier.py hamalert.service; do [ -f "$f" ] || { echo "Missing $f"; exit 1; }; done

# ---- Slack address, typed or pasted without being shown ----
umask 077
mkdir -p "$CONF"
if [ -s "$CONF/slack-webhook" ]; then
  echo "Using the Slack address saved earlier. To change it, delete $CONF/slack-webhook and run this again."
else
  read -rsp "Paste the Slack webhook address (it won't be shown), then Enter: " HOOK < /dev/tty; echo
  [[ "$HOOK" =~ ^https://hooks\.slack\.com/services/[A-Za-z0-9]+/[A-Za-z0-9]+/[A-Za-z0-9]+$ ]] ||
    { echo "That isn't a Slack webhook address. Nothing changed."; exit 1; }
  printf '%s\n' "$HOOK" > "$CONF/slack-webhook"; unset HOOK
fi
[ -s "$CONF/path-secret" ] || python3 -c 'import secrets; print(secrets.token_urlsafe(24))' > "$CONF/path-secret"

# ---- Install, keeping any earlier service file for a rollback ----
BACKUP=""
if [ -f "$UNIT" ]; then BACKUP="$CONF/hamalert.service.bak"; cp -p "$UNIT" "$BACKUP"; fi
rollback() {
  trap - ERR
  echo "FAILED. Recent log:"; journalctl -u hamalert -n 15 --no-pager -o cat
  if [ -n "$BACKUP" ]; then
    cp -p "$BACKUP" "$UNIT"; systemctl daemon-reload; systemctl restart hamalert
    echo "The earlier service file is back."
  else
    systemctl disable -q --now hamalert || true
    echo "The service is stopped."
  fi
  exit 1
}
trap rollback ERR
install -d -m 755 "$LIB"
install -m 644 hamalert-notifier.py "$LIB/hamalert-notifier.py"
install -m 644 hamalert.service "$UNIT"
systemctl daemon-reload
systemctl enable -q hamalert
systemctl restart hamalert
for _ in 1 2 3 4 5 6 7 8 9 10; do
  curl -s -o /dev/null -m 2 http://127.0.0.1:8000/ && break; sleep 1
done

# ---- Test: bad requests are refused, and a test spot reaches Slack ----
# curl reads the secret path from standard input, so it isn't in the process list.
SPOT='{"fullCallsign":"N0CALL","callsign":"N0CALL","frequency":"14.285","band":"20m","mode":"ssb","time":"00:00","spotter":"N0CALL","source":"test","comment":"Installer test, not a real spot"}'
post() { printf 'url = "http://127.0.0.1:8000/%s"\n' "$1" | curl -s -m 20 -o /dev/null -w '%{http_code}' -K - -H 'Content-Type: application/json' --data "$2" || true; }
[ "$(post wrong "$SPOT")" = 404 ] || { echo "A wrong address was not refused."; rollback; }
[ "$(post "$(cat "$CONF/path-secret")" '{"a":1}')" = 400 ] || { echo "A bad message was not refused."; rollback; }
CODE=$(post "$(cat "$CONF/path-secret")" "$SPOT")
if [ "$CODE" != 200 ]; then
  rm -f "$CONF/slack-webhook"
  echo "Slack didn't accept the test (HTTP $CODE). Check the webhook address and run this again."; rollback
fi
trap - ERR

echo
echo "Done. A test spot for N0CALL should be in Slack."
echo
echo "In HamAlert > Destinations > URL notifications, set POST (JSON) and this address."
echo "Keep it private, like a password:"
echo
echo "  http://$HOST:8000/$(cat "$CONF/path-secret")"
