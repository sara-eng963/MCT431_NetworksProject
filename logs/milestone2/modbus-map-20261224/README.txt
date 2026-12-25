MCT431 | Modbus register map checked on ESP32 B

24 December 2026. scripts/check_modbus_map.py tested every rule in docs/modbus-registers.md on the
real board (192.168.1.60): 13 of 13 checks passed.

results.json          the checks
modbus-map.pcapng     all requests and replies. Wireshark filter: modbus

Useful packets
  8-9     read of 14 registers at 100: status 1 and the 16-byte record
  19-22   a corrupted record: the write succeeds, then the read returns status 2 and zeros
  23-34   the six exception cases: 01, 02, 02, 02, 03, 03
  44-45   a new connection reads status 0, not the previous result
