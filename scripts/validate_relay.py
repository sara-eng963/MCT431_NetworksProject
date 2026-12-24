"""Check the encrypted internet link on the real stations, with a packet capture.

Start Gateway/server.py first. Runs batches through the internet broker, tries to replay recorded
messages, restarts ESP32 B during a batch (--board-port) and returns to the direct TCP link.
"""
import argparse
import json
import queue
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import serial
from playwright.sync_api import expect, sync_playwright

from capture_comparison import redact
from setup_cloud_broker import connect
from relay_link import ACCOUNT, SecureSession, load_settings, topics
import gateway_access  # noqa: F401 - signs in to the gateway

EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
BATCH = dict(target=20, cycle_ms=400, inspection_ms=50, n=4, k=1, capacity=20)


def first_answers(path):
    """Time from the first send of each job to its first delivery reply, in ms. A resent job counts once."""
    sent, answered = {}, {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        payload = bytes.fromhex(row.get("payload_hex", ""))
        if row["event"] == "tcp_tx" and payload[0] == 17:
            sent.setdefault(payload[5:9], row["monotonic_ns"])
        elif row["event"] == "tcp_rx" and payload[0] == 18 and payload[9] == 1 and payload[5:9] in sent:
            answered.setdefault(payload[5:9], (row["monotonic_ns"] - sent[payload[5:9]]) / 1e6)
    return list(answered.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--log-dir", required=True, type=Path, help="The gateway's --log-dir")
    parser.add_argument("--inspector", help="ESP32 B address, to finish with a batch over direct TCP")
    parser.add_argument("--isolated", metavar="ADDRESS",
                        help="ESP32 B address on its own hotspot, to show that a direct connection fails")
    parser.add_argument("--board-port", help="ESP32 B USB port, to restart it during a batch")
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--interface", default="Wi-Fi")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    settings = load_settings()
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

    def wait(done, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            status = http("/api/status")
            if done(status):
                return status
            time.sleep(0.05)
        raise TimeoutError(f"Waiting for {done.__name__}: {status['state']} {status['fault']}")

    def finished(status):
        return status["state"] in ("Idle", "Fault")

    def correct(status, target):
        verdicts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        return status["outcome"] == "Completed" and len(verdicts) == target and all(
            (verdict == "FAIL") == ((part + 1) % 4 == 0) for part, verdict in verdicts.items())

    def batch_on_page(page):
        page.locator("#serial").fill(args.serial)
        page.locator("#link").select_option("relay")
        expect(page.locator("#host-field")).to_be_hidden()
        page.locator("#connect").click()
        expect(page.locator("#message")).to_contain_text("Stations connected", timeout=20000)
        for key, value in BATCH.items():
            page.locator("#" + key).fill(str(value))
        page.locator("#configure").click()
        expect(page.locator("#start")).to_be_enabled(timeout=15000)
        page.locator("#start").click()
        expect(page.locator("#state")).to_have_text("Running")

    def run(page):
        page.goto(args.base)
        if args.isolated:
            ping = subprocess.run(["ping", "-n", "2", "-w", "1000", args.isolated], capture_output=True, text=True)
            reply = http("/api/connect", dict(serial_port=args.serial, host=args.isolated))
            record("Direct connection to ESP32 B fails", "TTL=" not in ping.stdout
                   and not http("/api/status")["connected"], address=args.isolated, answer=reply.get("detail"))
        expect(page.locator("#live")).to_have_text("Live status connected")
        # Someone who has the broker login and records everything the gateway sends.
        recorded, answers = queue.Queue(), queue.Queue()
        to_board, from_board = topics(settings["link"])
        login = (settings["host"], settings["port"], ACCOUNT, settings["accounts"][ACCOUNT], settings.get("ca"))
        spy = connect(*login, to_board, recorded)
        listener = connect(*login, from_board, answers)
        try:
            batch_on_page(page)
            time.sleep(2)
            messages = [recorded.get() for _ in range(recorded.qsize())]
            for message in messages:
                spy.publish(to_board, message, qos=1)
            status = wait(finished, 40)
            page.screenshot(path=str(args.output / "relay-batch.png"), full_page=True)
            record("Batch through the internet broker, all verdicts correct", correct(status, BATCH["target"]),
                   parts=len(status["parts"]), outcome=status["outcome"])
            record("Replayed messages changed nothing", status["produced"] == status["inspected"] == BATCH["target"]
                   and len({part["job_id"] for part in status["parts"]}) == BATCH["target"], replayed=len(messages))
            seen = messages + [recorded.get() for _ in range(recorded.qsize())]
            seen += [answers.get() for _ in range(answers.qsize())]
            batch = status["batch_id"].to_bytes(4, "big")
            record("Broker sees only encrypted messages", seen and not any(batch in item for item in seen),
                   messages=len(seen))
            stranger = SecureSession(bytes(32))
            spy.publish(to_board, stranger.open(), qos=1)
            time.sleep(2)
            replies = [answers.get() for _ in range(answers.qsize())]
            record("A wrong key gets no answer", not any(stranger.nonce in item for item in replies))
        finally:
            for client in (spy, listener):
                client.disconnect()
                client.loop_stop()

        latest = max(args.log_dir.glob("relay-*.jsonl"), key=lambda path: path.stat().st_mtime)
        delays = first_answers(latest)
        record("Every job was answered", len(delays) == BATCH["target"], median_ms=round(statistics.median(delays), 1),
               slowest_ms=round(max(delays), 1))

        if args.board_port:
            command("configure", dict(BATCH, target=100))
            command("start")
            wait(lambda status: status["inspected"] >= 2, 15)
            with serial.Serial(port=None, baudrate=115200) as uart:
                uart.port, uart.dtr, uart.rts = args.board_port, False, False
                uart.open()
                uart.rts = True
                time.sleep(0.12)
                uart.rts = False
                began = time.monotonic()
                status = wait(lambda status: status["state"] == "Fault", 10)
                record("Restarting ESP32 B stops the batch safely", True, seconds=round(time.monotonic() - began, 1),
                       fault=status["fault"])
                made = status["produced"]
                while "cmd_id" not in (reply := command("stop")) and time.monotonic() - began < 60:
                    time.sleep(1)
                record("Stop recovers the link after the restart", reply.get("state") == "Idle",
                       seconds=round(time.monotonic() - began, 1))
                # One part may already be on its way when A gets the pause.
                record("No parts were made after the fault", http("/api/status")["produced"] <= made + 1)
            command("configure", dict(BATCH, target=4))
            command("start")
            record("A new batch works after recovery", correct(wait(finished, 20), 4))

        if args.inspector:
            http("/api/connect", dict(serial_port=args.serial, host=args.inspector))
            command("configure", dict(BATCH, target=4))
            command("start")
            status = wait(finished, 20)
            record("Direct TCP link still works", correct(status, 4) and status["link"] == "tcp")

    with tempfile.TemporaryDirectory() as private, sync_playwright() as playwright:
        raw = Path(private) / "raw.pcapng"
        capture_filter = f"tcp port {settings['port']}" + "".join(
            f" or host {address}" for address in (args.inspector, args.isolated) if address)
        capture = subprocess.Popen([args.dumpcap, "-q", "-i", args.interface, "-f", capture_filter, "-w", str(raw),
                                    "-a", "duration:240"], stderr=subprocess.DEVNULL)
        time.sleep(2)
        if capture.poll() is not None:
            raise SystemExit("dumpcap did not start; check the interface name.")
        browser = playwright.chromium.launch(executable_path=EDGE, headless=True)
        try:
            run(browser.new_page(viewport={"width": 1280, "height": 900}))
        finally:
            browser.close()
            time.sleep(1)
            capture.terminate()
            capture.wait()
            secrets = [*settings["accounts"].values()]
            data = raw.read_bytes()
            # Check only the internet link; B also uses the local benchmark broker without TLS.
            link = subprocess.run([str(Path(args.dumpcap).with_name("tshark.exe")), "-r", str(raw), "-Y",
                                   f"tcp.port=={settings['port']}", "-T", "fields", "-e", "tcp.payload"],
                                  capture_output=True, text=True, check=True).stdout.split()
            stream = bytes.fromhex("".join(link))
            record("No login or topic is readable on the internet link", stream and not any(
                item.encode() in stream for item in (*settings["accounts"], "mct431/link", settings["link"])),
                bytes=len(stream))
            (args.output / "relay.pcapng").write_bytes(redact(data, secrets))
            (args.output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
