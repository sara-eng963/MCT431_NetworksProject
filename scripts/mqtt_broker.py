"""Run the local broker for the MQTT benchmark and the operator commands."""
import argparse
import asyncio
import ipaddress
import json
import logging
import secrets
import socket
import sys
import time
from pathlib import Path

from amqtt.broker import Broker
from pwdlib import PasswordHash

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Gateway"))
from mqtt_topics import BOARD, GATEWAY, PROFILE, PUBLISH, REPLIES, REQUESTS, SUBSCRIBE

LOCAL_DIR = PROFILE.parent


class StableSubscriptions(dict):
    """Loop over a copy, so clients may join or leave while the broker is sending.

    aMQTT 0.12.2 loops over the live dictionary and lists across awaits. A change in between
    drops a new connection or silently loses a message for the remaining subscribers.
    """
    def __iter__(self):
        return iter(list(super().keys()))

    def items(self):
        return [(topic, list(clients)) for topic, clients in super().items()]


class LocalBroker(Broker):
    """aMQTT with small packets sent at once and safer subscription handling."""
    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._subscriptions = StableSubscriptions()

    async def _publish_retained_messages_for_subscription(self, subscription, session):
        # aMQTT offers every stored message to each new client, subscribed or not.
        if any(client is session for client, _ in self._subscriptions.get(subscription[0], [])):
            await super()._publish_retained_messages_for_subscription(subscription, session)

    async def stream_connected(self, reader, writer, listener_name):
        # As in the TCP and Modbus benchmarks. asyncio skips TCP_NODELAY on sockets accepted
        # on Windows, so each PUBLISH would wait until the previous packet was acknowledged.
        writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        await super().stream_connected(reader, writer, listener_name)


def prepare(host, port, rejection_log, folder=LOCAL_DIR):
    folder.mkdir(parents=True, exist_ok=True)
    profile = folder / PROFILE.name
    accounts = json.loads(profile.read_text(encoding="utf-8"))["accounts"] if profile.is_file() else {}
    # Existing passwords are kept, because ESP32 B stores its own copy.
    for name in (BOARD, GATEWAY, *PUBLISH):
        accounts.setdefault(name, secrets.token_urlsafe(30))
    publish = {BOARD: REPLIES, GATEWAY: REQUESTS, **PUBLISH}
    rejection_log.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text(json.dumps(dict(host=host, port=port, accounts=accounts)) + "\n", encoding="utf-8")
    password_file = folder / "broker-passwords.txt"
    hasher = PasswordHash.recommended()
    password_file.write_text(
        "".join(f"{name}:{hasher.hash(password)}\n" for name, password in accounts.items()),
        encoding="utf-8",
    )
    return {
        "listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}"}},
        "plugins": {
            "mqtt_security.OperatorLogin": {"password_file": str(password_file), "publish_acl": publish,
                                            "rejection_log": str(rejection_log)},
            "mqtt_security.OperatorTopics": {
                "acl": {BOARD: REQUESTS, GATEWAY: REPLIES, **SUBSCRIBE},
                "publish_acl": publish,
                "rejection_log": str(rejection_log),
            },
        },
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--port", type=int, default=18883)
    parser.add_argument("--rejection-log", type=Path, help="JSONL file for refused logins and topics")
    parser.add_argument("--accounts", type=Path, default=LOCAL_DIR, help="Folder that holds the accounts")
    args = parser.parse_args()
    rejection_log = args.rejection_log or ROOT / "logs" / f"mqtt-rejections-{time.time_ns()}.jsonl"
    if args.host.is_unspecified or not 1 <= args.port <= 65535:
        parser.error("Specify the gateway IPv4 address and an available port.")
    logging.basicConfig(level=logging.WARNING)
    broker = LocalBroker(prepare(str(args.host), args.port, rejection_log.resolve(), args.accounts))
    await broker.start()
    print(f"MQTT broker listening on {args.host}:{args.port}", flush=True)
    print(f"Refused access is logged in {rejection_log}", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
