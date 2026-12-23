MCT431 | TCP benchmark on ESP32 B
11 December 2026, Cairo time

Results
-------
All 36 runs used the Wi-Fi endpoint 192.168.1.18:9001. The earlier pilot used another
network and is outside these figures. The gateway scheduled 500 records in each run.
Every payload, rate and mode combination was repeated three times.

Normal operation
  8,848 of 9,000 unique requests returned a valid reply within one second (98.31%).
  117 arrived late. 35 sent sequences had no valid reply by the end of observation.
  0 invalid, 0 duplicate and 0 out-of-order replies were recorded.

Controlled faults
  8,468 of 8,982 unique requests returned a valid reply within one second (94.28%).
  464 arrived late. 50 sent sequences had no valid reply by the end of observation.
  0 invalid, 18 duplicate and 0 out-of-order replies were recorded.
  18 sequences were intentionally omitted and 18 were sent with a damaged payload.
  Recovery took a median of 0.289 s, ranging from 0.261 to 1.604 s.
  This includes a deliberate 0.250 s pause between closing the socket and reconnecting.

Interpretation
--------------
The lowest normal-operation p95 was 64 B at 50 messages/s (p95 97.4 ms).
The highest was 128 B at 50 messages/s (p95 846.0 ms).
These are observations from this Wi-Fi session. Network conditions varied across trials.
For example, 128 B at 50 messages/s had 500 on-time replies in its first normal run
and 444 in its second. All 56 remaining replies in that second run arrived late.
For a control application, a correct response that arrives after the deadline can
still cause a timeout. The tail of the latency distribution matters for that decision.

A missing sequence is a gap in the recorded application replies. A gap alone cannot
establish physical packet loss. The TCP capture shows retransmissions during the
first normal 16 B, 50 messages/s run. The gateway had received through sequence 464
when observation ended. See annotated frames 3270, 4430 and 5939.

Test design
-----------
The gateway sends a two-byte big-endian length and a binary application test
record (ATR). Its fields are a nonzero run ID, zero-based sequence, length,
16/64/128 payload bytes and CRC-16/CCITT-FALSE. Payload byte i equals
(sequence + i) modulo 256. B checks the payload and CRC and echoes a valid record.
The gateway matches the entire reply. Production inspection time is excluded.

Normal trials send sequences 0 through 499 once each at 10 or 50 messages/s.
Each controlled trial uses these same 500 slots and one fixed fault schedule.
  100   Skip this sequence.
  200   Send a second copy and count any repeated echo separately.
  300   Flip one bit in the first payload byte after calculating the CRC.
  400   Close the TCP session before this send, wait 250 ms, then reconnect.

The schedule produces 500 transmissions and 499 distinct transmitted sequence
numbers per controlled trial. The disconnect can leave earlier replies outstanding.
The gateway measures recovery from closing the original TCP session through the
first valid reply on the new connection. Wi-Fi stays enabled throughout.
A controlled run combines four injections. Other traffic and delays can also
affect its timings, so the figures describe the combined run.

How to read the files
---------------------
tcp-comparison.png   Four comparison plots for all six workloads.
conditions.csv       Twelve rows, each combining three repetitions.
runs.csv             One row per trial. The repeat column identifies its repetition.
measurements.csv     One row per scheduled sequence with send and receive times in ns.
runs/                Per-run settings and the raw event trace including frame bytes.
tcp-sample.pcapng    Filtered Wireshark sample of ESP32 B traffic on TCP port 9001.
tcp-sample-annotated.pcapng and packet-index.csv   The same packets with 20 notes.
The capture covers 155 seconds of the session. The event logs cover every trial.
In Wireshark, filter by frame.comment to jump to the annotated packets.

Definitions
-----------
The achieved rate uses actual transmissions and the first-to-last send interval,
including the pause. The gateway uses a monotonic clock for all intervals.
success_pct divides correct replies within 1000 ms by unique transmitted requests.
scheduled_success_pct in runs.csv uses all 500 slots, including the omission.
intact_success_pct excludes the intentionally damaged request as well.
missing_sequences includes both omissions and unanswered requests.
The receiver waits one deadline plus one send interval after the final send.
A valid response later than 1000 ms is marked late if it arrives during collection.

RTT statistics use the first valid reply per sequence, including late replies.
The p95 uses nearest rank. Standard deviation is the population value. Jitter is
the mean absolute change between consecutive measured RTTs in sequence order.
The separate on_time_p95_ms field uses only replies within the deadline.
Goodput counts each correct payload once and excludes protocol bytes. The time
window runs from the first send to the last valid reply or last unanswered
request deadline, whichever is later. The windows can end before a full final
slot elapses, so reported goodput can slightly exceed payload times target rate.

The condition table pools the observations for each workload and mode. It averages
run-level jitter and send rates and divides total valid bytes by total window time
for goodput. Recovery in the chart and conditions table is the arithmetic mean.

Reproduce on a gateway with Python and matplotlib
-------------------------------------------------
Connect to the same network as ESP32 B running the TCP benchmark firmware.
Run these commands from the extracted folder or project root. Substitute the
board's current address if it has changed. Use a fresh output folder for a new
matrix. Reusing the same folder resumes by skipping complete trials.

python scripts/benchmark_tcp.py --host 192.168.1.18 --output tcp-repeat
python scripts/analyze_tcp.py tcp-repeat
python scripts/plot_tcp.py tcp-repeat

To regenerate the CSV summaries and plots from this archive, run the last two
commands with the folder name "results" in place of "tcp-repeat".
