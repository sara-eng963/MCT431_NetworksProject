MCT431 | Modbus TCP benchmark on ESP32 B

Setup
-----
Board 192.168.1.60 port 502, Modbus unit 1.
The gateway and replacement ESP32 B used the local Wi-Fi network.
The benchmark service accepts one active TCP connection. The production
inspection service uses its separate application port.

We scheduled 36 runs of 500 records. The conditions use 16, 64, and 128 B at
a requested 10 or 50 records/s, across three normal and three fault repeats
per workload. Each submitted test record produces two Modbus transactions.
The results preserve cases with delayed or missing replies.

Results
-------
Normal
  8,360/9,000 unique records on time (92.89%). 335 late, 305 unanswered.
  Received 8,695 write acknowledgements and 8,695 result reads, with 0 explicit CRC/payload rejections.

Controlled faults
  8,459/8,982 unique records on time (94.18%). 115 late, 408 unanswered.
  Received 8,610 write acknowledgements and 8,608 result reads, with 17 explicit CRC/payload rejections.
  17/18 runs recorded a repeated application reply for sequence 200.
  Corrupted sequence 300 drew no valid reply in 18/18 runs. An explicit
  rejection read is counted separately from cases with no result read at all.
  17/18 fault trials recovered. Median 277.7 ms (range 267.4 to 374.4 ms).
  The chart averages recovery time among confirmed returns.

Interrupted attempts
--------------------
  Test 14525 (016B-50pps-fault-r1). 500 records submitted, 385 replies. timed out.
  Test 31046 (064B-50pps-fault-r1). 149 records submitted, 0 replies. timed out.
  Test 3073 (064B-50pps-normal-r1). 226 records submitted, 68 replies. Unexpected EOF from the Modbus server..
  Test 2298 (064B-50pps-normal-r1). 214 records submitted, 14 replies. Unexpected EOF from the Modbus server..
Raw interrupted attempts remain in this package alongside the scheduled matrix.

Register map (zero-based PDU addresses)
--------------------------------------
Offset 0      FC16 Write Multiple Holding Registers, 13/37/69 registers.
              The request holds one ATR. Each 16-bit word is big-endian.
Offset 100    FC03 result status. 0 is empty, 1 means CRC and payload validated,
              and 2 means rejection. A new TCP connection starts at status 0.
Offsets 101–169
              FC03 result ATR. They are cleared on each write and contain
              the validated ATR only when status is 1. For 16/64/128-byte
              payloads the gateway reads 14/38/70 words, including status.

The ATR has a two-byte test ID, a four-byte sequence, a two-byte payload
length, the deterministic payload and a two-byte CRC-16/CCITT-FALSE.
The gateway submits FC16 and FC03 consecutively, with a distinct Modbus
transaction identifier for each request. The ESP32 handles them in order on
the same socket. The gateway correlates both transactions, verifies the
application status and matches the returned test ID, sequence, payload and CRC.
PyModbus 3.14.0 independently verified the live register exchange for all
three payload sizes and confirmed that a corrupted ATR yields status 2.
The annotated Wireshark capture shows the FC16 acknowledgement and subsequent
FC03 rejection as distinct responses.

Measurements
------------
RTT is measured on the gateway from just before the FC16 send to the matching
validated FC03 response. The transfer window includes delivery delays and
application validation. The reported send rate is the rate of submitted test
records. Each record carries a write and read, so there are two Modbus requests
per submit. A repeated valid application record is counted once for goodput.
On-time delivery is a valid result within one second per unique transmitted
record. Late correct reads still enter the RTT and goodput calculations.

The fault sequence omits record 100, repeats 200, flips a payload bit in 300
after generating its CRC, and closes the TCP connection before sending 400.
The gateway waits at least 250 ms, opens a new TCP connection, and resumes
from 400. Recovery runs from the disconnect marker to the first verified
result read after reconnection. The calculation leaves a blank for a trial
whose first valid reply is unobserved during collection.

Packet evidence and reproducibility
-----------------------------------
runs/ holds raw events and trial metadata. measurements.csv has one row per
scheduled record. runs.csv and conditions.csv are the repeat and workload
summaries. modbus-tcp-comparison.png charts the results.
modbus-sample-annotated.pcapng adds 13 notes to a filtered packet sample.
packet-index.csv lists those notes. The original sampled packet bytes are preserved.

On the same network as the board with the Modbus benchmark firmware, run:
python scripts/benchmark_modbus.py --host 192.168.1.60 --output results-fresh
python scripts/analyze_tcp.py results-fresh
python scripts/plot_tcp.py results-fresh

The final two commands regenerate the CSVs and chart from the included raw
events if the folder argument is "results". Plotting requires matplotlib.
