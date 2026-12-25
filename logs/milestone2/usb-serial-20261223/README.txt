MCT431 | USB serial benchmark on ESP32 A

First run started 2026-12-23 15:31:49 UTC.
Board: replacement ESP32 A, MAC 68:09:47:4c:5a:b4, on COM9 at 115200 baud, 8N1.
This is a wired point-to-point link. The other benchmarks use Wi-Fi to ESP32 B,
so this result describes a different physical connection and a different board.

Results
-------
36 runs of 500 scheduled records: 16, 64 and 128 byte payloads at 10 and 50
messages per second, with three normal and three controlled-fault repeats each.
No run was interrupted or repeated.

Normal operation
  9,000 of 9,000 unique requests returned a correct reply within one second (100%).
  0 late, 0 missing, 0 invalid, 0 duplicate, 0 out of order.

Controlled faults
  8,961 of 8,982 unique requests returned a correct reply within one second (99.77%).
  0 late, 0 invalid, 0 out of order, 18 duplicate replies (sequence 200, as planned).
  21 requests had no reply. 18 are sequence 300, damaged on purpose and rejected by A.
  The other 3 are sequence 399 in the three 128 B, 50/s fault runs. The port closes
  about 20 ms after 399 is sent, while a 128 B round trip takes about 27 ms, so the
  reply was still in transit. This comes from the interruption, not from line errors.
  18/18 runs recovered. Median 269.7 ms (range 260.0 to 281.1 ms), including the
  250 ms hold.

Median round trip: about 7 ms (16 B), 16 ms (64 B), 27 ms (128 B). Pooled p95 stayed
within 1.2 ms of the median in every workload.

Interpretation
--------------
Round-trip time follows record size because the line rate dominates. A 128 B record
is 138 bytes plus SLIP framing. At 115200 baud, 8N1, that takes at least 12.2 ms in
each direction, or 24.3 ms of the measured 27 ms. Send rate made no visible difference.
Little headroom remains above this load: 128 B at 50/s already uses about 61% of the
line in each direction.

Method
------
The gateway sends each ATR in one SLIP frame. A checks the CRC, payload size and
payload bytes, then returns the same record. A rejected record gets no reply. A only
answers benchmark records (nonzero test_id) while no production batch is active.
A's one-per-second status message (test_id 0) shares the line, as in production. The
events files list these as station_status and they are not counted as replies.

RTT runs from just before the serial write to the read that completed the reply, on
the gateway's monotonic clock. It includes USB bridge and driver delays.

Fault runs skip 100, send 200 twice, flip a payload bit in 300 after computing the
CRC, and close the COM port before 400. After at least 250 ms the gateway reopens the
port and continues. The cable stays connected and A stays powered, so this measures
reopening the port, not unplugging the cable or restarting the board.

Definitions of on-time delivery, goodput, jitter and p95 match the other benchmarks.
The goodput window can end before the last full slot, so goodput can slightly exceed
payload size times rate.

Files
-----
runs/                          Raw events with ATR bytes, plus run metadata
measurements.csv               One row per scheduled record
runs.csv, conditions.csv       Per-run and pooled results
usb-serial-comparison.png      Charts
serial-sample-annotated.csv    Annotated serial log from 064B-50pps-fault-r1, with the
                               ATR and the SLIP bytes. Sent SLIP bytes and received
                               ones are both rebuilt from the logged ATR.
setup.json                     Board and link details

Reproduce
---------
Confirm A's MAC before using a COM port. Close the gateway server first.

python scripts/benchmark_serial.py --port COM9 --output serial-repeat
python scripts/analyze_tcp.py serial-repeat
python scripts/plot_tcp.py serial-repeat
