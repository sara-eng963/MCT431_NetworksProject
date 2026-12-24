# MCT431 — Production and inspection network

The production/inspection application is implemented and tested with two real
ESP32 boards. The Python gateway and operator browser can run on one laptop for
development. Milestone 2 protocol benchmarks are recorded; see
[current progress](docs/PROGRESS.md) for what remains.

Start here: [Milestone 1 guide, diagrams and demonstration checklist](docs/MILESTONE1.md).
See [current verified progress](docs/PROGRESS.md) for evidence and remaining
classroom requirements.

## Start the operator interface

For startup with Wi-Fi setup every time, connect B by USB and run:

```powershell
.\scripts\start_project.ps1
```

Enter the phone hotspot or router name/password and select B's USB port. Use
2.4 GHz mode and connect both laptops to that network. After the popup reports
Connected, close it. The launcher starts or reuses the gateway, opens a results
terminal and opens the local panel. Use the gateway PC's new network IP on the
separate operator laptop. Enter A's USB port and B's new IP, connect stations
and start a batch. The popup can replace saved credentials without erasing
firmware, after uploading the updated inspection firmware once.

PowerShell in this repository:

```powershell
.\.venv\Scripts\python.exe Gateway/server.py --bind 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. Sign in, connect the stations, then start a batch.
Create the account once with `scripts/setup_login.py`. See [Dashboard](docs/dashboard.md).
Select A's actual serial port after identifying the board. B's IP is prefilled
from local setup when available. Port numbers and DHCP addresses may change.

For a fresh environment, install `requirements.txt`; firmware tooling is in
`requirements-build.txt`. Build/flash with `scripts/build.ps1` (the full guide
explains Windows path handling). For a separate operator PC, bind to `0.0.0.0`
and open the gateway's LAN address from that PC.

## Production and Benchmarking modes

Choose the mode at the top of the page. Benchmarking runs USB serial, TCP, UDP, MQTT QoS 0/1 and
Modbus TCP tests on the real stations. See [Operating modes](docs/operating-modes.md).

## MQTT operator access

MQTT adds a login-protected way to send commands and watch status, next to the web page.
See [MQTT operator commands](docs/mqtt-operator.md) for setup, topics and the rejection
demonstration.

## Encryption

Messages between B and the gateway are encrypted once B has its key. See
[Encryption](docs/encryption.md) for setup, what is covered and the test results.

## Wireless firmware updates

The operator page can send new firmware to B over the encrypted link. B returns to its previous firmware
if the new one fails. See [Wireless updates](docs/wireless-updates.md).

## Sleep mode

B goes into deep sleep after a sensor failure, a network drop or a long time without work, and comes back by
itself. The sensor failure is simulated from the page. See [Sleep mode](docs/sleep-mode.md).

## Stations on different networks

The gateway can also reach B through an encrypted internet connection. See
[Two isolated networks](docs/two-networks.md) for setup and what has been tested.

## Gateway terminal results

In a second terminal, run the read-only live view:

```powershell
.\.venv\Scripts\python.exe scripts/gateway_monitor.py
```

It shows the same WebSocket status as the browser: batch outcome, counts, faults
and the latest ten parts with their job IDs and verdicts. It does not open either
ESP32 connection or start another server. Ctrl+C closes only the monitor. Start
the gateway server once; error 10048 on port 8000 means a server already owns it.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/validate_milestone1.py --serial COM7 --inspector B_IP
```

Live validation starts and aborts virtual batches; run it only when no other
operator is using the stations. B accepts one TCP client. The standalone
`inspection_smoke.py` must run before connecting the gateway.

## Milestone 1 scope

- A: SLIP-framed USB serial, ATR/CRC, runtime settings, identified parts/commands.
- B: length-prefixed TCP, runtime inspection rule/time, verdict computed on B.
- Gateway: bounded queue, Idle/Running/Paused/Fault, complete-batch counts,
  acknowledgements, timeouts/retries, duplicate/stale protection.
- Operator: HTTP controls and WebSocket live status. Milestone 2 adds authenticated MQTT.
- Evidence: real hardware acceptance results, CSVs, serial logs, annotated actual
  PCAPNG, plots, and browser screenshots under `logs/milestone1-20261118/`.

The full-queue policy is **Fault**, not silent loss. Pause lets an active
inspection finish and holds queued work. Stop explicitly aborts remaining work.

The six-case hardware suite used one laptop. A later separate operator laptop
connected over the LAN and controlled a completed 30-part batch (25 accepted,
5 rejected). Both PCs and B use the same router. The classroom demonstration
and individual oral explanation remain to be performed.

## Benchmark results and Wireshark evidence

See the [benchmark and packet evidence index](docs/BENCHMARK_EVIDENCE.md) for
raw results, charts, annotated captures, and the exact frames to inspect.

## Assignment documents

- [Project description](docs/MCT431%20Project%20Fall%2026.pdf)
- [Bonus requirements](docs/MCT431%20Bonus%20Requirements.pdf)
