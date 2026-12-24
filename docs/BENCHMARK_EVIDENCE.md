# Benchmarks and packet evidence

## Results

The Milestone 1 evidence includes [six live acceptance cases](../logs/milestone1-20261118/acceptance-final/results.json), [framed USB serial logs](../logs/milestone1-20261118/), and packet captures of identified inspection requests and verdicts. Automated tests are in [tests](../tests/). The [Milestone 1 guide](MILESTONE1.md) includes setup and hardware validation commands.

| Benchmark | Runs | Results and raw data |
| --- | ---: | --- |
| **Same-session comparison**: TCP, UDP, MQTT QoS 0 and 1, Modbus TCP | 180 | [Results and raw data](../logs/milestone2/comparison-20261223/), [chart](../logs/milestone2/comparison-20261223/protocol-comparison.png), [interpretation](../logs/milestone2/comparison-20261223/README.txt) |
| TCP, current B | 36 | [Results and charts](../logs/milestone2/tcp-replacement-20261223/) |
| TCP, original B | 36 | [Full matrix](../logs/milestone2/tcp-20261211/), [replacement-board baseline](../logs/milestone2/tcp-replacement-baseline-20261222-210347Z/), [archive](../logs/milestone2/MCT431_TCP_Results_20261211.zip) |
| UDP | 36 | [Results and charts](../logs/milestone2/udp-replacement-20261222-231222/), [archive](../logs/milestone2/udp-replacement-20261222-231222-results.zip) |
| MQTT QoS 0 and 1 | 72 | [Results and charts](../logs/milestone2/mqtt-replacement-20261223-020004/), [archive](../logs/milestone2/mqtt-replacement-20261223-020004-results.zip) |
| USB serial (ESP32 A, wired) | 36 | [Results and charts](../logs/milestone2/usb-serial-20261223/), [annotated serial log](../logs/milestone2/usb-serial-20261223/serial-sample-annotated.csv) |
| Modbus TCP | 36 | [Results and charts](../logs/milestone2/modbus-replacement-20261223-152753/), [archive](../logs/milestone2/modbus-replacement-20261223-152753-results.zip) |

Each full matrix covers 16-, 64-, and 128-byte payloads, 10 and 50 messages per second, and three repeats of 500 scheduled records per workload and mode. Normal and controlled-fault runs are separate. The archives include the raw events, measurements, run summaries, plots, and reproduction instructions. Interrupted attempts are included where recorded. TCP's full matrix and the replacement-board baseline are separate datasets. The TCP matrix was repeated on the current B on 23 December 2026. Normal on-time delivery was 98.31% on the original board and 100% in the repeat, so session and board conditions can matter as much as the protocol. Use the same-session comparison below to compare protocols, not the separate matrices.

## Protocol comparison

Recorded on ESP32 B on 23 December 2026. All five protocols ran each condition back to back in rotating order.

![Reply time, on-time replies and recovery for five protocols](../logs/milestone2/comparison-20261223/protocol-comparison.png)

| Protocol | Median RTT | On time, normal | On time, faults | Late | Lost | Median recovery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| TCP | 7.4 ms | 100.00% | 100.00% | 0 | 0 | 0.28 s |
| UDP | 6.8 ms | 99.82% | 99.78% | 0 | 36 | 0.26 s |
| MQTT QoS 0 | 13.2 ms | 99.98% | 100.00% | 2 | 0 | 0.32 s |
| MQTT QoS 1 | 16.3 ms | 96.50% | 94.95% | 748 | 20 | 0.33 s |
| Modbus TCP | 10.8 ms | 97.50% | 99.83% | 236 | 4 | 0.28 s |

On-time means a correct reply within one second. It leaves out the one record per fault run that is damaged on purpose.

- **Typical speed is a protocol difference.** TCP was faster than Modbus TCP and both MQTT modes in all 36 matched conditions. TCP and UDP are level.
- **On-time percentages are not a ranking.** Most losses came from short link interruptions that hit whichever protocol was running. Of 15 interruptions longer than 0.7 s, 9 happened while the laptop's Wi-Fi adapter was switching access point; about 0.4 would match by chance. The other 6 are unexplained ([list](../logs/milestone2/comparison-20261223/wifi-interruptions.csv)). TCP met no long interruption here, but the 11 December TCP matrix has 581 late replies.
- **Protocols react differently to an interruption.** UDP loses the records sent during it. TCP-based protocols deliver them late. MQTT QoS 1 recovered slowest and returned 113 unplanned duplicates.

