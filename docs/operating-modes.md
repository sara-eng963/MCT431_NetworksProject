# Production and Benchmarking modes

The operator chooses the mode at the top of the web page.

```mermaid
stateDiagram-v2
  [*] --> Production
  Production --> Benchmarking: no batch running, no active fault
  Benchmarking --> Production: no test running
  state Production {
    [*] --> Idle
    Idle --> Running: Start
    Running --> Paused: Pause
    Paused --> Running: Resume
    Running --> Idle: completed or Stop
    Paused --> Idle: Stop
    Running --> Fault
    Paused --> Fault
    Idle --> Fault: station lost
    Fault --> Idle: Stop
  }
  state Benchmarking {
    [*] --> Ready
    Ready --> Testing: Run test
    Testing --> Ready: finished or Stop test
  }
```

## Run a benchmark

1. Finish or stop the batch, then select **Benchmarking**.
2. Check A's USB port and B's IP address.
3. Choose a protocol, payload and rate. Tick **Add faults** for the controlled fault test.
4. Press **Run test**. One test takes about 12 seconds at 50 messages/s and 52 at 10 messages/s.
   **All six** runs every protocol, one after another.
5. Select **Production** and press **Connect stations** to go back.

The MQTT tests also need the broker; see [mqtt-operator.md](mqtt-operator.md).

## Keeping the modes apart

- Changing to Benchmarking closes both station links, which also frees A's USB port.
- Configure, Start and the other batch commands are refused in Benchmarking mode, over HTTP and MQTT.
- The mode cannot change during a batch or a test.
- ESP32 A also ignores test records while a batch is running.
- Each test runs in its own process, `scripts/benchmark_run.py`, so the web page does not affect the
  timing. It uses the same test code and calculations as the 180-run comparison.

## Results

The page shows messages on time (within 1 second), late, lost, median and 95th-percentile round trip,
and recovery time. In a fault test 498 messages count: message 100 is never sent and 300 is corrupted
on purpose. The gateway's log folder keeps, under `benchmark/`, one folder per test:

| File | Content |
| --- | --- |
| `run.json` | Settings, test ID and start time |
| `events.csv` | Every record sent and received, with its bytes |
| `measurements.csv` | One row per message |
| `summary.json` | All calculated figures |

One test is a quick check. Compare protocols with the [180-run comparison](BENCHMARK_EVIDENCE.md).

## HTTP interface

| Request | Body |
| --- | --- |
| `POST /api/mode` | `{"mode":"benchmark"}` or `{"mode":"production"}` |
| `POST /api/benchmark/start` | `{"protocol":"tcp","payload_bytes":64,"rate":50,"faults":false,"serial_port":"COM9","host":"B_IP"}` |
| `POST /api/benchmark/stop` | none |

`protocol` is `usb-serial`, `tcp`, `udp`, `mqtt-q0`, `mqtt-q1`, `modbus-tcp` or `all`.

[Live check, screenshots and annotated capture](../logs/milestone2/mode-switch-20261224/)
