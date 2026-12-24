"""Run TCP, UDP, MQTT QoS 0/1 and Modbus TCP on ESP32 B in one rotating session.

Every condition is run on all five protocols before moving to the next condition, and
the order changes each time, so slow drift in the Wi-Fi does not favour one protocol.
Running the same command again skips finished trials and retries the missing ones.
"""
import argparse
import json
from functools import partial
from pathlib import Path

from benchmark_modbus import PORT as MODBUS_PORT, exchange_modbus
from benchmark_tcp import matrix, run_trial, used_ids

NAMES = ("tcp", "udp", "mqtt-q0", "mqtt-q1", "modbus-tcp")


def order(number):
    """Rotate the start, and reverse alternate blocks so neighbours also change."""
    start = number % len(NAMES)
    names = NAMES[start:] + NAMES[:start]
    return names if (number // len(NAMES)) % 2 == 0 else names[::-1]


def schedule():
    for number, condition in enumerate(matrix()):
        for name in order(number):
            yield name, condition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    # These need the MQTT environment (requirements-mqtt.txt); the schedule above does not.
    from benchmark_mqtt import exchange_mqtt
    from mqtt_topics import PROFILE
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    broker = dict(port=profile["port"])
    options = {
        "tcp": (args.host, {}),
        "udp": (args.host, {}),
        "mqtt-q0": (profile["host"], dict(broker, run_exchange=partial(exchange_mqtt, profile=profile, qos=0))),
        "mqtt-q1": (profile["host"], dict(broker, run_exchange=partial(exchange_mqtt, profile=profile, qos=1))),
        "modbus-tcp": (args.host, dict(port=MODBUS_PORT, run_exchange=exchange_modbus)),
    }
    used = used_ids(args.output)
    failed = []
    for number, (name, condition) in enumerate(schedule(), 1):
        host, extra = options[name]
        try:
            run_trial(host, args.output / name, name, condition, used, f"{number}/180 {name}", **extra)
        except OSError as error:
            # Keep going so one bad spell does not end the session; the raw attempts are kept.
            failed.append((name, condition))
            print(f"FAILED after three attempts: {name} {condition}: {error}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} trials still missing; run the same command again.")


if __name__ == "__main__":
    main()
