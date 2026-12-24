"""Check MQTT operator access on the real stations while Wireshark's dumpcap records it.

Start scripts/mqtt_broker.py and Gateway/server.py --mqtt first. This runs two short batches.
"""
import argparse
import csv
import json
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from capture_comparison import redact
from operator_mqtt import PROFILE, LoginRefused, OperatorClient, show_reply
from mqtt_topics import COMMAND, OPERATOR, SERVICE, VIEWER
import gateway_access  # noqa: F401 - signs in to the gateway

RULE = dict(n=4, k=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--inspector", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--interface", action="append", default=[], help="dumpcap interface; repeat for more")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    host, port, accounts = profile["host"], profile["port"], profile["accounts"]
    args.output.mkdir(parents=True, exist_ok=True)
    results, clients = [], []

    def http(path, data=None):
        request = urllib.request.Request(args.base + path, headers={"Content-Type": "application/json"},
                                         data=None if data is None else json.dumps(data).encode())
        with urllib.request.urlopen(request, timeout=15) as response:
            return json.load(response)

    def login(name, password=None, **options):
        clients.append(OperatorClient(host, port, name, password or accounts[name], **options))
        return clients[-1]

    def record(name, passed, **details):
        results.append(dict(test=name, passed=bool(passed), time_ns=time.time_ns(), **details))
        print(f"{'PASS' if passed else 'FAIL'}  {name}", flush=True)

    def refused(name, account, password=None, **options):
        try:
            login(account, password, **options)
        except LoginRefused as error:
            record(name, True, answer=str(error))
        else:
            record(name, False)

    def rejected(name, client, payload, reason):
        before = http("/api/status")
        # Every client sees every reply, so drop older ones and match the expected reason.
        while not client.replies.empty():
            client.replies.get_nowait()
        client.publish(COMMAND, payload)
        try:
            reply = client.wait_reply(lambda item: item["phase"] == "rejected" and reason in item["reason"], timeout=5)
        except TimeoutError:
            reply = None
        after = http("/api/status")
        same = all(before[key] == after[key] for key in ("state", "batch_id", "configured"))
        record(name, reply and same, reply=reply)

    def wait_state(done, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = http("/api/status")
            if done(status):
                return status
            time.sleep(0.1)
        raise TimeoutError(f"Unexpected state: {status['state']}, {status['fault'] or status['outcome']}")

    def run():
        http("/api/connect", dict(serial_port=args.serial, host=args.inspector, port=9000))
        operator, viewer = login(OPERATOR), login(VIEWER)
        record("Operator and viewer log in", True)
        refused("Wrong password refused", OPERATOR, "not-the-password")
        refused("Unknown account refused", "intruder", "guess")
        refused("Missing login refused", "", "guess")
        refused("Stolen gateway client ID refused", VIEWER, client_id=SERVICE)
        rejected("Viewer may not send Stop", viewer, dict(cmd_id=1, action="stop", values={}), "may not publish")
        rejected("Broken JSON rejected", operator, b"start please", "Invalid JSON")
        rejected("Command without an ID rejected", operator, dict(action="start"), "cmd_id")
        rejected("Text instead of a number rejected", operator,
                 dict(cmd_id=1, action="configure", values=dict(target="ten")), "target")
        phases = operator.command("start")
        record("Start before Configure rejected", phases[-1]["phase"] == "rejected", phases=phases)

        settings = dict(target=8, cycle_ms=300, inspection_ms=200, capacity=5, **RULE)
        phases = operator.command("configure", settings, on_reply=show_reply)
        record("Configure: three separate phases",
               [item["phase"] for item in phases] == ["delivery", "acceptance", "completion"], phases=phases)
        identifier = operator.new_identifier()
        first = operator.command("start", cmd_id=identifier, on_reply=show_reply)
        repeated = operator.command("start", cmd_id=identifier, on_reply=show_reply)
        record("Repeated Start runs once", first[-1]["duplicate"] is False and repeated[-1]["duplicate"] is True,
               first=first, repeated=repeated)
        pause = operator.command("pause", on_reply=show_reply)
        resume = operator.command("resume", on_reply=show_reply)
        record("Pause and Resume", pause[-1]["state"] == "Paused" and resume[-1]["state"] == "Running")
        done = wait_state(lambda status: status["state"] != "Running")
        verdicts = [(part["part_id"], part["verdict"]) for part in done["parts"]]
        correct = all(verdict == ("FAIL" if (part + RULE["k"]) % RULE["n"] == 0 else "PASS")
                      for part, verdict in verdicts)
        record("Batch started over MQTT completes with correct verdicts",
               done["outcome"] == "Completed" and len(verdicts) == 8 and correct,
               batch_id=done["batch_id"], accepted=done["accepted"], rejected=done["rejected"])
        time.sleep(1.2)
        live = [item for item in list(viewer.status.queue)]
        record("Viewer saw live status up to completion",
               live[-1][1]["outcome"] == "Completed" and live[-1][1]["batch_id"] == done["batch_id"],
               updates=len(live))

        operator.command("configure", dict(settings, target=50))
        operator.command("start")
        stop = operator.command("stop", on_reply=show_reply)
        record("Stop aborts a running batch", stop[-1]["state"] == "Idle" and
               http("/api/status")["outcome"] == "Aborted", phases=stop)
        record("HTTP still works", http("/api/command-id", {})["cmd_id"] > stop[-1]["cmd_id"])

    with tempfile.TemporaryDirectory() as private:
        raw, capture = Path(private) / "raw.pcapng", None
        if args.interface:
            command = [args.dumpcap, "-q", "-w", str(raw), "-a", "duration:180"]
            for interface in args.interface:
                command += ["-i", interface, "-f", f"(tcp port {port} and not host {args.inspector}) or "
                                                   f"(host {args.inspector} and tcp port 9000)"]
            capture = subprocess.Popen(command, stderr=subprocess.DEVNULL)
            time.sleep(3)
            if capture.poll() is not None:
                raise SystemExit("dumpcap did not start; check the interface names.")
        try:
            run()
        finally:
            for client in clients:
                client.close()
            if capture:
                time.sleep(1)
                capture.terminate()
                capture.wait()
                (args.output / "operator.pcapng").write_bytes(redact(raw.read_bytes(), accounts.values()))
            (args.output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
            with (args.output / "results.csv").open("w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["test", "passed", "time_ns"])
                writer.writerows([item["test"], item["passed"], item["time_ns"]] for item in results)
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
