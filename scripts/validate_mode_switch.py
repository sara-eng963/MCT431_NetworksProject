"""Use the real operator page to switch modes and run every benchmark, with a packet capture.

Start scripts/mqtt_broker.py and Gateway/server.py --mqtt first. This runs two short batches
and seven benchmark trials on the real stations, about two minutes in total.
"""
import argparse
import json
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from capture_comparison import redact
from mqtt_topics import PROFILE
import gateway_access

EDGE = "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"
NAMES = ["USB serial", "TCP", "UDP", "MQTT QoS 0", "MQTT QoS 1", "Modbus TCP"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Port of ESP32 A, identified by its MAC")
    parser.add_argument("--inspector", required=True, help="ESP32 B address")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("--interface", action="append", default=[], help="dumpcap interface; repeat for more")
    parser.add_argument("--dumpcap", default=r"C:\Program Files\Wireshark\dumpcap.exe")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    results = []

    def record(name, passed, **details):
        results.append(dict(test=name, passed=bool(passed), time_ns=time.time_ns(), **details))
        print(f"{'PASS' if passed else 'FAIL'}  {name}", flush=True)

    def http(path, data=None):
        request = urllib.request.Request(args.base + path, headers={"Content-Type": "application/json"},
                                         data=None if data is None else json.dumps(data).encode())
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            return json.load(error)

    def batch(page, name):
        page.locator("#connect").click()
        expect(page.locator("#message")).to_contain_text("Stations connected", timeout=15000)
        values = dict(target=4, cycle_ms=200, inspection_ms=100, n=4, k=1, capacity=8)
        for key, value in values.items():
            page.locator("#" + key).fill(str(value))
        page.locator("#configure").click()
        expect(page.locator("#start")).to_be_enabled(timeout=15000)
        page.locator("#start").click()
        expect(page.locator("#state")).to_have_text("Running")
        locked = page.locator("#mode-benchmark").is_disabled()
        refused = http("/api/mode", {"mode": "benchmark"}).get("detail", "")
        expect(page.locator("#outcome")).to_contain_text("Completed", timeout=20000)
        status = http("/api/status")
        parts = {part["part_id"]: part["verdict"] for part in status["parts"]}
        # B rejects when (part_id + 1) mod 4 is 0.
        record(name, len(parts) == 4 and all((verdict == "FAIL") == ((part + 1) % 4 == 0)
                                             for part, verdict in parts.items()), parts=parts)
        return locked and "Stop the batch" in refused

    def run(page):
        expect(page.locator("#live")).to_have_text("Live status connected")
        page.locator("#serial").fill(args.serial)
        page.locator("#link").select_option("tcp")
        page.locator("#host").fill(args.inspector)
        locked = batch(page, "Batch in Production mode")
        record("Mode cannot change while a batch runs", locked)

        page.locator("#mode-benchmark").click()
        expect(page.locator("#message")).to_contain_text("Benchmarking mode")
        status = http("/api/status")
        record("Switch to Benchmarking releases both stations", status["mode"] == "benchmark" and
               not status["connected"] and not page.locator("#start").is_visible())
        identifier = http("/api/command-id", {})["cmd_id"]
        reply = http("/api/command", {"cmd_id": identifier, "action": "start", "values": {}})
        record("Production command refused while benchmarking", "Production mode" in str(reply.get("detail")))

        page.locator("#protocol").select_option("all")
        page.locator("#faults").check()
        page.locator("#run").click()
        expect(page.locator("#state")).to_have_text("Testing")
        expect(page.locator("#progress-text")).to_contain_text("Test 2 of 6", timeout=30000)
        page.screenshot(path=str(args.output / "running.png"), full_page=True)
        expect(page.locator("#state")).to_have_text("Ready", timeout=120000)
        rows = http("/api/status")["benchmark"]["results"]
        shown = page.locator("#results tr").all_inner_texts()
        for name, row in zip(NAMES, rows):
            # A result with losses is still a valid measurement; what matters is a complete trial.
            record(f"{name}: 500-message fault test", row["status"] == "completed" and
                   row["recovery_s"] is not None and any(name in line for line in shown), result=row)
        record("Every protocol gave one result", len(rows) == len(shown) == 6)

        page.locator("#protocol").select_option("tcp")
        page.locator("#faults").uncheck()
        page.locator("#run").click()
        expect(page.locator("#progress-text")).to_contain_text("TCP · sent", timeout=10000)
        time.sleep(2)
        began = time.monotonic()
        page.locator("#cancel").click()
        expect(page.locator("#state")).to_have_text("Ready", timeout=5000)
        record("Stop ends a test", http("/api/status")["benchmark"]["results"][-1]["status"] == "stopped",
               seconds=round(time.monotonic() - began, 2))
        page.screenshot(path=str(args.output / "results.png"), full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        fits = page.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        page.screenshot(path=str(args.output / "results-phone.png"), full_page=True)
        page.set_viewport_size({"width": 1280, "height": 900})
        record("Page fits a phone screen", fits)

        page.locator("#mode-production").click()
        expect(page.locator("#message")).to_contain_text("Production mode")
        batch(page, "Batch after returning to Production mode")
        page.screenshot(path=str(args.output / "production.png"), full_page=True)

    with tempfile.TemporaryDirectory() as private, sync_playwright() as playwright:
        raw, capture = Path(private) / "raw.pcapng", None
        if args.interface:
            command = [args.dumpcap, "-q", "-w", str(raw), "-a", "duration:240"]
            for interface in args.interface:
                command += ["-i", interface, "-f", f"host {args.inspector} or tcp port {profile['port']}"]
            capture = subprocess.Popen(command, stderr=subprocess.DEVNULL)
            time.sleep(3)
            if capture.poll() is not None:
                raise SystemExit("dumpcap did not start; check the interface names.")
        browser = playwright.chromium.launch(executable_path=EDGE, headless=True)
        errors = []
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 900})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.context.add_cookies([gateway_access.browser_cookie(args.base)])
            page.goto(args.base + "/classic")
            try:
                run(page)
            except Exception:
                page.screenshot(path=str(args.output / "failure.png"), full_page=True)
                raise
            record("No errors in the page", not errors, errors=errors)
        finally:
            browser.close()
            if capture:
                time.sleep(1)
                capture.terminate()
                capture.wait()
                (args.output / "mode-switch.pcapng").write_bytes(
                    redact(raw.read_bytes(), profile["accounts"].values()))
            (args.output / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    failed = [item["test"] for item in results if not item["passed"]]
    print(f"{len(results) - len(failed)}/{len(results)} checks passed")
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
