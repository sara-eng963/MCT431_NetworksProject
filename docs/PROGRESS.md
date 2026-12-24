# Verified progress — updated 24 December 2026

## Milestone 1 implementation

The two-station application now runs end to end through the browser interface.
The gateway and browser were tested as separate processes on one Windows laptop.
A later separate operator laptop connected over the LAN and controlled a
completed 30-part batch (batch 3319905393: 25 accepted, 5 rejected).

- During acceptance A had MAC f4:2d:c9:86:f5:08 and B had MAC 3c:8a:1f:b0:4b:a8.
  Both were later replaced; see Milestone 2 below. The original A used COM7 during acceptance and later moved to COM3. Identify roles again
  after reconnecting; B may use the operator laptop for USB power.
- Current images were backed up before restoration; manifests and images remain
  under ignored `.tools/backups/`. The newer unrelated project firmware is retained.
- Both firmware projects build, flash and verify. B sends identified job/verdict
  serial logs as independent evidence, while operational jobs use Wi-Fi TCP.
- Gateway queue, full-queue Fault policy, batch tracking, four states, safe abort,
  duplicate/stale handling and identified HTTP/WebSocket operator interface exist.
- 45 automated host/native/API checks passed.
- Six final live cases passed: inspection faster; production faster with room;
  pause/resume; stop/abort; queue-full Fault; recovery with new runtime rule.
- Desktop and narrow browser layouts passed real control tests with no JavaScript
  errors. Three real parts completed from browser button commands.
- 61 distinct B-side completed jobs had matching serial requests. Actual PCAPNG
  packet bytes are preserved in the annotated version. A packet-matched example
  is job 235 / part 199, request frame 101 and completion frame 102.
- Plots use real application status samples and terminal completion events. They
  are application validation, not Milestone 2 protocol benchmarks.

## Evidence

`logs/milestone1-20261118/acceptance-final/results.json` contains six passing cases.
`status.csv` is the raw sampled status. Per-batch CSVs, serial/TCP JSONL and gateway
phase events are in the parent directory. `capture-final/` contains actual raw and
annotated captures plus packet indices. `dashboard/` contains browser screenshots
and checks. `evidence-verification.json` records consistency assertions.

Earlier failed runs are retained as diagnostics. Real LAN delays can fill a small
queue even with a nominally fast inspector; the required Fault policy is explicit.
An initial broader PktMon capture is incomplete and is not used as the primary
packet evidence. Windows required elevation for real driver-level packet capture.

## What the student still needs to do

- Read and understand the code and the guide's oral checklist.
- Perform the live classroom demonstration and individual explanation.

## Milestone 2

- Replacement boards: A is 68:09:47:4c:5a:b4, B is 3c:8a:1f:af:c2:18.
- All six live acceptance cases passed again on both replacement boards
  (`logs/replacement-a-acceptance-20261223/`).
- Benchmark matrices are recorded for USB serial, TCP, UDP, MQTT QoS 0/1 and
  Modbus TCP. See [BENCHMARK_EVIDENCE.md](BENCHMARK_EVIDENCE.md).
- A 180-run same-session comparison of the five Wi-Fi protocols is recorded in
  `logs/milestone2/comparison-20261223/`, with a combined chart and interpretation.
- The team chose custom TCP for the production link between B and the gateway; the reasons are in
  [BENCHMARK_EVIDENCE.md](BENCHMARK_EVIDENCE.md).
- MQTT delays caused by Nagle's algorithm on B and the broker were found and fixed.
- An annotated Wireshark capture covers all five protocols on the current setup.
- MQTT operator commands and status work next to HTTP/WebSocket. Unauthorized and
  malformed commands are rejected and logged. 17 of 17 live checks passed on both boards
  (`logs/milestone2/mqtt-operator-20261224/`). See [mqtt-operator.md](mqtt-operator.md).
- Production and Benchmarking modes are selected on the operator page, and all six protocol
  tests run from it. 15 of 15 live checks passed on both boards
  (`logs/milestone2/mode-switch-20261224/`). See [operating-modes.md](operating-modes.md).
- The [Modbus register map](modbus-registers.md) is documented and 13 of 13 live checks match it.
- An encrypted link to B through an internet broker works between two separate networks:
  the laptop on the house Wi-Fi and B on a phone hotspot. Batches, recovery after B restarts and
  recovery after the hotspot is turned off all passed (`logs/milestone2/two-networks-20261224/`). See [two-networks.md](two-networks.md).
- The direct TCP link to B is encrypted with AES-256-GCM. 9 of 9 live checks passed, including refused
  attacks and a capture search (`logs/milestone2/encrypted-tcp-20261224/`). See
  [encryption.md](encryption.md).
- B gets new firmware over the encrypted link, without USB, and returns to the previous version by itself
  if the new one fails. 28 of 28 live checks passed (`logs/milestone2/wireless-update-20261224/`). See
  [wireless-updates.md](wireless-updates.md).
- A batch waits when B is lost and continues with the same part when B is back, checked on both boards with a sensor
  failure and a restart of B (`logs/milestone2/batch-continue-20261224/`).
- B sleeps after inactivity, a (simulated) sensor failure or a network drop, and recovers by itself. All 25 live
  checks passed (`logs/milestone2/sleep-mode-20261224/`). A network drop during a batch still has to be tested by
  hand. See [sleep-mode.md](sleep-mode.md).
- The final dashboard has a sign-in, a live animated production line, grouped settings and sound. Both real
  boards ran two full batches, pause and resume, a sensor failure, sleep and wake-up from this page
  (`logs/milestone2/dashboard-20261224/`). See [dashboard.md](dashboard.md).
- 143 automated checks pass, including the serial and comparison harnesses.
- Remaining work is listed in [NEXT_STEPS.md](NEXT_STEPS.md).

Submission reports remain local and are
excluded from the Git repository.
