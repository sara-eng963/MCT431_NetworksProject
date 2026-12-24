"""Check wireless firmware updates on the real ESP32 B, with its serial log and a packet capture.

Start Gateway/server.py and run scripts/make_test_firmware.py first. USB is used only to read B's
messages and, in the "interrupted" case, to restart it in the middle of an update.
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

import validate_relay  # Adds the Gateway folder to the import path.
import firmware
from inspection_client import InspectionClient
from inspection_protocol import JOB
from relay_link import SecureTcp, saved_key
import gateway_access  # noqa: F401 - signs in to the gateway

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / ".tools/test-firmware"
BATCH = dict(target=20, cycle_ms=300, inspection_ms=50, n=4, k=1, capacity=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=["refused", "good", "interrupted", "crash", "silent", "send", "retry"])
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--board-port", required=True, help="Port of ESP32 B, identified by its MAC")
    parser.add_argument("--inspector", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--link", choices=["tcp", "relay"], default="tcp")
    parser.add_argument("--file", type=Path, help="For the case 'send'")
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

    def http(path, data=None, content="application/json"):
        body = data if isinstance(data, bytes) or data is None else json.dumps(data).encode()
        request = urllib.request.Request(args.base + path, headers={"Content-Type": content}, data=body)
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return json.load(error)

    def command(action, values=None):
        identifier = http("/api/command-id", {})["cmd_id"]
        return http("/api/command", dict(cmd_id=identifier, action=action, values=values or {}))

    def connect():
        for _ in range(4):
            reply = http("/api/connect", dict(serial_port=args.serial, host=args.inspector, link=args.link))
            if reply.get("connected"):
                return reply
            time.sleep(2)
        raise SystemExit(f"The gateway could not connect: {reply}")

    def send(image):
        return http("/api/firmware", image, "application/octet-stream")

    def reset_board():
        uart.rts = True      # Holds B in reset, as a power cut would stop it.
        time.sleep(0.5)
        uart.rts = False

    def update(image):
        """Update through the gateway. Return the final status and how long each part took."""
        began = time.monotonic()
        reply = send(image)
        if "update" not in reply:
            raise SystemExit(f"The gateway refused the update: {reply}")
        sent = reset_at = None
        while (status := http("/api/status"))["update"]["state"] in ("sending", "restarting"):
            if status["update"]["state"] == "restarting" and sent is None:
                sent = time.monotonic() - began
            if args.case == "retry" and not reset_at and status["update"]["sent"] > len(image) // 2:
                reset_at = status["update"]["sent"]
                reset_board()
            time.sleep(0.2)
        if args.case == "retry":
            record("B was reset halfway through the update", reset_at, sent=reset_at, size=len(image))
        return status, dict(sent_s=sent and round(sent, 1), total_s=round(time.monotonic() - began, 1))

    def batch():
        command("configure", BATCH)
        command("start")
        end = time.monotonic() + 40
        while (status := http("/api/status"))["state"] not in ("Idle", "Fault") and time.monotonic() < end:
            time.sleep(0.1)
        verdicts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        record("A batch of 20 is correct afterwards", status["outcome"] == "Completed" and len(verdicts) == 20 and all(
            (verdict == "FAIL") == ((part + 1) % 4 == 0) for part, verdict in verdicts.items()),
            parts=len(verdicts), outcome=status["outcome"], fault=status["fault"])

    def direct():
        for attempt in range(8):
            try:
                return InspectionClient(None, connection=SecureTcp(args.inspector, 9000, saved_key()))
            except OSError:
                if attempt == 7:
                    raise
                time.sleep(2)

    def refused_by_board(client, image, reason):
        try:
            firmware.send_image(client, image)
            answer = "accepted"
        except firmware.UpdateRefused as error:
            answer = str(error)
        return reason in answer, answer

    def said(text, since=0):
        return any(text in line["text"] for line in board[since:])

    uart = serial.Serial(port=None, baudrate=115200, timeout=0.25)
    uart.port = args.board_port
    uart.dtr = uart.rts = False
    uart.open()

    def listen():
        while running:
            text = uart.readline().decode(errors="replace").strip()
            if text:
                board.append(dict(time_ns=time.time_ns(), text=text[:300]))
    listener = threading.Thread(target=listen, daemon=True)
    listener.start()

    host = f"tcp port 9000 and host {args.inspector}" if args.link == "tcp" else "tcp port 8883"
    pcap = args.output / f"{label}.pcapng"
    capture = subprocess.Popen([args.dumpcap, "-q", "-i", "Wi-Fi", "-f", host, "-w", str(pcap), "-a", "duration:400"],
                               stderr=subprocess.DEVNULL)
    good = next(TESTS.glob("good-*.bin")).read_bytes()
    try:
        before = connect()["firmware"]
        print(f"B runs {before}", flush=True)
        if args.case == "refused":
            station_a = next((ROOT / "Production_ESP/.pio/build").glob("*/firmware.bin")).read_bytes()
            damaged = good[:500000] + bytes([good[500000] ^ 1]) + good[500001:]
            for name, image in (("Firmware of station A", station_a), ("One changed bit in the file", damaged),
                                ("A file that is not firmware", Path(__file__).read_bytes())):
                record(f"Gateway refuses: {name}", "detail" in (reply := send(image)), answer=reply.get("detail"))
            http("/api/mode", dict(mode="benchmark"))    # Releases B, so the gateway's checks are not used below.
            client = direct()
            for name, image, reason in (("firmware of station A", station_a, "not made for this station"),
                                        ("one changed bit in the file", damaged, "damaged")):
                passed, answer = refused_by_board(client, image, reason)
                record(f"B itself refuses: {name}", passed, answer=answer)
            client.reset()
            client.configure(5, 3000, 4, 0)
            client.last_id += 1
            client.send(JOB.pack(17, client.boot, client.last_id, client.batch, 3))
            passed, answer = refused_by_board(client, good, "inspecting")
            record("B itself refuses an update while it inspects a part", passed, answer=answer)
            client.close()
            http("/api/mode", dict(mode="production"))
            time.sleep(1)
            after = connect()["firmware"]
            record("B still runs the same firmware", after["slot"] == before["slot"] and not said('"slot"'), running=after)
        elif args.case == "interrupted":
            http("/api/mode", dict(mode="benchmark"))
            for name in ("The gateway disappears halfway", "B is reset halfway"):
                client, mark = direct(), len(board)

                class Halfway(Exception):
                    pass

                def stop(done):
                    if done > len(good) // 2:
                        raise Halfway
                try:
                    firmware.send_image(client, good, stop)
                except Halfway:
                    pass
                if "reset" in name:
                    reset_board()
                client.close()
                time.sleep(1)
                client = direct()
                after = firmware.read_info(client)
                client.close()
                record(name + ": B keeps its firmware", after["slot"] == before["slot"]
                       and after["version"] == before["version"], running=after)
            http("/api/mode", dict(mode="production"))
            time.sleep(1)
            connect()
            batch()
        else:
            path = args.file or next(TESTS.glob("good-*.bin" if args.case in ("good", "retry") else f"{args.case}-*.bin"))
            image = path.read_bytes()
            version = firmware.check_image(image)
            status, times = update(image)
            after, outcome = status["firmware"], status["update"]
            if args.case in ("good", "send", "retry"):
                record(f"B updates itself to {version} without USB", outcome["state"] == "completed"
                       and after["version"] == version and after["slot"] != before["slot"], running=after, **times,
                       message=outcome["message"])
                record("B confirms the new firmware after the gateway's contact", said("firmware_confirmed"))
            else:
                record(f"B gives up version {version} and returns", outcome["state"] == "returned"
                       and after["version"] == before["version"] and after["slot"] == before["slot"]
                       and after["returned"], running=after, **times, message=outcome["message"])
                record("The new firmware really was started", said("test_crash" if args.case == "crash" else "test_never"))
            record("The gateway is connected and Idle", status["connected"] and status["state"] == "Idle",
                   fault=status["fault"])
            batch()
        time.sleep(1)
    finally:
        capture.terminate()
        capture.wait()
        running = False
        listener.join(2)
        uart.close()
        if args.case in ("good", "send") and pcap.is_file():
            data = pcap.read_bytes()
            pieces = [image[start:start + 32] for start in range(0, len(image) - 32, 4096)
                      if len(set(image[start:start + 32])) > 12]
            found = sum(piece in data for piece in pieces)
            record("No piece of the firmware is readable in the capture", len(data) > len(image) and not found,
                   pieces_checked=len(pieces), captured_bytes=len(data))
        (args.output / f"{label}.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
        (args.output / f"{label}-board.jsonl").write_text("".join(json.dumps(line) + "\n" for line in board),
                                                          encoding="utf-8")
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
