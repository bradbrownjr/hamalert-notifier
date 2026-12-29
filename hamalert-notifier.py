#!/usr/bin/env python3
"""Receive HamAlert spots and post them to Slack.

HamAlert's "URL notification" destination POSTs one JSON object per spot. It
signs nothing, so a request must pass three checks:
  1. It comes from an address in ALLOWED_IPS. HamAlert's author listed these:
     https://forum.hamalert.org/t/url-notifications-trigger-stopped-working/2425
  2. Its path is the secret one. The address check alone would let any other
     HamAlert user point their own alerts at this server.
  3. It has the fields and shapes of a spot.

systemd supplies both secrets as credentials (see hamalert.service).
"""
import hmac
import http.server
import ipaddress
import json
import os
import re
import sys
import urllib.error
import urllib.request

PORT = int(os.environ.get("PORT", "8000"))
MAX_BODY = 16 * 1024  # a spot is about 1 KB
ALLOWED_IPS = {
    ipaddress.ip_address(a)
    for a in os.environ.get("ALLOWED_IPS", "65.108.148.220 127.0.0.1").split()
}
CALLSIGN = re.compile(r"[A-Z0-9][A-Z0-9/-]{2,19}")
FREQUENCY = re.compile(r"\d{1,7}(\.\d{1,6})?")


def credential(name):
    with open(os.path.join(os.environ["CREDENTIALS_DIRECTORY"], name)) as f:
        return f.read().strip()


def log(message):
    print(message, flush=True)


def text(spot, key, default="N/A", limit=200):
    """One field as short, single-line Slack text. Escaping &, < and > stops a
    spot comment from making a link or an @channel mention:
    https://docs.slack.dev/messaging/formatting-message-text#escaping"""
    value = spot.get(key)
    if value is None or isinstance(value, (dict, list)) or str(value).strip() == "":
        return default
    value = " ".join(str(value).split())[:limit]
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def problem_with(spot):
    """Why this is not a HamAlert spot, or None when it is one."""
    if not isinstance(spot, dict):
        return "not a JSON object"
    if not CALLSIGN.fullmatch(str(spot.get("fullCallsign", "")).upper()):
        return "no valid fullCallsign"
    if not FREQUENCY.fullmatch(str(spot.get("frequency", ""))):
        return "no valid frequency"
    for key in ("mode", "spotter", "source"):
        if not isinstance(spot.get(key), str):
            return f"no {key}"
    return None


def slack_message(spot):
    def field(title, value, short=True):
        return {"title": title, "value": value, "short": short}

    return {
        "text": "New HamAlert Spot! :radio:",
        "attachments": [{
            "color": "#36a64f",
            "fields": [
                field("Callsign", text(spot, "fullCallsign")),
                field("Frequency", f"{text(spot, 'frequency')} ({text(spot, 'band')})"),
                field("Mode", text(spot, "mode")),
                field("Time", text(spot, "time")),
                field("Spotter", text(spot, "spotter")),
                field("Source", text(spot, "source")),
                field("Comment", text(spot, "comment", "No comment", 500), False),
            ],
            "footer": "HamAlert Integration",
        }],
    }


class Handler(http.server.BaseHTTPRequestHandler):
    timeout = 10  # seconds a client may stall
    server_version = "hamalert"
    sys_version = ""

    def log_message(self, *args):
        """The default log line would print the secret path."""

    def reply(self, status, message):
        body = (message + "\n").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def refuse(self, status, reason):
        log(f"Refused a request from {self.client_address[0]}: {reason}")
        self.reply(status, "Refused")

    def do_POST(self):
        if not hmac.compare_digest(self.path.encode(), self.server.secret_path.encode()):
            return self.refuse(404, "wrong web address")
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,9}", length):
            return self.refuse(411, "no length given")
        if int(length) > MAX_BODY:
            return self.refuse(413, "message too large")
        try:
            spot = json.loads(self.rfile.read(int(length)))
        except (ValueError, RecursionError):
            return self.refuse(400, "not JSON")
        problem = problem_with(spot)
        if problem:
            return self.refuse(400, problem)

        request = urllib.request.Request(
            self.server.webhook, json.dumps(slack_message(spot)).encode(),
            {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=10):
                pass
        except urllib.error.HTTPError as e:
            log(f"Slack refused a spot: HTTP {e.code}")
            return self.reply(502, "Slack refused the message")
        except OSError as e:
            log(f"Could not reach Slack: {type(e).__name__}")
            return self.reply(502, "Could not reach Slack")
        log(f"Sent a spot of {text(spot, 'fullCallsign')} to Slack")
        self.reply(200, "Sent")


class Server(http.server.ThreadingHTTPServer):
    def verify_request(self, request, client_address):
        """Drop other addresses before reading anything or starting a thread."""
        if ipaddress.ip_address(client_address[0]) in ALLOWED_IPS:
            return True
        log(f"Refused a connection from {client_address[0]}: not a HamAlert address")
        return False

    def handle_error(self, request, client_address):
        log(f"Request from {client_address[0]} failed: {sys.exc_info()[0].__name__}")


if __name__ == "__main__":
    server = Server(("0.0.0.0", PORT), Handler)
    server.webhook = credential("slack-webhook")
    server.secret_path = "/" + credential("path-secret")
    log(f"Listening on port {PORT} for {', '.join(map(str, sorted(ALLOWED_IPS)))}")
    server.serve_forever()