### Protocol for the inspection station

**The team chose to keep custom TCP between B and the gateway** (24 December 2026). The project allows Modbus TCP,
MQTT QoS 1 or custom TCP for this link.

| | Custom TCP | MQTT QoS 1 | Modbus TCP |
| --- | --- | --- | --- |
| Median reply time | 7.4 ms | 16.3 ms | 10.8 ms |
| Messages for one job | One request, one result | Publish and confirm on each side of the broker, both ways | Write the job, then read the result |
| Extra device or program | None | Broker | None |
| Knowing that a job is finished | Separate completion message | Needs our own message as well | Needs polling and our own handshake |

The choice rests on reply time and simplicity, not on the on-time percentages (see above). TCP does not detect
finished work, old data or repeated jobs by itself. Our messages add job numbers, separate delivery, acceptance and
completion, heartbeats and protection against running a job twice; see [inspection-protocol.md](inspection-protocol.md).
Between two networks, the same messages travel through an MQTT broker, because B cannot be reached directly there.

### Recommended use of each protocol

| Task | Protocol | Reason |
| --- | --- | --- |
| Production inspection | Custom TCP | Fast, ordered and without loss here. A dropped connection is detected and reopened, and no broker is needed. |
| Operator commands and status | MQTT | A broker handles accounts, topic permissions and several clients. An extra 6 to 9 ms does not matter to an operator. |
| PLC or SCADA integration | Modbus TCP | Standard registers, at the cost of a separate write and read. |
| Frequent readings that may be lost | UDP | Fast, and an old reading is not worth resending. |
| Production station A | USB serial | Wired link that does not depend on Wi-Fi. |

MQTT QoS 1 can deliver a message twice, so each command needs a unique ID and must be safe to receive again. The application must also confirm the result, because QoS 1 confirms only each hop.

The earlier MQTT matrix ran with Nagle's algorithm delaying small packets on B and the broker. Its QoS 1 delays reflect that setting, so use the same-session results instead.

## What to open in Wireshark

