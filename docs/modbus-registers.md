# Modbus TCP register map

ESP32 B is the Modbus server. The gateway is the client. This link carries the benchmark record;
production inspection uses custom TCP. The map is implemented in
`Inspection_ESP/main/network_benchmark.c`.

| Setting | Value |
| --- | --- |
| TCP port | 502 |
| Unit ID | 1 |
| Register type | Holding registers, 16 bits, big-endian |
| Functions | `0x10` write multiple registers, `0x03` read holding registers |

Addresses are the numbers sent in the message, starting from 0. Some tools show address 0 as 40001.

## Request block: gateway writes

One write starts at address 0 and carries one complete Application Test Record (ATR).

| Address | Content |
| --- | --- |
| 0 | `test_id` |
| 1–2 | `seq`, high word first |
| 3 | `payload_len` in bytes: 16, 64 or 128 |
| 4 onward | Payload, two bytes per register |
| Last register | CRC-16 |

| Payload | Registers written | Payload addresses | CRC address |
| --- | --- | --- | --- |
| 16 bytes | 13 | 4–11 | 12 |
| 64 bytes | 37 | 4–35 | 36 |
| 128 bytes | 69 | 4–67 | 68 |

This block is write only.

## Result block: gateway reads

| Address | Content |
| --- | --- |
| 100 | Status: 0 = nothing written yet, 1 = record valid, 2 = record rejected |
| 101 | `test_id` |
| 102–103 | `seq` |
| 104 | `payload_len` |
| 105 onward | Payload, then CRC-16 |

Read the number of record registers plus one: 14, 38 or 70. The block ends at address 169. After a
rejected record, addresses 101 to 169 are zero. This block is read only.

## Handshake

1. The gateway writes the record to address 0.
2. B answers the write. This only means the registers arrived.
3. B checks the length, CRC and payload pattern, clears the old result and stores the new one.
4. The gateway reads from address 100.
5. The gateway counts a success only when the status is 1 and the returned `test_id` and `seq` match
   the request. A record with another `seq` is counted as stale.

**A successful write is not a completed task.** A corrupted record also gets a successful write reply;
its failure appears only as status 2.

The gateway sends the read right after the write without waiting, and matches replies by transaction
ID. Every connection has its own result block, which starts at zero, so a reconnected client cannot
read an old result.

## Errors

| Case | Answer |
| --- | --- |
| Function other than `0x03` or `0x10` | Exception 01 |
| Write not starting at 0, or read outside 100–169 | Exception 02 |
| Write of a length other than 13, 37 or 69, or read of 0 or more than 70 | Exception 03 |
| Wrong unit ID or invalid Modbus header | Connection closed |
| Nothing received for 3 seconds | Connection closed |

## Example from the Wireshark capture

[mode-switch-annotated.pcapng](../logs/milestone2/mode-switch-20261224/mode-switch-annotated.pcapng),
64-byte record, `test_id` 0xACA4, `seq` 0:

| Packet | Message | Bytes after the Modbus header |
| --- | --- | --- |
| 12459 | Write 37 registers at 0 | `10 0000 0025 4A` then `ACA4 00000000 0040`, payload, `39EB` |
| 12460 | Read 38 registers at 100 | `03 0064 0026` |
| 12461 | Write reply | `10 0000 0025` |
| 12462 | Read reply, status 1 | `03 4C 0001` then the same record |

Check the map on the real board:

```powershell
.\.venv\Scripts\python.exe scripts/check_modbus_map.py --host B_IP
```
