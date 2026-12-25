MCT431 | Encrypted internet link to ESP32 B: live check on both stations

24 December 2026, 01:59 local time. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (3c:8a:1f:af:c2:18,
COM3 for restarts only). Broker: EMQX Serverless in Germany. scripts/validate_relay.py: 11 of 11 passed.

LIMIT: both stations were on the same Wi-Fi network. Their messages went through the internet broker,
but this does not prove operation across two isolated networks. That test needs two hotspots.

results.json               each check
relay-batch.png            the operator page after the 20-part batch
relay-annotated.pcapng     9 labelled packets (relay.pcapng has no comments)
gateway/                   events, batches and every decrypted inspection message
gateway-loss.json          B ended the session 4.8 s after the gateway vanished during an inspection,
                           did not finish that job, and worked again after reconnecting
gateway_loss.py            the script for that check
older-features/            mode switch and all six benchmarks on B's new firmware: 15 of 15 passed
first-attempt/             01:57 run, 7 of 11 passed; kept on purpose

Notes
-----
1. The capture was taken on the laptop. It shows the laptop's side of the link, not B's.
2. Two of the TLS connections belong to the test, which acts as an eavesdropper with the broker login.
3. The broker's address is visible in the TLS Client Hello. Logins, topics and messages are not.
4. First attempt: Stop could not recover while B was restarting, and A kept producing. Stop now halts
   A first and can be pressed again. The fourth failure was a wrong check: it also searched B's
   unencrypted connection to the local benchmark broker. That login is masked in the capture.
