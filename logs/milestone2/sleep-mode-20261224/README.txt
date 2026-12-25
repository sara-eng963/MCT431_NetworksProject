MCT431 | Sleep mode of ESP32 B: live checks on both stations

24 December 2026. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (3c:8a:1f:af:c2:18, 192.168.1.60),
firmware 1.3.3. scripts/validate_sleep.py, one run for each case. *.json holds the checks, *-board.jsonl
what B printed on USB, *.pcapng every packet to and from B.

idle-tcp          8 of 8  sleep after 20 s without work, a paused batch keeps B awake, waking for a batch
sensor-tcp        7 of 7  failure during a batch, sleep and check, repair, Stop and a new batch
benchmark-tcp     4 of 4  B sleeps without a gateway and wakes up for a TCP and an MQTT benchmark
sensor-relay      6 of 6  the sensor case over the internet link (B's own traffic was not checked)

sensor-tcp-annotated.pcapng   10 labelled packets of the sensor case
network-drop-seen/            lines 49 to 58: B misses its Wi-Fi for 20 s, sleeps 10 s and joins again.
                              This happened by chance, on firmware 1.3.2. The "network" case has not been run
installed-wirelessly/         1.3.3 sent to B over Wi-Fi
update-retry/                 5 of 5. B is reset halfway through an update and the gateway starts over by itself
final-state/                  1.3.3 is back on B after the update tests
older-features/               encryption, updates that fail, internet link, mode switch and benchmarks
gateway/                      events, batches and messages of all runs, failed ones included

Problems found on the way, with their runs:
first-attempt/ and second-attempt/idle-tcp   Waking B timed out. B kept only one waiting connection
                              (fixed in 1.3.1) and sometimes missed its router for many scans (1.3.2)
second-attempt/benchmark-tcp  Only 65 of 500 MQTT messages were on time, because B's MQTT client
                              waited 10 s before its second try (now 3 s)
second-attempt/sensor-relay   Failed while B's Wi-Fi was poor. Stop also used a command number that
                              had expired during the wait, which left the gateway in Paused
interrupted-update/           Two updates broke off on poor Wi-Fi and B kept its old firmware. B now allows
                              20 s of silence during an update, and the gateway tries three times
update-retry/first-attempt/   The gateway gave up while B still waited for the previous link. An unanswered
                              try no longer counts as a wrong key during an update
on-1.3.2/                     idle and sensor cases that already passed on 1.3.2

The sensor failure is simulated from the operator page. The current was not measured.
