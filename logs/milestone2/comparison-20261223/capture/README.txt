MCT431 | Wireshark captures for the five-protocol comparison

comparison-sample-annotated.pcapng (comparison-sample.pcapng without the comments)
  Recorded 23 December 2026, about two and a half hours after the 180-run comparison, on
  the same board, network and firmware. One controlled-fault trial per protocol: 64 bytes,
  50 records per second, 499 replies each. The run folders here hold the matching event
  logs. These trials are not included in the comparison results.

  15,119 packets in 57 s from two adapters: Wi-Fi (laptop to ESP32 B) and loopback
  (gateway to broker, which share the laptop). An MQTT record appears on both.

    TCP          1-3 handshake, 4-5 request and reply, 626-628 damaged record,
                 834-842 disconnect, new handshake and first reply
    UDP          1080-1081 request and reply, 1680 damaged record, 1880-1881 new source port
    MQTT login   2083-2089 CONNECT, CONNACK, SUBSCRIBE, SUBACK
    MQTT QoS 0   2091-2095 one record through the broker, 3930 damaged record
    MQTT QoS 1   5187-5193 PUBLISH, PUBACK and the separate reply, 9383-9385 damaged record
                 acknowledged but not answered, 10772-10800 reconnect
    Modbus TCP   12191 connect, 12194-12200 FC16 write and FC03 read, 13954-13958 damaged
                 record rejected, 14540-14547 reconnect

mqtt-before-fix-annotated.pcapng
  MQTT at 64 bytes and 10 records per second before TCP_NODELAY was set. Packets 820-823
  show B's reply held until the laptop's delayed TCP acknowledgment arrived. Median time
  from B's PUBACK to its next QoS 1 reply: 32.2 ms here (46 pairs, 10/s) and 1.5 ms in the
  sample above (499 pairs, 50/s).

Open in Wireshark
  Filter: frame.comment
  For MQTT: right-click a packet, Decode As, TCP port 18883, MQTT.

Changes made to the captures
  The MQTT password bytes in CONNECT were overwritten with x before saving, so those
  packets can show a wrong TCP checksum. Packets were sorted by time. Traffic unrelated to
  MQTT was removed from the before-fix capture. Nothing else was altered.

Not covered
  ESP32 B's own MQTT login: it was already connected. A rejected login: that belongs to the
  operator-command demonstration. The link interruptions in the 180 runs: this sample was
  recorded later. USB serial does not appear in Wireshark.
