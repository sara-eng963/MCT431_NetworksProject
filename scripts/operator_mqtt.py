"""Watch status and send operator commands over MQTT.

  python scripts/operator_mqtt.py watch
  python scripts/operator_mqtt.py configure --target 10 --cycle-ms 300 --inspection-ms 200 --n 5 --k 0 --capacity 8
  python scripts/operator_mqtt.py start

On a separate operator PC, give --host and type the password when asked.
"""
import argparse
import getpass
import json
import queue
import secrets
import sys
import time
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Gateway"))
from mqtt_topics import COMMAND, IDENTIFIER, ONLINE, OPERATOR, REPLY, STATUS, VIEWER

PROFILE = ROOT / ".tools" / "mqtt-benchmark" / "connection.json"
SETTINGS = ("target", "cycle_ms", "inspection_ms", "n", "k", "capacity")


class LoginRefused(ConnectionError):
    pass


class OperatorClient:
    def __init__(self, host, port, username, password, client_id=None):
        self.replies = queue.Queue()
        self.status = queue.Queue()
        self.online = None
        self._login = queue.Queue()
        self.client_id = client_id or f"{username}-{secrets.token_hex(4)}"
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                                  client_id=self.client_id,
                                  reconnect_on_failure=False)
        if username:
            self.client.username_pw_set(username, password)
        self.client.on_connect = self._on_connect
        self.client.on_subscribe = lambda c, u, mid, codes, p: self._login.put(
            "The broker refused a subscription." if any(code.is_failure for code in codes) else None)
        self.client.on_message = self._on_message
        self.client.connect(host, port, keepalive=10)
        self.client.loop_start()
        try:
            failure = self._login.get(timeout=8)
        except queue.Empty:
            failure = "No answer from the broker."
        if failure:
            self.close()
            raise LoginRefused(failure)

    def _on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            self._login.put(f"Login refused: {reason}")
        else:
            client.subscribe([(REPLY, 1), (STATUS, 0), (ONLINE, 1)])

    def _on_message(self, client, userdata, message):
        if message.topic == ONLINE:
            self.online = message.payload == b"online"
        elif message.topic == STATUS:
            self.status.put((message.retain, json.loads(message.payload)))
        else:
            self.replies.put(json.loads(message.payload))

    def publish(self, topic, payload, **options):
        data = payload if isinstance(payload, (bytes, str)) else json.dumps(payload)
        self.client.publish(topic, data, qos=1, **options).wait_for_publish(timeout=5)

    def wait_reply(self, match, timeout=15):
        """Return the first matching reply. Replies to other operators are skipped."""
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            try:
                reply = self.replies.get(timeout=left)
            except queue.Empty:
                break
            if match(reply):
                return reply
            if reply["phase"] == "rejected" and reply.get("client_id") == self.client_id:
                raise PermissionError(reply["reason"])
        raise TimeoutError("The gateway did not answer in time.")

    def new_identifier(self):
        nonce = secrets.token_hex(8)
        self.publish(IDENTIFIER, dict(nonce=nonce))
        reply = self.wait_reply(lambda item: item.get("nonce") == nonce, timeout=5)
        if reply["phase"] == "rejected":
            raise ValueError(reply["reason"])
        return reply["cmd_id"]

    def command(self, action, values=None, cmd_id=None, on_reply=None):
        """Send one command and return every phase until it completes or is rejected."""
        identifier = cmd_id or self.new_identifier()
        self.publish(COMMAND, dict(cmd_id=identifier, action=action, values=values or {}))
        phases = []
        while not phases or phases[-1]["phase"] not in ("completion", "rejected"):
            phases.append(self.wait_reply(lambda item: item.get("cmd_id") == identifier))
            if on_reply:
                on_reply(phases[-1])
        return phases

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()


def show_status(status):
    target = status["config"].get("target", "-")
    print(f"{status['state']:<8} batch {status['batch_id'] or '-'}  produced {status['produced']}/{target}  "
          f"waiting {status['waiting']}  accepted {status['accepted']}  rejected {status['rejected']}  "
          f"{status['fault'] or status['outcome']}", flush=True)


def show_reply(reply):
    extra = "".join(f"  {key}={reply[key]}" for key in ("result", "state", "reason") if reply.get(key))
    print(f"{reply['phase'].capitalize():<12} cmd_id={reply.get('cmd_id')}{extra}"
          f"{'  (duplicate, not run again)' if reply.get('duplicate') else ''}", flush=True)


def watch(client):
    previous = None
    while True:
        try:
            retained, status = client.status.get(timeout=3)
        except queue.Empty:
            print("STALE: no live status from the gateway for 3 seconds"
                  f"{' (gateway offline)' if client.online is False else ''}.", flush=True)
            previous = None
            continue
        shown = {key: value for key, value in status.items() if key not in ("sequence", "time_ms")}
        if retained:
            print("Last known status, waiting for live data:")
        if shown != previous:
            show_status(status)
        previous = shown


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("watch", "configure", "start", "pause", "resume", "stop"))
    parser.add_argument("--host", help="Broker address; default is the local gateway setup")
    parser.add_argument("--port", type=int)
    parser.add_argument("--account", default=OPERATOR, choices=(OPERATOR, VIEWER))
    parser.add_argument("--ask-password", action="store_true", help="Type the password instead of using the saved one")
    for name in SETTINGS:
        parser.add_argument("--" + name.replace("_", "-"), type=int)
    args = parser.parse_args()
    values = {name: getattr(args, name) for name in SETTINGS if getattr(args, name) is not None}
    if args.action == "configure" and len(values) != len(SETTINGS):
        parser.error("configure needs " + ", ".join("--" + name.replace("_", "-") for name in SETTINGS))
    if args.action != "configure" and values:
        parser.error("Only configure accepts settings.")
    profile = json.loads(PROFILE.read_text(encoding="utf-8")) if PROFILE.is_file() else {}
    host = args.host or profile.get("host") or parser.error("Give --host.")
    saved = None if args.ask_password else profile.get("accounts", {}).get(args.account)
    password = saved or getpass.getpass(f"Password for {args.account}: ")
    try:
        client = OperatorClient(host, args.port or profile.get("port", 18883), args.account, password)
    except OSError as error:
        raise SystemExit(str(error))
    try:
        if args.action == "watch":
            watch(client)
        elif client.command(args.action, values, on_reply=show_reply)[-1].get("result") != "success":
            raise SystemExit(1)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Rejected: {error}" if isinstance(error, (PermissionError, ValueError)) else str(error))
    except KeyboardInterrupt:
        pass
    finally:
        client.close()


if __name__ == "__main__":
    main()
