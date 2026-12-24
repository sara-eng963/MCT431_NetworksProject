"""Check sleep mode on the real stations, with B's serial log and a packet capture of all its traffic.

Start Gateway/server.py first (with --mqtt for the case "benchmark"). USB is only used to read B's
messages. The case "network" needs a person to turn B's Wi-Fi network off and on again.
"""
import argparse
import json
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import serial
import gateway_access  # noqa: F401 - signs in to the gateway

RULE = dict(cycle_ms=400, inspection_ms=50, n=4, k=1, capacity=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["idle", "sensor", "benchmark", "network"])
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--board-port", required=True, help="Port of ESP32 B, identified by its MAC")
    parser.add_argument("--board-mac", required=True, help="Wi-Fi MAC of ESP32 B, for the capture")
    parser.add_argument("--inspector", default="", help="ESP32 B address, for the TCP link")
    parser.add_argument("--link", choices=["tcp", "relay"], default="tcp")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    label = f"{args.case}-{args.link}"
    results, board = [], []
    running = True

    def record(name, passed, **details):
        results.append(dict(test=name, passed=bool(passed), time_ns=time.time_ns(), **details))
        print(f"{'PASS' if passed else 'FAIL'}  {name}  {details or ''}", flush=True)

    def http(path, data=None):
        request = urllib.request.Request(args.base + path, headers={"Content-Type": "application/json"},
                                         data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return json.load(error)

    def command(action, values=None):
        identifier = http("/api/command-id", {})["cmd_id"]
        return http("/api/command", dict(cmd_id=identifier, action=action, values=values or {}))

    def power(idle, failed=False):
        http("/api/power", dict(idle_s=idle, sensor_failed=failed))

    def wait(done, seconds):
        """Return the first status that fits, or None."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            status = http("/api/status")
            if done(status):
                return status
            time.sleep(0.1)
        return None

    def said(kind, mark=0):
        return [event for event in board[mark:] if event.get("event") == kind]

    def wait_board(kind, count, seconds, mark):
        end = time.monotonic() + seconds
        while len(said(kind, mark)) < count and time.monotonic() < end:
            time.sleep(0.1)
        return said(kind, mark)

    def batch(target, name):
        command("start")
        status = wait(lambda s: s["state"] in ("Idle", "Fault"), 40) or http("/api/status")
        verdicts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        record(name, status["outcome"] == "Completed" and len(verdicts) == target and all(
            (verdict == "FAIL") == ((part + 1) % 4 == 0) for part, verdict in verdicts.items()),
            parts=len(verdicts), outcome=status["outcome"], fault=status["fault"])

    def continued(stopped, began, seconds):
        """The batch goes on by itself, and every part has exactly one correct result at the end."""
        status = wait(lambda s: s["state"] == "Running", seconds)
        record("The batch continues by itself", status and status["batch_id"] == stopped["batch_id"]
               and status["inspected"] >= stopped["inspected"], seconds=round(time.monotonic() - began, 1),
               inspected_before=stopped["inspected"], inspected_after=status and status["inspected"])
        status = wait(lambda s: s["state"] in ("Idle", "Fault"), 60) or http("/api/status")
        verdicts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        target = status["config"]["target"]
        record("The whole batch is complete and correct", status["outcome"] == "Completed"
               and status["batch_id"] == stopped["batch_id"] and len(status["parts"]) == len(verdicts) == target
               and status["accepted"] + status["rejected"] == target
               and all((verdict == "FAIL") == ((part + 1) % 4 == 0) for part, verdict in verdicts.items()),
               parts=len(verdicts), accepted=status["accepted"], rejected=status["rejected"], fault=status["fault"])

    uart = serial.Serial(port=None, baudrate=115200, timeout=0.25)
    uart.port = args.board_port
    uart.dtr = uart.rts = False
    uart.open()

    def listen():
        while running:
            line = uart.readline().decode(errors="replace").strip()
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                board.append(dict(time_ns=time.time_ns(), **event))
    listener = threading.Thread(target=listen, daemon=True)
    listener.start()
    pcap = args.output / f"{label}.pcapng"
    capture = subprocess.Popen([args.dumpcap, "-q", "-i", "Wi-Fi", "-f", f"ether host {args.board_mac}", "-w", str(pcap),
                                "-a", "duration:900"], stderr=subprocess.DEVNULL)
    try:
        power(20)
        reply = http("/api/connect", dict(serial_port=args.serial, host=args.inspector, link=args.link))
        if not reply.get("connected"):
            raise SystemExit(f"The gateway could not connect: {reply}")
        if args.case == "idle":
            mark = len(board)
            command("configure", dict(RULE, target=6))
            command("start")
            time.sleep(1.5)
            command("pause")
            time.sleep(26)
            record("A paused batch keeps B awake for longer than the idle time", not said("sleep", mark)
                   and http("/api/status")["state"] == "Paused", idle_limit_s=20, paused_s=26)
            command("resume")
            status = wait(lambda s: s["state"] in ("Idle", "Fault"), 20)
            ended = time.monotonic()
            record("The paused batch completes", status and status["outcome"] == "Completed")
            status = wait(lambda s: s["asleep"], 40)
            record("B goes to sleep by itself when nothing happens", status and status["asleep"]["reason"] == "idle",
                   after_s=round(time.monotonic() - ended, 1))
            record("Idle sleep is not a fault", status and status["state"] == "Idle" and not status["fault"])
            sleeps = wait_board("sleep", 3, 120, mark)
            record("B wakes up, finds no work and sleeps again", len(sleeps) >= 3,
                   awake_s=[round(event["awake_ms"] / 1000, 1) for event in sleeps[1:]],
                   asleep_s=[event["seconds"] for event in sleeps])
            began = time.monotonic()
            reply = command("configure", dict(RULE, target=20))
            record("Applying settings wakes B", reply.get("phase") == "completion", answer=reply.get("detail"),
                   seconds=round(time.monotonic() - began, 1))
            batch(20, "A batch of 20 is correct after sleeping")
        elif args.case == "sensor":
            mark = len(board)
            command("configure", dict(RULE, target=60))
            command("start")
            wait(lambda s: s["inspected"] >= 5, 20)
            began = time.monotonic()
            power(20, True)
            status = wait(lambda s: s["state"] == "Fault", 10)
            record("A sensor failure stops the batch", status and "sensor" in status["fault"],
                   seconds=round(time.monotonic() - began, 1), fault=status and status["fault"])
            time.sleep(1)
            stopped = http("/api/status")
            sleeps = wait_board("sleep", 3, 90, mark)
            record("B sleeps, checks the sensor after waking, and sleeps again", len(sleeps) >= 3
                   and all(event["reason"] == "sensor" for event in sleeps),
                   awake_s=[round(event["awake_ms"] / 1000, 1) for event in sleeps[1:]])
            status = http("/api/status")
            record("Nothing is made or inspected while the sensor is broken", status["state"] == "Fault"
                   and (status["produced"], status["inspected"]) == (stopped["produced"], stopped["inspected"]),
                   produced=status["produced"], inspected=status["inspected"])
            began = time.monotonic()
            power(20, False)
            continued(stopped, began, 90)
        elif args.case == "benchmark":
            http("/api/mode", dict(mode="benchmark"))
            mark = len(board)
            slept = wait_board("sleep", 1, 45, mark)
            record("B also sleeps when no gateway is connected", slept and slept[0]["reason"] == "idle")
            for protocol in ("tcp", "mqtt-q1"):
                time.sleep(4)
                began = time.monotonic()
                http("/api/benchmark/start", dict(protocol=protocol, payload_bytes=64, rate=50, faults=False,
                                                  serial_port=args.serial, host=args.inspector))
                status = wait(lambda s: not s["benchmark"]["running"], 90)
                last = status["benchmark"]["results"][-1]
                record(f"The {protocol} benchmark wakes B and completes", last["status"] == "completed"
                       and last["on_time"] == 500, on_time=last.get("on_time"), median_ms=last.get("median_ms"),
                       total_s=round(time.monotonic() - began, 1), error=last.get("error"))
                wait_board("sleep", len(said("sleep", mark)) + 1, 60, mark)
            http("/api/mode", dict(mode="production"))
        else:
            command("configure", dict(RULE, target=60, cycle_ms=500))
            command("start")
            wait(lambda s: s["inspected"] >= 3, 20)
            mark = len(board)
            print("NOW turn B's Wi-Fi network off.", flush=True)
            status = wait(lambda s: s["state"] == "Fault", 180)
            record("Losing the network stops the batch", status, fault=status and status["fault"])
            sleeps = wait_board("sleep", 3, 200, mark)
            record("B sleeps longer after each failed try", [event["seconds"] for event in sleeps[:3]] == [10, 20, 30]
                   and all(event["reason"] == "network" for event in sleeps[:3]),
                   asleep_s=[event["seconds"] for event in sleeps],
                   awake_s=[round(event["awake_ms"] / 1000, 1) for event in sleeps[1:]])
            stopped = http("/api/status")
            print("NOW turn B's Wi-Fi network on again.", flush=True)
            continued(stopped, time.monotonic(), 300)
    finally:
        power(300)
        time.sleep(1.5)
        running = False
        listener.join(2)
        uart.close()
        capture.terminate()
        capture.wait()
        if args.link == "tcp":
            times = [float(line) for line in subprocess.run(
                [str(Path(args.dumpcap).with_name("tshark.exe")), "-r", str(pcap), "-Y", f"eth.src=={args.board_mac}",
                 "-T", "fields", "-e", "frame.time_epoch"], capture_output=True, text=True).stdout.split()]
            # Each planned sleep, without its first second (the last packets) and last second.
            naps = [(event["time_ns"] / 1e9 + 1, event["time_ns"] / 1e9 + event["seconds"] - 1) for event in said("sleep")]
            naps = [nap for nap in naps if times and nap[1] < max(times)]
            sent = sum(start < moment < end for start, end in naps for moment in times)
            record("B sends no packet while it sleeps", naps and not sent, sleeps_checked=len(naps),
                   packets_while_asleep=sent, packets_in_total=len(times))
        (args.output / f"{label}.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        (args.output / f"{label}-board.jsonl").write_text("".join(json.dumps(event) + "\n" for event in board),
                                                          encoding="utf-8")
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
