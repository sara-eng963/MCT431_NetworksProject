"""Run one benchmark trial over a chosen protocol; the gateway's Benchmarking mode uses this.

Progress and the final result are printed as one JSON object per line. The raw events,
settings, per-message measurements and summary are saved in the output folder.
"""
import argparse
import json
import secrets
import threading
from functools import partial
from pathlib import Path

from benchmark_modbus import PORT as MODBUS_PORT, exchange_modbus
from benchmark_mqtt import exchange_mqtt
from benchmark_serial import exchange_serial
from benchmark_tcp import collect, exchange, used_ids
from analyze_tcp import analyze, write_csv
from mqtt_topics import PROFILE

PROTOCOLS = ("usb-serial", "tcp", "udp", "mqtt-q0", "mqtt-q1", "modbus-tcp")


def say(**values):
    print(json.dumps(values), flush=True)


def route(protocol, host, serial_port):
    """The address and exchange function for one protocol."""
    if protocol == "usb-serial":
        if not serial_port:
            raise ValueError("Enter the USB serial port of ESP32 A")
        return serial_port, dict(port=serial_port, run_exchange=exchange_serial)
    if protocol.startswith("mqtt-"):
        if not PROFILE.is_file():
            raise ValueError("MQTT is not set up. See docs/mqtt-operator.md")
        profile = json.loads(PROFILE.read_text(encoding="utf-8"))
        run = partial(exchange_mqtt, profile=profile, qos=int(protocol[-1]))
        return profile["host"], dict(port=profile["port"], run_exchange=run)
    if not host:
        raise ValueError("Enter the IP address of ESP32 B")
    if protocol == "modbus-tcp":
        return host, dict(port=MODBUS_PORT, run_exchange=exchange_modbus)
    return host, dict(run_exchange=exchange)


def with_progress(run_exchange):
    def run(host, frames, rate, mode, events, *args):
        done = threading.Event()

        def watch():
            while not done.wait(0.5):
                kinds = [event[1] for event in events]
                say(sent=kinds.count("tx") + kinds.count("tx_corrupt"), replies=kinds.count("rx"))
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            run_exchange(host, frames, rate, mode, events, *args)
        finally:
            done.set()
            watcher.join()
    return run


def explain(error, protocol):
    board = "A" if protocol == "usb-serial" else "B"
    if isinstance(error, ConnectionRefusedError) and protocol.startswith("mqtt-"):
        return "The MQTT broker is not running"
    if "No replies recorded" in str(error):
        link = " to the MQTT broker" if protocol.startswith("mqtt-") else ""
        return f"No replies. Check that ESP32 {board} is on and connected{link}"
    if isinstance(error, TimeoutError):
        return f"No answer from {'the MQTT broker' if protocol.startswith('mqtt-') else 'ESP32 ' + board}"
    return str(error)


def result(summary):
    """The figures shown to the operator. The deliberately corrupted message is not counted."""
    late = summary["late"]
    return dict(sent=summary["intact_sent"], on_time=summary["intact_valid"], late=late,
                lost=summary["intact_sent"] - summary["intact_valid"] - late,
                median_ms=summary["median_ms"], p95_ms=summary["p95_ms"], jitter_ms=summary["jitter_ms"],
                goodput_bytes_s=summary["goodput_bytes_s"], invalid=summary["invalid_replies"],
                duplicates=summary["duplicate_replies"], recovery_s=summary["recovery_s"],
                test_id=summary["test_id"])


def run_one(protocol, size, rate, mode, output, host=None, serial_port=None):
    address, options = route(protocol, host, serial_port)
    options["run_exchange"] = with_progress(options["run_exchange"])
    used = used_ids(output.parent)
    test_id = secrets.choice([value for value in range(1, 65536) if value not in used])
    collect(address, output, size, rate, mode, 1, test_id, protocol, **options)
    summary, rows = analyze(output)
    write_csv(output / "measurements.csv", rows)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return result(summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", required=True, choices=PROTOCOLS)
    parser.add_argument("--size", type=int, default=64, choices=(16, 64, 128))
    parser.add_argument("--rate", type=int, default=50, choices=(10, 50))
    parser.add_argument("--mode", default="normal", choices=("normal", "fault"))
    parser.add_argument("--host", help="ESP32 B address")
    parser.add_argument("--serial", help="ESP32 A COM port")
    parser.add_argument("--output", required=True, type=Path, help="A new folder")
    args = parser.parse_args()
    try:
        say(result=run_one(args.protocol, args.size, args.rate, args.mode, args.output, args.host, args.serial))
    except (OSError, ValueError) as error:
        say(error=explain(error, args.protocol))
        raise SystemExit(1)


if __name__ == "__main__":
    main()
