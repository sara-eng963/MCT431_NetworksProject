"""Run the local, topic-restricted broker for the MQTT benchmark."""
import argparse
import asyncio
import ipaddress
import json
import logging
import secrets
from pathlib import Path

from amqtt.broker import Broker
from pwdlib import PasswordHash

ROOT = Path(__file__).resolve().parents[1]
LOCAL_DIR = ROOT / ".tools" / "mqtt-benchmark"
PROFILE = LOCAL_DIR / "connection.json"
BOARD = "esp32-b"
GATEWAY = "benchmark-gateway"
REQUESTS = [f"mct431/bench/q{qos}/request" for qos in (0, 1)]
REPLIES = [f"mct431/bench/q{qos}/reply" for qos in (0, 1)]


def prepare(host, port):
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    if PROFILE.is_file():
        accounts = json.loads(PROFILE.read_text(encoding="utf-8"))["accounts"]
    else:
        accounts = {name: secrets.token_urlsafe(30) for name in (BOARD, GATEWAY)}
    PROFILE.write_text(json.dumps(dict(host=host, port=port, accounts=accounts)) + "\n", encoding="utf-8")
    password_file = LOCAL_DIR / "broker-passwords.txt"
    hasher = PasswordHash.recommended()
    password_file.write_text(
        "".join(f"{name}:{hasher.hash(password)}\n" for name, password in accounts.items()),
        encoding="utf-8",
    )
    return {
        "listeners": {"default": {"type": "tcp", "bind": f"{host}:{port}"}},
        "plugins": {
            "amqtt.plugins.authentication.FileAuthPlugin": {"password_file": str(password_file)},
            "amqtt.plugins.topic_checking.TopicAccessControlListPlugin": {
                "acl": {BOARD: REQUESTS, GATEWAY: REPLIES},
                "publish_acl": {BOARD: REPLIES, GATEWAY: REQUESTS},
            },
        },
    }


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--port", type=int, default=18883)
    args = parser.parse_args()
    if args.host.is_unspecified or not 1 <= args.port <= 65535:
        parser.error("Specify the gateway IPv4 address and an available port.")
    logging.basicConfig(level=logging.WARNING)
    broker = Broker(prepare(str(args.host), args.port))
    await broker.start()
    print(f"MQTT benchmark broker listening on {args.host}:{args.port}", flush=True)
    try:
        await asyncio.Event().wait()
    finally:
        await broker.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
