# hamalert-notifier

**hamalert-notifier** receives spots from [HamAlert](https://hamalert.org/) and posts them to a Slack channel, for amateur radio operators and clubs.

It needs a Linux server with systemd, Python 3 and curl, reachable from the internet on TCP port 8000. It uses no other Python packages.

## Files

- `hamalert-notifier.py`: the receiver.
- `hamalert.service`: the systemd service that runs it.
- `install.sh`: installs or updates both, then sends a test spot to Slack.
- `hamalert-sample.json`: an example of what HamAlert sends.

## Install

1. At [api.slack.com/apps](https://api.slack.com/apps), create an app, open **Incoming Webhooks**, turn them on, and add a webhook for your channel. The webhook address is a secret: anyone who has it can post to that channel.
2. Allow TCP port 8000 through your server's firewall, and forward it on your router if the server is behind one.
3. On the server:
   ```
   git clone https://github.com/bradbrownjr/hamalert-notifier
   cd hamalert-notifier
   sudo ./install.sh your-server.example.org
   ```
   It asks for the webhook address, sends a test spot, and prints the address to give HamAlert.
4. In HamAlert, open **Destinations**, enter that address under **URL notifications**, choose **POST (JSON)**, and save.
5. In **Triggers**, tick the **URL** action on each trigger you want in Slack.
6. Send a spot from the **Simulate** page. It has to match a trigger that has the URL action.

## What it accepts

HamAlert doesn't sign its requests, so each one has to pass three checks:

- **Source:** it comes from HamAlert's IPv4 address, 65.108.148.220, which its author [posted on the HamAlert forum](https://forum.hamalert.org/t/url-notifications-trigger-stopped-working/2425).
- **Address:** it uses the secret address the installer made. Without this, any HamAlert user could send alerts to your channel.
- **Format:** it is JSON under 16 KB with a spot's callsign, frequency, mode, spotter and source.

The service runs under a temporary account without root, limited to 64 MB of memory. The secrets are in `/etc/hamalert`, readable only by root.

## If spots don't arrive

Send a simulated spot, then read the log:

```
sudo journalctl -u hamalert -n 20 --no-pager
```

| Log | What to check |
|---|---|
| Nothing for the spot | The trigger's **URL** action, and the firewall |
| `not a HamAlert address` | HamAlert's address may have changed. Confirm it on their forum, then edit `ALLOWED_IPS` in `hamalert.service` and run the installer again |
| `wrong web address` | The address in HamAlert's Destinations |
| `not JSON` | The method is **POST (JSON)** |
| `Slack refused a spot` | The webhook. Delete `/etc/hamalert/slack-webhook` and run the installer again with a new one |

## Updating from the first version

The first version kept the webhook in the script, ran as whatever user started it, and accepted requests from anyone. Stop it, create a new webhook, run the installer, change the address in HamAlert, then remove the old webhook in Slack.
