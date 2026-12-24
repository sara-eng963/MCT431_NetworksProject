"""Give ESP32 B its login and secret key for the internet link, over USB.

Run scripts/setup_cloud_broker.py first. The board restarts and keeps its Wi-Fi settings.
Running this again sends the same key unless --new-key is given.
"""
import argparse
import json
import secrets
import sys
import time
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Gateway"))
from relay_link import BOARD, SETTINGS


def prepare(settings, new_key=False):
    """Add the random link name and key once."""
    settings.setdefault("link", secrets.token_hex(12))
    if new_key or "key" not in settings:
        settings["key"] = secrets.token_hex(32)
    return {"relay": dict(uri=f"mqtts://{settings['host']}:{settings['port']}", username=BOARD,
                          password=settings["accounts"][BOARD], link=settings["link"], key=settings["key"])}


def provision(port, command):
    uart = serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=2)
    uart.port = port
    uart.dtr = uart.rts = False
    with uart:
        uart.reset_input_buffer()
        uart.rts = True
        time.sleep(0.12)
        uart.rts = False
        deadline = time.monotonic() + 25
        configured = False
        while time.monotonic() < deadline:
            try:
                message = json.loads(uart.readline())
            except (UnicodeError, ValueError):
                continue
            if not isinstance(message, dict):
                continue
            # Only B's firmware asks for setup this way, so the key never goes to another board.
            if message.get("setup_required"):
                if not message.get("saved_network"):
                    raise RuntimeError("Set up B's Wi-Fi first: scripts/wifi_setup.py")
                uart.write(json.dumps(command).encode() + b"\n")
            elif message.get("error"):
                raise RuntimeError(f"Board setup failed: {message['error']}")
            elif message.get("relay_configured"):
                configured = True
            elif configured and message.get("ip"):
                return message["ip"]
    raise TimeoutError("ESP32 B did not confirm the setup. Check the port and its firmware.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="B's COM port; confirm the board's MAC first")
    parser.add_argument("--new-key", action="store_true", help="Replace the secret key")
    args = parser.parse_args()
    if not SETTINGS.is_file():
        parser.error("Run scripts/setup_cloud_broker.py first.")
    settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
    command = prepare(settings, args.new_key)
    address = provision(args.port, command)
    SETTINGS.write_text(json.dumps(settings) + "\n", encoding="utf-8")
    print(f"ESP32 B has the internet link settings. Its own network address is {address}.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, TimeoutError, serial.SerialException) as error:
        raise SystemExit(str(error))
