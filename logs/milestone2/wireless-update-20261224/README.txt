MCT431 | Wireless firmware updates of ESP32 B: live checks on both stations

24 December 2026. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (3c:8a:1f:af:c2:18, 192.168.1.60).
scripts/validate_firmware_update.py, one run for each case. *.json holds the checks, *-board.jsonl what
B printed on USB, *.pcapng the network packets.

refused-tcp       7 of 7  wrong and damaged files are refused by the gateway and by B itself
good-tcp          5 of 5  1.1.0 to 1.2.0 on the same network, 39.5 s with restart (29.2 s sending)
interrupted-tcp   3 of 3  the gateway disappears, or B is reset, halfway: the old firmware stays
crash-tcp         4 of 4  1.2.1 crashes at the start: B is back on 1.2.0 after 19.5 s
silent-tcp        4 of 4  1.2.2 never joins Wi-Fi: B gives up after 120 s and returns to 1.2.0
send-relay        5 of 5  1.2.0 to 1.1.0 through the internet broker, 143.2 s with restart

good-tcp-annotated.pcapng   12 labelled packets of the first update
first-interrupted/          earlier run of the same case. It says "B loses power", but B was reset
gateway/                    events, batches and every message. Only the start of each block is logged
final-state/                 a third update: B is back on the project's own 1.1.0 build
older-features/             encryption, internet link, mode switch and benchmarks on this firmware

B stayed on USB power, and USB also carried its messages to the log. The firmware itself was sent only
over Wi-Fi. Versions 1.2.1 and 1.2.2 fail on purpose (scripts/make_test_firmware.py). They are only about
230 KB, because the compiler leaves out the code after the fault, so they were sent in 6 s.