| Capture | Frames | Evidence |
| --- | --- | --- |
| [All five protocols, current setup](../logs/milestone2/comparison-20261223/capture/comparison-sample-annotated.pcapng) ([guide](../logs/milestone2/comparison-20261223/capture/README.txt)) | 1–3, 834–842, 1080–1081, 2083–2095, 5187–5193, 9383–9385, 12194–12200, 13954–13958 | TCP handshake and reconnect; UDP request and reply; MQTT CONNECT, CONNACK, SUBSCRIBE and SUBACK; QoS 0 and QoS 1 exchanges; a damaged record acknowledged by QoS 1 but not answered; Modbus FC16 and FC03, including a rejected record. |
| [Modbus register map](../logs/milestone2/modbus-map-20261224/modbus-map.pcapng) | 8–9, 19–22, 23–34, 44–45 | A valid record, a corrupted record whose write succeeds but whose result is rejected, the exception replies, and no old result after reconnecting. See the [register map](modbus-registers.md). |
| [Encrypted internet link](../logs/milestone2/relay-20261224/relay-annotated.pcapng) | 41–43, 1100–1162, 1296 | TLS to the broker with no readable part data, the closed link after B restarts, recovery with Stop, and the unencrypted TCP link for contrast. Only the laptop's side is visible. |
| [Encrypted direct TCP](../logs/milestone2/encrypted-tcp-20261224/encrypted-tcp-annotated.pcapng) | 4–5, 19–20, 27–29, 66–68, 84, 91 | An unencrypted command, a wrong key, a replayed session and a changed message are all refused; the batch that follows is unreadable. |
| [Wireless firmware update](../logs/milestone2/wireless-update-20261224/good-tcp-annotated.pcapng) | 15, 23–25, 3003, 3013–3037 | B reports version 1.1.0, receives an encrypted 1 MB image, checks it, restarts and reports version 1.2.0. |
| [Sleep mode after a sensor failure](../logs/milestone2/sleep-mode-20261224/sensor-tcp-annotated.pcapng) | 121–137, 154–180, 251, 275 | B announces its sleep and sends nothing for 15 s while the gateway's connection attempts get no answer. It wakes up, asks again, and stays awake after the repair. |
| [B on a phone hotspot](../logs/milestone2/two-networks-20261224/phone-hotspot/relay-annotated.pcapng) | 3–4, 49, 1147 | A direct connection that gets no answer, then the encrypted link through the internet broker. |
| [Hotspot turned off and on](../logs/milestone2/two-networks-20261224/phone-hotspot/off-and-on/outage-annotated.pcapng) | 1, 3249, 3254, 3376 | The link closes on Fault and a later Stop recovers it. |
| [Two separate networks](../logs/milestone2/two-networks-20261224/relay-annotated.pcapng) ([guide](../logs/milestone2/two-networks-20261224/README.txt)) | 53, 1069, 1077, 1118 | The encrypted link while B is on another router, the closed link after B restarts, and recovery with Stop. |
| [Mode selection from the operator page](../logs/milestone2/mode-switch-20261224/mode-switch-annotated.pcapng) | 25, 110, 144, 1225, 2268, 5395, 12456, 15532 | The production connection closes before the TCP, UDP, MQTT and Modbus tests, then reopens for the next batch. |
| [MQTT operator commands](../logs/milestone2/mqtt-operator-20261224/operator-annotated.pcapng) | 62–64, 104–121, 137–143, 267–310, 336–408 | Refused login (CONNACK 5), a viewer's Stop not forwarded, a malformed command rejected, command 34 with the same ID on MQTT and TCP, and a duplicate Start run once. |
| [MQTT before the delay fix](../logs/milestone2/comparison-20261223/capture/mqtt-before-fix-annotated.pcapng) | 820–823 | B's reply waits for the laptop's delayed TCP acknowledgment. |
| [Milestone 1 initial inspection capture](../logs/milestone1-20261118/capture/milestone1-annotated.pcapng) | 1, 11, 21 | TCP SYN, SYN-ACK, ACK. The capture includes multiple copies of each handshake packet from different capture points. |
| [Milestone 1 final inspection capture](../logs/milestone1-20261118/capture-final/milestone1-annotated.pcapng) | 101–102 | Inspection request and result for job 235, part 199. |
| [TCP benchmark](../logs/milestone2/tcp-20261211/tcp-sample-annotated.pcapng) | 2953–2961 | Session teardown, three-way handshake in 2957–2959, and the first validated request and reply after reconnecting. |
| [UDP benchmark](../logs/milestone2/udp-replacement-20261222-231222/udp-sample-annotated.pcapng) | 1778, 1780–1781 | The gateway resumes from a new UDP source port and receives a matching reply. UDP has no connection handshake. |
| [MQTT QoS 0 and 1](../logs/milestone2/mqtt-replacement-20261223-020004/mqtt-sample-annotated.pcapng) | 1–2, 990–994, 3098–3102 | QoS 0 request/reply, QoS 1 PUBLISH/PUBACK plus the separate application reply, and a corrupted record acknowledged by MQTT but rejected by the application. This export omits CONNECT/CONNACK and SUBSCRIBE/SUBACK; see the first capture above for those. |
| [Modbus TCP benchmark](../logs/milestone2/modbus-replacement-20261223-152753/modbus-sample-annotated.pcapng) | 2268–2269, 2319–2320, 6886–6890, 7474–7480 | FC16 write and FC03 result read, explicit rejection after an acknowledged corrupted write, and TCP handshake in 7474–7476 before the first checked result on the new connection. |

Use the Wireshark display filter `frame.comment` to see annotated packets. Remove it to see adjacent handshake packets. In the MQTT capture, use **Decode As → MQTT** for TCP port 18883. Each benchmark capture is a packet sample. The raw event logs cover the full matrices.

USB serial traffic does not appear in Wireshark. Its evidence is the annotated serial log above and the raw event files, which hold every ATR sent and received. USB serial is a wired link to ESP32 A, so report it separately from the Wi-Fi protocols on ESP32 B. Operator login and rejection evidence is in the [MQTT operator check](../logs/milestone2/mqtt-operator-20261224/), not in the benchmark captures.
