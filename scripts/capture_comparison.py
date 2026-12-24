"""Capture one controlled-fault trial of each benchmark protocol in Wireshark format.

The gateway and broker share this laptop, so their MQTT traffic is on the loopback adapter
and ESP32 B's traffic is on Wi-Fi. MQTT passwords are overwritten before the capture is saved.
"""
import argparse
import json
import subprocess
import tempfile
import time
from functools import partial
from pathlib import Path

from benchmark_comparison import NAMES
from benchmark_modbus import PORT as MODBUS_PORT, exchange_modbus
from benchmark_tcp import run_trial, used_ids

CONDITION = (64, 50, "fault", 1)


def redact(data, secrets):
    """Overwrite each secret with the same number of bytes, so packet lengths stay valid."""
    for secret in secrets:
        data = data.replace(secret.encode(), b"x" * len(secret.encode()))
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--interface", action="append", required=True,
                        help="dumpcap interface name; give Wi-Fi and the loopback adapter")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    from benchmark_mqtt import exchange_mqtt
    from mqtt_topics import PROFILE
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    target = args.output / "comparison-sample.pcapng"
    if target.exists():
        parser.error(f"{target} already exists; choose another folder.")
    args.output.mkdir(parents=True, exist_ok=True)
    capture_filter = f"(host {args.host} and not port 9000) or tcp port {profile['port']}"
    with tempfile.TemporaryDirectory() as private:
        raw = Path(private) / "raw.pcapng"
        command = [args.dumpcap, "-q", "-w", str(raw), "-a", "duration:180"]
        for interface in args.interface:
            command += ["-i", interface, "-f", capture_filter]
        capture = subprocess.Popen(command, stderr=subprocess.DEVNULL)
        try:
            time.sleep(3)
            if capture.poll() is not None:
                raise SystemExit("dumpcap did not start; check the interface names.")
            used = used_ids(args.output)
            for name in NAMES:
                host, extra = args.host, {}
                if name.startswith("mqtt"):
                    host = profile["host"]
                    extra = dict(port=profile["port"], run_exchange=partial(
                        exchange_mqtt, profile=profile, qos=int(name[-1])))
                elif name == "modbus-tcp":
                    extra = dict(port=MODBUS_PORT, run_exchange=exchange_modbus)
                run_trial(host, args.output / name, name, CONDITION, used, name, **extra)
            time.sleep(2)
        finally:
            capture.terminate()
            capture.wait()
        target.write_bytes(redact(raw.read_bytes(), profile["accounts"].values()))
    print(f"Saved {target}")


if __name__ == "__main__":
    main()
