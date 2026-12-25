MCT431 | TCP benchmark on the replacement ESP32 B

First run started 2026-12-23 15:50:49 UTC. Endpoint 192.168.1.60:9001 over Wi-Fi.
This repeats the full TCP matrix on the board used for the UDP, MQTT and Modbus runs.
The earlier matrix (tcp-20261211) used the original B and is kept unchanged.

Results
-------
36 runs of 500 scheduled records. No run was interrupted or repeated.

Normal operation
  9,000 of 9,000 unique requests returned a correct reply within one second (100%).
  0 late, 0 missing, 0 invalid, 0 duplicate, 0 out of order.

Controlled faults
  8,963 of 8,982 unique requests returned a correct reply within one second (99.79%).
  0 late, 0 invalid, 0 out of order, 18 duplicate replies (sequence 200, as planned).
  19 had no reply: the 18 deliberately damaged records (sequence 300), and one
  sequence 399, the last record sent before the connection was closed.
  18/18 runs recovered. Median 278.2 ms (range 264.9 to 371.4 ms), including the
  250 ms hold.

Compared with the earlier TCP matrix
------------------------------------
                       tcp-20261211 (original B)    this folder (replacement B)
  Normal, on time      98.31%                       100%
  Faults, on time      94.28%                       99.79%
  Late replies         581                          0
  Median recovery      289.0 ms                     278.2 ms

The protocol, benchmark client and workloads are the same. The board and the Wi-Fi
session both changed, so the improvement cannot be assigned to either one alone. It
does show that conditions between sessions can move the results by several percentage
points. That is as large as many of the differences between protocols. UDP, MQTT and
Modbus were also recorded in separate sessions, so their gaps to this TCP result
should not be read as protocol effects without a same-session repeat.

Method, metrics and file layout match tcp-20261211/README.txt. The annotated packet
capture is in that folder. No new capture was recorded for this repeat.

python scripts/benchmark_tcp.py --host 192.168.1.60 --output tcp-repeat
python scripts/analyze_tcp.py tcp-repeat
python scripts/plot_tcp.py tcp-repeat
