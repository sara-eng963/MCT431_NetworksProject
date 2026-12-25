MCT431 | Same-session comparison of five protocols on ESP32 B

23 December 2026, 18:42 to 20:16 UTC. ESP32 B (3c:8a:1f:af:c2:18) at 192.168.1.60 over
Wi-Fi, gateway laptop at 192.168.1.47. 180 runs of 500 scheduled records: 36 each for
TCP, UDP, MQTT QoS 0, MQTT QoS 1 and Modbus TCP. No run failed or was repeated.

Why it was recorded
-------------------
The earlier matrices were recorded in separate sessions, and TCP alone moved from 98.31%
to 100% on-time between two of them. Here all five protocols run each condition back to
back before the next condition starts, and their order rotates.

Results
-------
On-time means a correct reply within one second. It leaves out the one record per fault
run that is damaged on purpose, which must not be answered.

              Median RTT   On time,   On time,   Late   Lost   Median     Slowest
              (36 runs)    normal     faults                   recovery   recovery
  TCP           7.4 ms     100.00%    100.00%       0      0   0.28 s     0.30 s
  UDP           6.8 ms      99.82%     99.78%       0     36   0.26 s     0.28 s
  MQTT QoS 0   13.2 ms      99.98%    100.00%       2      0   0.32 s     0.35 s
  MQTT QoS 1   16.3 ms      96.50%     94.95%     748     20   0.33 s     1.86 s
  Modbus TCP   10.8 ms      97.50%     99.83%     236      4   0.28 s     0.32 s

Median RTT is the median of the 36 run medians. Recovery includes the planned 250 ms hold.
All 90 disconnects recovered. summary.csv has every figure, and protocol-comparison.png
shows every run.

What the results support
------------------------
1. Typical speed is a protocol difference. TCP had a lower median than Modbus TCP, MQTT
   QoS 0 and MQTT QoS 1 in all 36 matched conditions, by about 3, 6 and 8 ms. TCP and UDP
   are level: UDP was faster in 24 of 36, by under 1 ms. MQTT passes through a broker on
   the laptop, and Modbus needs a write and then a separate read of the result.

2. Most on-time losses come from short link interruptions. They were not planned and hit
   whichever protocol was running, so the on-time gaps between TCP, UDP, MQTT QoS 0 and
   Modbus are not a ranking. Modbus lost most of its on-time replies in one run (55%).
   TCP met no long interruption in this session. It is not immune: the 11 December TCP
   matrix has 581 late replies.

3. The protocols react to an interruption differently.
   - UDP lost the records sent during it but built up no backlog. It lost 36
     records: 16 in one normal run, and 20 over four fault runs.
   - TCP-based protocols keep the data and deliver it late. At 50 records per second the
     backlog took several seconds to clear in the worst Modbus run.
   - MQTT QoS 1 was hit hardest. Five of 36 runs fell below 99%, the slowest reply took
     10.4 s, and it returned 113 unplanned duplicates.

4. MQTT QoS 1 does not give end-to-end delivery. It acknowledges each hop, not the
   application reply. 20 undamaged records had no reply: 17 consecutive ones in one run,
   and three at or just after a planned disconnect. The four lost Modbus records were
   also in transit when the connection was closed.

The slowest MQTT QoS 1 runs
---------------------------
In mqtt-q1/runs/128B-10pps-normal-r3, B's reply to sequence 138 arrived 10 times, about
once per second from 13.9 to 23.0 s, while no new request was answered. One second is the
retransmission interval of B's MQTT client. The reply path was therefore working, and B
was receiving neither its acknowledgment nor new requests. When traffic resumed, B
answered the backlog within about two seconds.

In mqtt-q1/runs/128B-10pps-fault-r3, B also repeated one reply dozens of times and held
later replies behind it. The cause of that repetition was not established. The 180
runs were not captured in Wireshark, so the source of the interruptions is not proven
either. A short annotated capture of all five protocols was recorded afterwards: see capture/.

MQTT setup differs from the earlier matrix
------------------------------------------
mqtt-replacement-20261223-020004 was recorded with Nagle's algorithm active on B's MQTT
client and on the broker. It delays small packets, and the TCP and Modbus tests already
had it off. A pilot at 64 B and 10/s showed QoS 1 falling from a median of 107.5 ms to
15.0 and 17.9 ms once TCP_NODELAY was set at both ends. This comparison uses that fix.
The older MQTT data is kept, but its QoS 1 delays should not be used to compare protocols.

Limits
------
One board, one Wi-Fi network, one evening. The laptop ran both the gateway and the broker.
Three repeats per condition are enough for typical speed but not to rank rare events.
USB serial is a wired link to ESP32 A and is reported in usb-serial-20261223.

Reproduce (start scripts/mqtt_broker.py first; the first command uses the MQTT environment)
-------------------------------------------------------------------------------------------
python scripts/benchmark_comparison.py --host 192.168.1.60 --output comparison
python scripts/analyze_tcp.py comparison/tcp     (and udp, mqtt-q0, mqtt-q1, modbus-tcp)
python scripts/plot_tcp.py comparison/tcp        (likewise)
python scripts/plot_comparison.py comparison

Added 24 December: wifi-interruptions.csv lists the 15 unplanned silences longer than 0.7 s. Nine
overlap, within 3 s, a "Roam Complete" event (7003) logged by the laptop's Intel Wi-Fi driver. Shifting
the event times gives 0.4 matches on average and never more than 3. So the laptop changing access point
explains many of the interruptions, but not all of them.
