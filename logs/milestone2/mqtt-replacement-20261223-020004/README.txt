MCT431 | MQTT QoS 0 and QoS 1 benchmark

Setup
-----
ESP32 B 192.168.1.60, gateway broker 192.168.1.47:18883.
MQTT 3.1.1 with aMQTT 0.12.2 on the gateway, Eclipse Paho for the sender, and
ESP-MQTT on the board. The board and laptop shared one Wi-Fi network.
The benchmark uses topic-specific authentication and plain MQTT on this lab link.

There are 72 trials with 500 scheduled records each, 36 per QoS. Each payload
(16, 64 or 128 bytes) and target send rate (10 or 50 messages/s) has three
normal and three controlled-fault runs per QoS. The order of the two QoS runs
alternates between successive workloads. The full raw data, including timing
variations and missed replies, is retained.

Results
-------
QoS 0
  Normal     8,790/9,000 valid on-time replies (97.67%). 173 late and 37 unanswered.
  Faults     7,996/8,982 valid on-time replies (89.02%). 229 late and 757 unanswered.
  Recovery   16/18 recovered. Median 410.8 ms (range 373.5 to 514.2 ms).
  Evidence   18/18 duplicated sequences received repeated replies.
             18/18 corrupted records drew no matching echo.
             0 duplicate replies in normal runs, 18 in fault runs.
             319 stale replies from prior runs and 0 invalid received records.

QoS 1
  Normal     7,817/9,000 valid on-time replies (86.86%). 696 late and 487 unanswered.
  Faults     7,850/8,982 valid on-time replies (87.40%). 575 late and 557 unanswered.
  Recovery   17/18 recovered. Median 474.7 ms (range 415.7 to 2268.0 ms).
  Evidence   17/18 duplicated sequences received repeated replies.
             18/18 corrupted records drew no matching echo.
             33 duplicate replies in normal runs, 107 in fault runs.
             85 stale replies from prior runs and 0 invalid received records.

Interrupted attempts
--------------------
The runner preserves retry attempts in qos0/interrupted or qos1/interrupted.
They are available alongside the 72 scheduled repeat results.
  QoS 0 test 34184, normal, 16 B at 50/s. 500 publishes, 0 reply frames. No replies recorded.
  QoS 1 test 60360, fault, 16 B at 10/s. 500 publishes, 74 reply frames. Unexpected broker disconnect: Unspecified error..
  The 10-message/s trial had an unplanned 63.741 s publish gap between sequences 282 and 283. The achieved rate was 4.884 messages/s. It was retained here and repeated for the scheduled matrix.

The intentional omission was logged in all 18 fault trials of each QoS level.
Each plotted recovery mean uses only trials with an observed post-reconnect
reply. The recovery count above includes the full set of 18 attempts.

Traffic and timing
------------------
An MQTT PUBLISH carries one ATR with a two-byte test ID, four-byte sequence,
two-byte payload length, payload and two-byte CRC-16/CCITT-FALSE. Payload byte
i is (sequence + i) modulo 256. The board validates CRC and payload before
publishing the matching record on the reply topic. Request and reply use the
same QoS. The sender's MQTT session is clean. The benchmark does not set
retained messages. The consumer validates the entire reply.

The gateway records RTT from just before submitting a PUBLISH to its MQTT
client until the callback for the first matching valid application reply.
This includes time queued inside the MQTT client. The achieved send rate in the
CSV is the gateway's application publish rate, including the fault pause.
MQTT PUBACK is transport evidence. The annotated capture includes an invalid-CRC
record that receives a PUBACK and draws no application echo.

The fault schedule omits sequence 100, publishes sequence 200 twice, changes
the first payload byte of 300 after computing CRC and disconnects the gateway
MQTT client before sequence 400. The gateway holds for at least 250 ms, then
opens a new MQTT session, subscribes again and sends sequences 400 through 499.
The board remains powered. Recovery spans the disconnect marker, the hold,
reconnecting, SUBACK and the first matching reply. If no matching reply arrives
by the end of the observation window, recovery remains blank and recovered is 0.
Correct replies from earlier trial IDs are tracked separately as stale.

Delivery success is the fraction of unique transmitted sequences that get a
matching reply within one second. Fault trials transmit 499 unique sequences
plus a duplicate and include the intentionally corrupted request. Goodput
counts each valid, unique payload once, including correct late replies, using
the same transfer-window definition as TCP and UDP. RTT uses the gateway's
monotonic clock, p95 uses nearest rank, and jitter measures the mean absolute
change between adjacent sampled RTTs in sequence order.

Files
-----
qos0/ and qos1/ hold raw events, settings, per-request CSV, per-trial CSV,
pooled condition CSV, and separate figures.
qos-comparison.csv and qos-comparison.png pair workloads for both QoS modes.
mqtt-sample.pcapng is a filtered board-to-broker packet sample.
mqtt-sample-annotated.pcapng and packet-index.csv provide 14 comments.
The capture exports PUBLISH and PUBACK traffic. It excludes CONNECT packets and
benchmark passwords. Its annotations retain the selected packet bytes.
summary.json contains delivery, failure, duplicate and recovery totals per QoS.

Reproduction
------------
The supplied source works with the project's ESP32 MQTT benchmark firmware.
Install requirements-mqtt.txt in a dedicated Python environment for the broker
and sender. Use the provision command to send the local broker profile to B.

python scripts/mqtt_broker.py --host 192.168.1.47 --port 18883
python scripts/mqtt_smoke.py --provision COM3
python scripts/mqtt_smoke.py
python scripts/benchmark_mqtt.py --output results-fresh

Run these commands with matplotlib installed to regenerate the saved analysis.

python scripts/analyze_tcp.py results/qos0
python scripts/analyze_tcp.py results/qos1
python scripts/plot_tcp.py results/qos0
python scripts/plot_tcp.py results/qos1
python scripts/compare_mqtt.py results
