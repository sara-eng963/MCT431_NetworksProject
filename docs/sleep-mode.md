# Sleep mode of ESP32 B

B goes into deep sleep when it cannot do useful work. Its radio and processor are then off, so it uses little
power and sends nothing on the network. It wakes up by timer and continues when the problem is gone.

| Reason | When B sleeps | How long | How it comes back |
| --- | --- | --- | --- |
| Inactivity | No batch is open and nothing was asked for 5 minutes (can be changed) | 30 s | After each sleep, B waits for the gateway: 10 s, or 5 s if it has no secret key. Applying settings or a benchmark keeps it awake |
| Sensor failure | At once. A running batch stops with a fault and waits | 15 s | After each sleep, B asks the gateway whether the sensor works again |
| Network drop | No Wi-Fi for 20 s | 10, 20, then 30 s | After each sleep, B looks for its network for up to 20 s |

B has no real sensor in this project, so **the sensor failure is simulated** with a checkbox on the operator
page. Everything after that is real: B gets the message, stops, sleeps and recovers.

## Use it on the operator page

The section **Sleep mode of B** has the time without work before B sleeps (30 s for a demonstration, 2, 5 or
15 minutes, or never) and the checkbox **Simulate a sensor failure on B**. It also shows whether B sleeps.

- **B sleeps because nothing happened:** this is not a fault. Press **Apply settings**. The gateway waits until
  B wakes up, usually less than 45 seconds.
- **B is lost during a batch** (sensor, network or power): the state is Fault, and the batch waits. When B is back,
  the batch continues by itself. To give it up instead, press **Stop**.
- **B had a fault without an open batch:** the gateway clears the fault by itself when B is back.

A running or paused batch keeps B awake, however long it takes.

## How a batch continues

1. B is lost. The gateway goes to Fault, keeps all results and the queue, and pauses A. A still gets its
   heartbeats, because it cannot resume from its own fault.
2. The gateway tries to reach B every second or so. With a broken sensor, B only wakes, asks and sleeps again.
3. When B is back, the gateway sends it the batch number, inspection time, N and K again, because B forgets them.
4. A resumes. The part that B was inspecting is inspected again from the beginning, with a new job number. Its first
   result never arrived, so no part is counted twice or left out.
5. The state is again what it was: Running, or Paused if the operator had paused the batch.

A batch does not continue after a full queue, a fault of A or a wrong result. These still need **Stop**.

## Things to know

- Waking up restarts B's program. Only the sleep settings are kept. A reset or power cut restores 5 minutes
  and a working sensor. The gateway then sends its own settings again.
- B does not sleep while new firmware is on trial, because restarting would undo the update.
- The gateway in Production mode stays connected, but B still sleeps when no batch is open.
- Scripts that talk to B directly, such as `inspection_smoke.py`, need it awake. Press its reset button first.
- Only B sleeps. A is powered and controlled through the gateway's USB cable.
- The time asleep was measured, but not the current. That needs a meter in the supply line.

## Messages

They travel inside the inspection link. Numbers are big-endian, and `boot` is B's boot number.

| Type | Direction | Fields |
| --- | --- | --- |
| 28 Settings | Gateway to B | type:u8, boot:u32, idle_s:u16, sensor_failed:u8, busy:u8 |
| 29 Settings reply | B to gateway | The same fields, as B uses them |
| 30 Sleep notice | B to gateway | type:u8, boot:u32, reason:u8, seconds:u16 |

`idle_s` is 0 for never, otherwise at least 20. `busy` is 1 while a batch is open. Reasons: 1 inactivity,
2 sensor, 3 network. The gateway repeats the settings every second until B confirms them. B sends the notice just before it
sleeps, so the gateway can tell sleep from a lost link. Without Wi-Fi there is no notice.

## Results on the real boards

Evidence is in `logs/milestone2/sleep-mode-20261224/`, and in `logs/milestone2/batch-continue-20261224/` for
continuing a batch. All of B's packets were captured in the TCP tests.

| Check | Result |
| --- | --- |
| Inactivity limit 20 s | Asleep after 20.0 s without a fault, then 30 s asleep and about 13 s awake each time |
| Batch paused for longer than the limit | B stays awake and the batch completes |
| Apply settings while B sleeps | Ready after 35.3 s, and the next batch of 20 is correct |
| Sensor failure during a batch | Stopped after 0.2 s. Nothing more was made or inspected |
| Sensor repaired | B was back after 20.8 s, or 27.0 s over the internet link |
| Batch continues after the repair | Waited at 5 of 60, continued after 16.8 s, and all 60 parts were correct |
| The same with a part inside B and 7 waiting | Continued with that same part; 20 of 20 complete |
| B restarts during a batch | Continued after 9.3 s; 20 of 20 complete and correct |
| Stop while the batch waits | The batch ends and does not come back |
| Benchmark while B sleeps | B wakes up, and 500 of 500 messages are on time with both TCP and MQTT QoS 1 |
| Packets from B while it slept | None in all 8 sleeps checked |
| Network drop | Seen once by chance: B did not find its Wi-Fi for 20 s, slept 10 s and then joined. **Not yet tested on purpose during a batch** |

With an idle limit reached, B is awake for about 13 of every 43 seconds, so its radio is off 70% of the time.

To repeat a check, start the gateway, then:

```powershell
.\.venv\Scripts\python.exe scripts/validate_sleep.py idle --serial COM9 --board-port COM3 --board-mac B_MAC --inspector B_IP --output logs/sleep-check
```

The other cases are `sensor`, `benchmark` (the gateway needs `--mqtt`) and `network`. The last one tells you when to turn
B's Wi-Fi network off and on. Use `--link relay` for the internet link.
