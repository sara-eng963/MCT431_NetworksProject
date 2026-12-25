MCT431 | MQTT operator commands: live check on both stations

23 December 2026, 23:36 local time. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (192.168.1.60),
gateway, broker and operator clients on the laptop (192.168.1.47). 17 of 17 checks passed.

results.json, results.csv    each check with the gateway's replies
broker-rejections.jsonl      logins and publishes refused by the broker
gateway/events.jsonl         accepted, rejected and duplicate commands, with their source
gateway/batch-*.csv          every part of both batches
gateway/serial-*, tcp-*      frames exchanged with A and B
operator-annotated.pcapng    29 labelled packets (operator.pcapng has no comments)

What it shows
-------------
Refused by the broker   wrong password, unknown account, no login, a viewer using the
                        gateway's client ID, and a viewer publishing Stop
Refused by the gateway  invalid JSON, a missing ID, text instead of a number, and Start before
                        Configure
Batch over MQTT         Configure, Start, Pause and Resume; 8 parts completed, and every verdict
                        from B matched the rule (part_id + 1) mod 4 == 0 -> FAIL
Duplicate               the same Start sent twice ran once
Same ID everywhere      command 34 is cmd_id 34 in MQTT (frame 267) and 00000022 hex in the TCP
                        message to B (frame 301)

Wireshark: filter frame.comment. For MQTT, Decode As, TCP port 18883, MQTT.
MQTT passwords were overwritten with x before saving, so CONNECT packets may show a wrong
checksum. Nothing else in the packets was changed.

The gateway kept running after the recorded run, so its logs continue. Later entries are not part of
the 17 checks: commands typed by hand at 23:37 and 00:21, and a Fault at 00:12 when B's status
stopped for 3.5 seconds. The 00:21 Configure and Start were refused because of that Fault.

Earlier attempts, kept
----------------------
first-attempt    The viewer could not log in. aMQTT looped over its live subscription list while
                 another client changed it, and dropped the connection. Fixed in mqtt_broker.py.
second-attempt   14 of 17. The gateway answered correctly, but the checking script compared three
                 answers with the wrong command. The script was fixed; the gateway was not changed.

Reproduce
---------
.tools\mqtt-venv\Scripts\python.exe scripts\mqtt_broker.py --host GATEWAY_IP
.venv\Scripts\python.exe Gateway\server.py --mqtt
.venv\Scripts\python.exe scripts\validate_mqtt_operator.py --serial COM_A --inspector B_IP
    --output FOLDER --interface Wi-Fi --interface \Device\NPF_Loopback
