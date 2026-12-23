# Benchmarks and packet evidence

## Results

The Milestone 1 evidence includes [six live acceptance cases](../logs/milestone1-20261118/acceptance-final/results.json), [framed USB serial logs](../logs/milestone1-20261118/), and packet captures of identified inspection requests and verdicts. Automated tests are in [tests](../tests/). The [Milestone 1 guide](MILESTONE1.md) includes setup and hardware validation commands.

| Benchmark | Runs | Results and raw data |
| --- | ---: | --- |
| TCP | 36 | [Full matrix](../logs/milestone2/tcp-20261211/), [replacement-board baseline](../logs/milestone2/tcp-replacement-baseline-20261222-210347Z/), [archive](../logs/milestone2/MCT431_TCP_Results_20261211.zip) |
| UDP | 36 | [Results and charts](../logs/milestone2/udp-replacement-20261222-231222/), [archive](../logs/milestone2/udp-replacement-20261222-231222-results.zip) |
| MQTT QoS 0 and 1 | 72 | [Results and charts](../logs/milestone2/mqtt-replacement-20261223-020004/), [archive](../logs/milestone2/mqtt-replacement-20261223-020004-results.zip) |
| Modbus TCP | 36 | [Results and charts](../logs/milestone2/modbus-replacement-20261223-152753/), [archive](../logs/milestone2/modbus-replacement-20261223-152753-results.zip) |

Each full matrix covers 16-, 64-, and 128-byte payloads, 10 and 50 messages per second, and three repeats of 500 scheduled records per workload and mode. Normal and controlled-fault runs are separate. The archives include the raw events, measurements, run summaries, plots, and reproduction instructions. Interrupted attempts are included where recorded. TCP's full matrix and the replacement-board baseline are separate datasets.

## What to open in Wireshark

| Capture | Frames | Evidence |
| --- | --- | --- |
| [Milestone 1 initial inspection capture](../logs/milestone1-20261118/capture/milestone1-annotated.pcapng) | 1, 11, 21 | TCP SYN, SYN-ACK, ACK. The capture includes multiple copies of each handshake packet from different capture points. |
| [Milestone 1 final inspection capture](../logs/milestone1-20261118/capture-final/milestone1-annotated.pcapng) | 101–102 | Inspection request and result for job 235, part 199. |
| [TCP benchmark](../logs/milestone2/tcp-20261211/tcp-sample-annotated.pcapng) | 2953–2961 | Session teardown, three-way handshake in 2957–2959, and the first validated request and reply after reconnecting. |
| [UDP benchmark](../logs/milestone2/udp-replacement-20261222-231222/udp-sample-annotated.pcapng) | 1778, 1780–1781 | The gateway resumes from a new UDP source port and receives a matching reply. UDP has no connection handshake. |
| [MQTT QoS 0 and 1](../logs/milestone2/mqtt-replacement-20261223-020004/mqtt-sample-annotated.pcapng) | 1–2, 990–994, 3098–3102 | QoS 0 request/reply, QoS 1 PUBLISH/PUBACK plus the separate application reply, and a corrupted record acknowledged by MQTT but rejected by the application. This export omits CONNECT/CONNACK and SUBSCRIBE/SUBACK evidence. |
| [Modbus TCP benchmark](../logs/milestone2/modbus-replacement-20261223-152753/modbus-sample-annotated.pcapng) | 2268–2269, 2319–2320, 6886–6890, 7474–7480 | FC16 write and FC03 result read, explicit rejection after an acknowledged corrupted write, and TCP handshake in 7474–7476 before the first checked result on the new connection. |

Use the Wireshark display filter `frame.comment` to see annotated packets. Remove it to see adjacent handshake packets. In the MQTT capture, use **Decode As → MQTT** for TCP port 18883. Each benchmark capture is a packet sample. The raw event logs cover the full matrices.

The Milestone 2 USB serial benchmark has yet to run. The existing serial logs are evidence of Milestone 1 production framing. The MQTT benchmark captures do not establish operator command authentication and rejection, which require their own demonstration and logs.
