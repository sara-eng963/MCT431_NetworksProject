MCT431 | Encrypted direct TCP link to ESP32 B: live check on both stations

24 December 2026. ESP32 A (68:09:47:4c:5a:b4, COM9), ESP32 B (3c:8a:1f:af:c2:18, 192.168.1.60), both
on the laptop's Wi-Fi. scripts/validate_encryption.py: 9 of 9 checks passed.

results.json                      each check
encrypted-tcp-annotated.pcapng    13 labelled packets: five attacks, then the start of the batch
                                  (encrypted-tcp.pcapng has no comments)
readable-search.json              the same search finds 39 of 39 messages in an older unencrypted
                                  capture and none in this one
gateway/                          events, batches and every decrypted inspection message
internet-link/                    the internet link rechecked on B's new firmware
internet-link-failed/             the first recheck, 8 of 11: after its planned restart, B could not be
                                  reached on either link for over a minute, then came back by itself
older-features/                   mode switch and all six benchmarks rechecked on B's new firmware

The benchmark ports are not encrypted on purpose. They carry only test records.

About the failed recheck: it happened once in nine restarts and could not be repeated. Four restarts in
the same situation recovered in 15 to 18 s. In the capture B asked for the laptop's address three times
in a row after the restart, which suggests its Wi-Fi reception was poor. The cause is not proven. B now
reports its signal, free memory and broker connection over USB every 10 s while it waits for a gateway.
