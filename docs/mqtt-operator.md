# MQTT operator commands and status

MQTT is a second way to operate the gateway. The web page (HTTP and WebSocket) keeps working, and
both use the same validation, states and command IDs in `Gateway/system.py`.

```mermaid
flowchart LR
  O[Operator or viewer] <-->|MQTT, login required| M[Broker]
  M <-->|MQTT| G[Gateway]
  P[Web page] -->|HTTP commands| G
  G -->|WebSocket status| P
  G <-->|USB serial| A[ESP32 A]
  G <-->|TCP| B[ESP32 B]
```

## Start it

The broker needs its own environment once:

```powershell
python -m venv .tools/mqtt-venv
.\.tools\mqtt-venv\Scripts\python.exe -m pip install -r requirements-mqtt.txt
```

`scripts/start_project.ps1` then starts the broker and the gateway together. To start them by hand,
use two terminals:

```powershell
.\.tools\mqtt-venv\Scripts\python.exe scripts/mqtt_broker.py --host GATEWAY_IP
.\.venv\Scripts\python.exe Gateway/server.py --mqtt
```

Connect the stations on the web page first. Then, in another terminal:

```powershell
.\.venv\Scripts\python.exe scripts/operator_mqtt.py watch
.\.venv\Scripts\python.exe scripts/operator_mqtt.py configure --target 10 --cycle-ms 300 --inspection-ms 200 --n 5 --k 0 --capacity 8
.\.venv\Scripts\python.exe scripts/operator_mqtt.py start
```

`pause`, `resume` and `stop` work the same way. On a separate operator PC, add
`--host GATEWAY_IP`; it asks for the password. Allow inbound TCP 18883 on the gateway PC.

Passwords are generated on first start and stored in the ignored file
`.tools/mqtt-benchmark/connection.json`. The broker checks them against Argon2 hashes.

## Show the rejections

```powershell
.\.venv\Scripts\python.exe scripts/operator_mqtt.py stop --account viewer
.\.venv\Scripts\python.exe scripts/operator_mqtt.py stop --ask-password
```

The first is a valid user without permission. For the second, type a wrong password. Both appear
under **Recent events** on the web page and in the logs.

## Accounts and topics

All topics start with `mct431/operator/`.

| Topic | Sent by | Read by | QoS | Content |
| --- | --- | --- | --- | --- |
| `command-id` | operator | gateway | 1 | `{"nonce":"..."}` asks for a new command ID |
| `command` | operator | gateway | 1 | `{"cmd_id":34,"action":"start","values":{}}` |
| `reply` | gateway | operator, viewer | 1 | One message per phase, or a rejection with its reason |
| `status` | gateway | operator, viewer | 0, retained | State, counts and fault: on change and every second |
| `gateway` | gateway | operator, viewer | 1, retained | `online`, or `offline` through the last will |
| `rejected` | broker | gateway | 1 | Refused logins, publishes and subscriptions |

`viewer` can watch but not command. Commands use QoS 1 so they are not lost. Status uses QoS 0
because a newer update replaces it within a second.

## Command rules

- `configure` needs `target`, `cycle_ms`, `inspection_ms`, `n`, `k` and `capacity` as whole numbers.
  `start`, `pause`, `resume` and `stop` take no values.
- The operator asks for an ID first. It is reserved for five seconds and must be higher than every
  earlier ID. The same number is used on the links to A and B.
- `delivery`, `acceptance` and `completion` are separate replies. Completion follows the stations'
  own confirmation and carries `result`. A PUBACK is none of these.
- QoS 1 can deliver twice. A repeated command returns the first result with `duplicate: true` and
  does not run again. The same ID with different content is rejected.
- After a fault, send `stop` to clear it, then `configure`. While `batch_waits` is true, the batch continues by itself.
- Batch commands are refused in [Benchmarking mode](operating-modes.md).
- Refused: invalid JSON, missing, extra or wrongly typed fields, more than 1024 bytes, unknown
  actions, values out of range, the wrong state, old IDs and retained commands.

## What is logged

| Refused by | Reason | Log |
| --- | --- | --- |
| Broker | Wrong login, no permission for a topic, another account's client ID, a last will on a forbidden topic | `logs/mqtt-rejections-*.jsonl` and the gateway events |
| Gateway | Malformed or invalid MQTT command | `events.jsonl`, `command_rejected`, source `mqtt` |
| Gateway | Malformed or invalid HTTP command | `events.jsonl`, `command_rejected`, source `http` |

Passwords are never logged.

## Corrections to the broker library

aMQTT 0.12.2 needed these changes, in `scripts/mqtt_security.py` and `scripts/mqtt_broker.py`:

- It replaced an existing session before checking the new client's password, so a refused login could
  disconnect the gateway. The password is now checked first.
- It did not check permissions on last-will messages, so a viewer could have sent a command by
  disconnecting. That login is now refused.
- It looped over live subscriptions, so a client joining or leaving could drop a login or a message.
- It sent stored messages to clients that had not subscribed to them.

## Limits

- Logins and commands travel unencrypted on the local network. They run between PCs, not to an ESP32;
  see [encryption.md](encryption.md).
- The HTTP page has no login. Anyone who can reach port 8000 can operate it.
- Connecting to the stations is done on the web page, not over MQTT.

[Live check, logs and annotated capture](../logs/milestone2/mqtt-operator-20261224/)
