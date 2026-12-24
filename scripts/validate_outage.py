"""Record what happens when someone turns ESP32 B's network off and on again during a batch.

Start Gateway/server.py first. Waits up to ten minutes for the person to switch the network.
It passes only if B itself lost its network and the laptop stayed on a different one.
"""
import argparse
import json
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import serial
import gateway_access  # noqa: F401 - signs in to the gateway

BATCH = dict(target=1000, cycle_ms=1000, inspection_ms=50, n=4, k=1, capacity=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--board-port", required=True, help="ESP32 B USB port, to read its messages")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--board-tcp", type=int, default=9000, help="Direct port that must stay unreachable")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--interface", default="Wi-Fi")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    began = time.time()
    events = []

    def note(source, text):
        events.append(dict(time=round(time.time() - began, 2), source=source, text=text))
        print(f"{events[-1]['time']:7.1f}  {source}: {text}", flush=True)

    def http(path, data=None):
        request = urllib.request.Request(args.base + path, headers={"Content-Type": "application/json"},
                                         data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return json.load(error)

    def isolated():
        try:
            socket.create_connection((addresses[-1], args.board_tcp), timeout=3).close()
            return False
        except OSError:
            return True

    def command(action, values=None):
        identifier = http("/api/command-id", {})["cmd_id"]
        return http("/api/command", dict(cmd_id=identifier, action=action, values=values or {}))

    def wait(done, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            status = http("/api/status")
            if done(status):
                return status
            time.sleep(0.1)
        raise SystemExit(f"Nothing happened in {timeout} s; state is {status['state']}")

    # Opening the port restarts B once. After that its messages are only read.
    uart = serial.Serial(port=None, baudrate=115200, timeout=0.2)
    uart.port, uart.dtr, uart.rts = args.board_port, False, False
    uart.open()
    uart.rts = True
    time.sleep(0.12)
    uart.rts = False
    online = threading.Event()
    addresses = []

    def read_board():
        while True:
            text = uart.readline().decode(errors="replace").strip()
            if text.startswith("{") and not any(word in text for word in ("inspection_request", "inspection_completed")):
                note("ESP32 B", text)
                if '"ip"' in text:
                    addresses.append(json.loads(text)["ip"])
                    online.set()

    threading.Thread(target=read_board, daemon=True).start()
    if not online.wait(40):
        raise SystemExit("ESP32 B did not join its network")
    if not isolated():
        raise SystemExit("The laptop can reach ESP32 B directly, so they are on the same network")
    capture = subprocess.Popen([args.dumpcap, "-q", "-i", args.interface, "-f", "tcp port 8883", "-w",
                                str(args.output / "outage.pcapng"), "-a", "duration:900"], stderr=subprocess.DEVNULL)
    try:
        for _ in range(5):
            if http("/api/connect", dict(serial_port=args.serial, link="relay")).get("connected"):
                break
            time.sleep(2)
        command("configure", BATCH)
        command("start")
        wait(lambda status: status["inspected"] >= 3, 30)
        note("Gateway", "Batch running. Turn B's network OFF now")
        status = wait(lambda status: status["state"] != "Running", 600)
        note("Gateway", f"{status['state']}: {status['fault']}; produced {status['produced']}, "
                        f"inspected {status['inspected']}")
        time.sleep(5)
        after = http("/api/status")
        note("Gateway", f"5 s later: produced {after['produced']}, still {after['state']}")
        stopped = after["produced"] == status["produced"] and after["state"] == "Fault"
        note("Gateway", "Turn B's network ON again")
        end = time.monotonic() + 600
        refused = 0
        while "cmd_id" not in (reply := command("stop")):
            refused += 1
            if time.monotonic() > end:
                raise SystemExit("B did not come back in ten minutes")
            time.sleep(2)
        note("Gateway", f"Stop accepted after {refused} refusals; state {reply['state']}")
        command("configure", dict(BATCH, target=8, cycle_ms=400))
        command("start")
        status = wait(lambda status: status["state"] in ("Idle", "Fault"), 40)
        correct = status["outcome"] == "Completed" and len(status["parts"]) == 8 and all(
            (part["verdict"] == "FAIL") == ((part["part_id"] + 1) % 4 == 0) for part in status["parts"])
        note("Gateway", f"New batch: {status['outcome']}, verdicts {'correct' if correct else 'WRONG'}")
        rejoined, apart = len(addresses) > 1, isolated()
        note("Check", f"B lost and rejoined its network: {rejoined}; laptop still on another network: {apart}")
        passed = stopped and correct and rejoined and apart
        note("Result", "PASS" if passed else "FAIL")
    finally:
        time.sleep(1)
        capture.terminate()
        (args.output / "outage.json").write_text(json.dumps(events, indent=2) + "\n", encoding="utf-8")
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
