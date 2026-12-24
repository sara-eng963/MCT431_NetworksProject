"""Check the encrypted direct TCP link on the real stations, with a packet capture.

Start Gateway/server.py first, with ESP32 B on the gateway's network. Attacks B directly while the
gateway has released it, then runs a batch and searches the captured packets for readable data.
"""
import argparse
import json
import secrets
import socket
import statistics
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from validate_relay import first_answers
from inspection_client import InspectionClient
from inspection_protocol import CONFIGURE, frame
from relay_link import SecureTcp, saved_key
import gateway_access  # noqa: F401 - signs in to the gateway

BATCH = dict(target=20, cycle_ms=400, inspection_ms=50, n=4, k=1, capacity=20)


class Middle:
    """Someone between the gateway and B. Records the gateway's bytes and can change one message."""
    def __init__(self, board, change=None):
        self.change = change
        self.recorded = b""
        self.board = socket.create_connection((board, 9000), timeout=5)
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        gateway, _ = self.server.accept()
        threading.Thread(target=self.back, args=(gateway,), daemon=True).start()
        stream, count = gateway.makefile("rb"), 0
        try:
            while prefix := stream.read(2):
                message = stream.read(struct.unpack(">H", prefix)[0])
                self.recorded += prefix + message
                count += 1
                if count == self.change:
                    message = message[:20] + bytes([message[20] ^ 1]) + message[21:]
                self.board.sendall(prefix + message)
        except OSError:
            pass
        self.close()

    def back(self, gateway):
        try:
            while data := self.board.recv(512):
                gateway.sendall(data)
        except OSError:
            pass
        gateway.close()

    def close(self):
        try:
            self.board.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.board.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--inspector", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--log-dir", required=True, type=Path, help="The gateway's --log-dir")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--interface", default="Wi-Fi")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    key = saved_key()
    results = []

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

    def stranger(data):
        """Send bytes to B. Return everything it answers and the seconds until it hangs up."""
        with socket.create_connection((args.inspector, 9000), timeout=5) as connection:
            began, answer = time.monotonic(), b""
            connection.settimeout(8)
            try:
                if data:
                    connection.sendall(data)
                while part := connection.recv(512):
                    answer += part
            except ConnectionError:
                pass
            except socket.timeout:
                return answer, None
            return answer, round(time.monotonic() - began, 1)

    def attacks():
        answer, seconds = stranger(frame(CONFIGURE.pack(16, 1, 1, 5, 200, 4, 0)))
        record("Unencrypted command is refused", answer == b"" and seconds is not None, closed_after_s=seconds)
        answer, seconds = stranger(b"")
        record("Silent stranger learns nothing and is disconnected", answer == b"" and seconds is not None,
               closed_after_s=seconds)
        try:
            SecureTcp(args.inspector, 9000, secrets.token_bytes(32)).close()
            refused = False
        except ConnectionError:
            refused = True
        record("Wrong key is refused", refused)

        middle = Middle(args.inspector)
        client = InspectionClient(None, connection=SecureTcp("127.0.0.1", middle.port, key))
        client.reset()
        client.configure(5, 50, 4, 0)
        verdicts = [client.inspect(part)["verdict"] for part in (3, 4)]
        client.close()
        time.sleep(1)
        answer, seconds = stranger(middle.recorded)
        # B may answer the recorded opening, but none of the recorded commands.
        record("Replaying a recorded session does nothing", verdicts == [1, 2] and len(answer) <= 51
               and seconds is not None, recorded_bytes=len(middle.recorded), answer_bytes=len(answer))

        middle = Middle(args.inspector, change=4)
        time.sleep(0.5)
        try:
            client = InspectionClient(None, connection=SecureTcp("127.0.0.1", middle.port, key))
            client.reset()
            client.configure(5, 50, 4, 0)
            outcome = "accepted"
        except (OSError, TimeoutError) as error:
            outcome = type(error).__name__
        record("One changed bit ends the connection", outcome != "accepted", gateway_saw=outcome)
        time.sleep(1)

    def batch():
        reply = http("/api/connect", dict(serial_port=args.serial, host=args.inspector))
        status = http("/api/status")
        record("Gateway connects with encryption", status["connected"] and status["encrypted"]
               and status["link"] == "tcp", answer=reply.get("detail"))
        command("configure", BATCH)
        command("start")
        end = time.monotonic() + 30
        while (status := http("/api/status"))["state"] not in ("Idle", "Fault") and time.monotonic() < end:
            time.sleep(0.1)
        verdicts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        record("Batch over encrypted TCP, all verdicts correct", status["outcome"] == "Completed"
               and len(verdicts) == BATCH["target"] and all((verdict == "FAIL") == ((part + 1) % 4 == 0)
                                                            for part, verdict in verdicts.items()),
               parts=len(verdicts), outcome=status["outcome"])
        log = max(args.log_dir.glob("tcp-*.jsonl"), key=lambda path: path.stat().st_mtime)
        delays = first_answers(log)
        record("Every job was answered", len(delays) == BATCH["target"],
               median_ms=round(statistics.median(delays), 1), slowest_ms=round(max(delays), 1))
        return [bytes.fromhex(row["payload_hex"]) for row in map(json.loads, log.read_text().splitlines())
                if "payload_hex" in row]

    pcap = args.output / "encrypted-tcp.pcapng"
    capture = subprocess.Popen([args.dumpcap, "-q", "-i", args.interface, "-f",
                                f"tcp port 9000 and host {args.inspector}", "-w", str(pcap), "-a", "duration:200"],
                               stderr=subprocess.DEVNULL)
    time.sleep(2)
    if capture.poll() is not None:
        raise SystemExit("dumpcap did not start; check the interface name.")
    try:
        http("/api/mode", dict(mode="benchmark"))   # Releases both stations.
        time.sleep(1)
        try:
            attacks()
        finally:
            http("/api/mode", dict(mode="production"))
        messages = batch()
        time.sleep(1)
    finally:
        capture.terminate()
        capture.wait()
        port = max((int(line) for line in subprocess.run(
            [str(Path(args.dumpcap).with_name("tshark.exe")), "-r", str(pcap), "-Y", "tcp.flags.syn==1&&tcp.flags.ack==0",
             "-T", "fields", "-e", "tcp.stream"], capture_output=True, text=True).stdout.split()), default=-1)
        payload = bytes.fromhex("".join(subprocess.run(
            [str(Path(args.dumpcap).with_name("tshark.exe")), "-r", str(pcap), "-Y", f"tcp.stream=={port}",
             "-T", "fields", "-e", "tcp.payload"], capture_output=True, text=True).stdout.split()))
        if "messages" in locals():
            readable = sum(message in payload for message in messages)
            record("No inspection message is readable in the capture", len(payload) > 1000 and readable == 0,
                   messages_checked=len(messages), captured_bytes=len(payload))
        (args.output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
