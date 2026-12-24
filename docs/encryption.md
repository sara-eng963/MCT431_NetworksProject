# Encryption between ESP32 B and the gateway

Inspection messages are encrypted with AES-256-GCM on both links: direct TCP (port 9000) and the
[internet link](two-networks.md). The page shows **Link to B: encrypted (AES-256-GCM)** when connected.

## What is and is not encrypted

| Link | Encrypted |
| --- | --- |
| B to gateway, direct TCP | Yes, AES-256-GCM |
| B to gateway, through the internet | Yes, AES-256-GCM inside TLS |
| A to gateway | No. It is a USB cable, not a network |
| Benchmark ports (TCP 9001, UDP 9002, Modbus 502, MQTT 18883) | No. They carry only test records, and encryption would change what is measured |
| Operator page and local MQTT commands | No. They run between PCs, not to an ESP32. MQTT commands need a login |

## Setup

`scripts/setup_relay.py` gives B its secret key over USB; see [two-networks.md](two-networks.md). The
gateway reads the same key from the ignored file `.tools/cloud-broker.json`.

- With a key, B accepts only encrypted TCP sessions, and the gateway never falls back to plain TCP.
- Without a key on both sides, they use plain TCP as in Milestone 1, and the page says **NOT encrypted**.
- B's flash is not encrypted, so someone holding the board could read the key.

## Messages

The shared key is 32 random bytes. HMAC is HMAC-SHA256. On TCP each message follows its 2-byte length.

| Message | Bytes |
| --- | --- |
| Open (gateway to B) | `1`, gateway nonce (16), first 16 bytes of HMAC(key, "mct431-open" + gateway nonce) |
| Accept (B to gateway) | `2`, gateway nonce (16), B nonce (16), first 16 bytes of HMAC(key, "mct431-accept" + both nonces) |
| Data (both ways) | `3`, session ID (8), counter (8, big-endian), AES-256-GCM ciphertext, tag (16) |

- The session ID is the first 8 bytes of B's nonce. Each direction has its own key for each session:
  HMAC(key, "mct431-to-b" or "mct431-from-b" + both nonces).
- The GCM nonce is four zero bytes and the counter. The 17 bytes before the ciphertext are
  authenticated too.
- The counter must increase, so repeated and old messages are refused. B's nonce is new for every
  session, so a recording of a whole earlier session does not work either.
- B replaces a session only after a valid Data message with the new keys. Replaying an old Open does
  not disturb a running batch.
- The first Data message holds one zero byte, which B ignores. An empty Data message ends the session.
- On TCP a message that fails its check ends the connection. On the internet link it is ignored, because
  others with the broker login could send messages there.
- B closes a TCP connection after 5 s without a valid message, so a stranger cannot keep it busy.

The inspection messages inside are described in [inspection-protocol.md](inspection-protocol.md).

## Results on the real boards

Evidence is in `logs/milestone2/encrypted-tcp-20261224/`. All 9 checks passed.

| Check | Result |
| --- | --- |
| 20-part batch over encrypted TCP | All verdicts correct |
| Search the capture for every inspection message | None readable. The same search finds all 39 in an older unencrypted capture |
| Unencrypted command | No answer, connection closed |
| Wrong key | No answer, connection closed |
| Recorded session sent again | No command accepted |
| One bit changed on the way | Connection closed |
| Silent stranger | Disconnected after 5 s |
| Time until B confirms a job (median of 20) | 9.4 ms, and 15.8 ms in a repeat run. Unencrypted was about 10 ms (12 jobs) |

```powershell
.\.venv\Scripts\python.exe scripts/validate_encryption.py --serial COM9 --inspector B_IP --output logs/encryption-check --log-dir GATEWAY_LOG_DIR
```
