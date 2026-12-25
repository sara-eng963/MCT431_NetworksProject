MCT431 | Mode selection from the operator page: live check on both stations

24 December 2026, 00:26 local time. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (192.168.1.60).
The real page was operated in a browser by scripts/validate_mode_switch.py. 15 of 15 checks passed.

results.json                     each check, with the full benchmark results
running.png, results.png         the page during and after the tests
results-phone.png                the same page at phone width
production.png                   the batch after returning to Production mode
mode-switch-annotated.pcapng     15 labelled packets (mode-switch.pcapng has no comments)
gateway/events.jsonl             mode changes, tests, commands and refusals
gateway/batch-*.csv              both batches
gateway/benchmark/               one folder per test: settings, raw events, measurements, summary

What it shows
-------------
1. A batch completed, and changing mode while it ran was refused.
2. Benchmarking closed the production links (packet 110) before any test connected (144).
   A Start command sent in this mode was refused and logged.
3. All six protocols ran with the planned faults: 498 of 498 countable messages on time each.
   Message 100 is skipped on purpose and 300 is corrupted on purpose, so 498 of 500 count.
4. Stop ended a running test. That folder is incomplete and has no summary.
5. Production mode reconnected (15532) and completed another batch.

These are single tests at 64 bytes and 50 messages/s. They show that the feature works. Use the
180-run comparison in ../comparison-20261223/ to compare protocols.

One more TCP test (500 of 500 on time) was run from the page afterwards at 00:28. It is in the logs
but not in the capture or results.json.

Wireshark: filter frame.comment. For MQTT, Decode As, TCP port 18883, MQTT. MQTT passwords were
overwritten with x before saving.
