# Remaining work

The implementation and local hardware acceptance checks are complete. Use
[MILESTONE1.md](MILESTONE1.md) for setup, architecture/state diagrams, message
specifications, evidence, protocol rationale and the demonstration checklist.

The student must complete identity/contribution details, review the implementation,
and deliver the live/individual oral explanation. The final physical PC arrangement
needs a second operator PC or instructor acceptance of the one-laptop setup.

## Milestone 2

Benchmark runs are recorded for USB serial, TCP, UDP, MQTT QoS 0/1 and Modbus TCP.
The same-session comparison and the chosen protocol for each task are in
[BENCHMARK_EVIDENCE.md](BENCHMARK_EVIDENCE.md). Still to do:

1. All five bonus items are built, including the [dashboard](dashboard.md), which the team approved.
   For [sleep mode](sleep-mode.md), a network drop in the middle of a batch still has to be shown by turning
   B's network off and on (`scripts/validate_sleep.py network`).
2. Contribution table, Milestone 2 report and submission folder.
3. Full demonstration rehearsal with a separate operator PC.

Operation across [two isolated networks](two-networks.md) is done. So is
[encryption](encryption.md) between B and the gateway, and so are
[wireless firmware updates](wireless-updates.md) and [sleep mode](sleep-mode.md) of B.
Authenticated MQTT operator commands and status are done; see
[mqtt-operator.md](mqtt-operator.md). So is mode selection from the operator page; see
[operating-modes.md](operating-modes.md).
