# Two isolated networks

Status: **working and tested**, with the laptop on the house Wi-Fi and B on a phone hotspot.

## The problem

A direct connection uses ESP32 B's address, such as 192.168.1.60. That address exists only inside B's
own network. A phone hotspot also blocks connections coming in from the internet, so a gateway on
another hotspot cannot reach B, and B cannot reach the gateway.

## The solution

Both sides connect outward to a broker on the internet. Hotspots allow outgoing connections.

```mermaid
flowchart LR
  subgraph HA[Hotspot A]
    B[ESP32 B]
  end
  subgraph HB[Hotspot B]
    G[Gateway laptop]
    A[ESP32 A] -->|USB serial| G
  end
  B <-->|MQTT over TLS, port 8883| R[(Internet broker)]
  G <-->|MQTT over TLS, port 8883| R
```

The operator chooses the connection under **Inspection B · connection**. Custom TCP stays the
production link when both are on one network, because it is faster. B serves one gateway at a time.
If B is in use over one link, the other link gets no answer.

The inspection messages are the same on both links: command and job IDs, delivery, acceptance,
completion, heartbeats and duplicate protection. See [inspection-protocol.md](inspection-protocol.md).

## Setup

1. Create a free EMQX Serverless deployment and two logins, `cloud-gateway` and `esp32-b`. Keep its
   Spend Limit at 0. The free quota is 1 million session minutes a month; two clients connected all
   month use about 90,000.
2. Save and test the logins. Use strong passwords.

   ```powershell
   .\.venv\Scripts\python.exe scripts/setup_cloud_broker.py
   ```

3. Connect B by USB, confirm its port by its MAC, and send it its login and key. Repeat this step
   whenever the `esp32-b` password changes. Add `--new-key` to replace the key.

   ```powershell
   .\.venv\Scripts\python.exe scripts/setup_relay.py --port COM3
   ```

The logins and key stay in the ignored file `.tools/cloud-broker.json` and in B's flash. B's flash is
not encrypted, so someone holding the board could read them.

## Encryption

TLS protects each connection to the broker, and both sides check the broker's certificate. B has no
clock, so it does not check the certificate's dates. The messages inside are also encrypted between B
and the gateway, so the broker cannot read or change them. See [encryption.md](encryption.md).

Topics: `mct431/link/<random name>/to-b` and `.../from-b`, QoS 1, not retained.

## Losing the link

| Event | Result |
| --- | --- |
| No status from B for about 3 s | The gateway goes to Fault and pauses A. The batch continues when B is back |
| No valid message from the gateway for 5 s, or B loses the broker | B ends the session, stops active work and goes to Fault |
| Stop / abort | Stops A first, then opens a new session with B. If B does not answer within 10 s, Stop is refused and can be pressed again |

B needs about 12 to 18 s to return after a restart. Once, it took over a minute and could not be reached
on either link; poor Wi-Fi reception is suspected but not proven. While B waits for a gateway it prints
its signal strength (`rssi`), free memory and broker connection over USB every 10 s.

## Results

The checks ran with both stations on one Wi-Fi network (`logs/milestone2/relay-20261224/`), with the
laptop and B on two different routers, and with B on a phone hotspot
(`logs/milestone2/two-networks-20261224/`; its README explains each run). The broker is in Germany.

These runs were made before batches could [continue by themselves](sleep-mode.md#how-a-batch-continues), so they
ended with Stop. In a later run with B on another network, B restarted during a batch of 50. The batch continued by
itself 14 s after the fault and all 50 parts were correct (`logs/milestone2/two-networks-continue-20261224/`).

Through the internet, B needs about 0.24 s more for each part than the inspection time. If A is faster than that for
long enough, the queue fills and the batch ends with a fault.

| Check | Result |
| --- | --- |
| Direct connection between the two networks | Fails, as expected |
| 20-part batch through the internet | All verdicts correct |
| Recorded messages replayed during the batch | Ignored |
| A gateway with the wrong key | No answer from B |
| Messages seen by someone with the broker login | Encrypted |
| B's hotspot turned off during a batch, then on | Fault, no more parts, then recovery with Stop and a new batch |
| Laptop's network lost during a batch | Fault, no more parts, then recovery with Stop |
| B restarted during a batch | Fault, then recovery with Stop and a new batch |
| Laptop vanishes during an inspection | B ends the session after 4.8 s, does not finish the job, and works after reconnecting |
| Time until B confirms a job (median) | Direct TCP about 10 ms; internet link 138 ms on one network, 222 ms across two routers and 230 ms with B on the hotspot |

Repeat with the gateway running:

```powershell
.\.venv\Scripts\python.exe scripts/validate_relay.py --serial COM9 --board-port COM3 --output logs/relay-check --log-dir GATEWAY_LOG_DIR
```

The first try on a phone hotspot failed: B did not answer until it was restarted. A weak signal is
suspected. Keep the phone close to B.

To repeat the hotspot check, turn off automatic connection to B's network on the laptop first. The script
says when to switch the hotspot, and checks that the right side dropped.

```powershell
.\.venv\Scripts\python.exe scripts/validate_outage.py --serial COM9 --board-port COM3 --output logs/outage-check
```
