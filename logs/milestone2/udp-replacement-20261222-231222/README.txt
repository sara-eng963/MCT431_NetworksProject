MCT431 | UDP benchmark on the replacement ESP32 B

First run started 2026-12-22 21:12:22 UTC.
The gateway sent records to 192.168.1.60:9002 over the local Wi-Fi network.

Results
-------
All 36 trials used the replacement ESP32. The matrix covered 16, 64 and 128 byte
payloads at 10 and 50 messages per second. Each combination had three normal and
three controlled-fault repeats, with 500 scheduled sequences per repeat.

Normal operation
  8,886 of 9,000 unique requests returned a correct reply within one second (98.73%).
  51 arrived late. 63 sent sequences had no valid reply during collection.
  0 duplicate replies, 0 out of order and 0 invalid received records.

Controlled faults
  8,957 of 8,982 unique requests returned a correct reply within one second (99.72%).
  0 arrived late. 25 sent sequences had no valid reply during collection.
  18 duplicate replies, 0 out of order and 0 invalid received records.
  Sequence 100 was omitted in 18/18 trials. A repeated echo for 200 was
  observed in 18/18. The deliberately corrupted request 300 drew no echo in
  18/18. Sequence 400 received a valid reply in 17/18.
  18/18 trials had a valid reply after the socket reopened.
  Median recovery was 258.8 ms
  (range 254.6 to 537.6 ms).

Interpretation
--------------
Normal operation had pooled p95 RTTs of 23.79 to
339.86 ms across the six workloads. Achieved send rates
are listed for each trial in runs.csv.
At the shared replacement-board workload of 64 bytes and 50 messages/s,
the UDP p95 was 339.86 ms, compared with
13.69 ms for the earlier short TCP baseline.
Each value pools three normal runs. The on-time UDP counts across the
three repeats were 500/500, 500/500, 428/500. The TCP and UDP runs happened at
different times, so this comparison describes the observed workload during
this session.

Sender and receiver
-------------------
Each UDP datagram carries one ATR. The ATR contains a two-byte test ID, a
four-byte zero-based sequence, a two-byte payload length, payload bytes and a
two-byte CRC-16/CCITT-FALSE. The predictable byte at index i equals (sequence+i)
modulo 256. B echoes the complete record after validating length, payload and
CRC. The datagram boundary supplies framing, so UDP carries the bare ATR.
Timing excludes the production inspection delay.

The fault schedule skips sequence 100, sends 200 twice, flips a payload bit
in 300 after calculating CRC, and closes the socket before sequence 400.
The gateway waits at least 250 ms from the start of the closure, opens a new
socket, and sends sequences 400 through 499. The Wi-Fi link stays up. Recovery
spans the start of the closure through the first matching valid reply after
reopening. A successful UDP socket open is a local operation. The gateway
records missing datagrams without retrying them.

Metrics
-------
The gateway measures RTT using a single monotonic clock. Statistics use the
first valid reply for each sequence, including valid replies later than one
second. P95 uses the nearest rank. Jitter is the mean absolute difference
between successive valid RTTs in sequence order. The condition table averages
jitter and achieved send rates across repeats and pools the RTT samples.

The on-time percentage divides correct replies within one second by unique
requests actually transmitted. Controlled trials transmit 499 distinct sequence
numbers plus one duplicate, including the corrupted send. The intact-request
percentage excludes the corrupted request. Missing sequences include omissions
and sent sequences with no recorded valid reply. Goodput counts only correct,
unique payload bytes, including late valid replies. Its transfer window ends at
the last correct reply or the latest unanswered-record deadline, whichever is
later. The fault pause counts in achieved rate and recovery.

Files
-----
conditions.csv      Pooled results per workload and mode
runs.csv            Per-trial results
measurements.csv    One row per scheduled sequence
runs/               Raw event CSVs and run metadata, including ATR bytes
udp-comparison.png  Charts for delivery, RTT, goodput and recovery
udp-sample.pcapng   A filtered Wireshark packet sample
udp-sample-annotated.pcapng and packet-index.csv
                    The same packets with 14 verified comments

Reproduce on a gateway with Python and matplotlib
-------------------------------------------------
Use the ESP32 B firmware with the UDP benchmark service enabled on port 9002.
Run these commands from the archive root or project root and substitute the
current board address if it has changed. A fresh output folder starts a new
matrix. Reusing a folder skips complete runs with the same endpoint and transport.

python scripts/benchmark_tcp.py --transport udp --host 192.168.1.60 --output udp-repeat
python scripts/analyze_tcp.py udp-repeat
python scripts/plot_tcp.py udp-repeat

Use "results" in place of "udp-repeat" for the final two commands to regenerate
the archive's CSVs and chart from the recorded events.
