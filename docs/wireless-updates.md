# Wireless firmware updates for ESP32 B

New firmware reaches B over the encrypted gateway link. No USB data connection is needed, and it works on
the same network and over the [internet link](two-networks.md). If the new firmware fails, B goes back to
the previous one by itself.

## Update from the operator page

1. Raise `PROJECT_VER` in `Inspection_ESP/CMakeLists.txt`, then build:

   ```powershell
   ./scripts/build.ps1 -Station Inspection_ESP
   ```

2. Open the page on the gateway PC, press **Connect stations** and stay Idle.
3. Under **Firmware of B**, choose `Inspection_ESP/.pio/build/inspection/firmware.bin` and press
   **Update over Wi-Fi**.

The page shows the progress, then the version that B really runs. Batches, reconnecting and mode changes are
refused until the update ends. Apply the batch settings again afterwards.

## What happens on B

B's flash has two firmware slots. The running one is never overwritten.

1. B accepts an update only over the encrypted link and only while it is not inspecting. It writes the
   data to the other slot.
2. B checks the project name in the first block and the image's SHA-256 at the end.
3. B restarts into the new firmware, which is on trial.
4. When the gateway connects and its first heartbeat arrives, B confirms the new firmware.

| Problem | Result |
| --- | --- |
| The link ends during the transfer | The current firmware stays. The gateway connects again and starts over, three tries in all |
| B is reset or loses power during the transfer | The same |
| The file is damaged, or is made for station A | Refused by the gateway, and again by B |
| The new firmware crashes before it is confirmed | The bootloader starts the previous firmware |
| The new firmware hangs, or the gateway cannot reach it within 120 s | B restarts into the previous firmware |

During a transfer, B allows 20 s of silence instead of 5 s, because a large block can need many tries on a weak
radio signal. B does not [sleep](sleep-mode.md) while new firmware is on trial.

Keep the gateway running during an update. Without it, even good firmware is given up after 120 s.

## Limits

- The first firmware with this feature must be installed by USB, because the bootloader changes too.
  `build.ps1 -Upload` installs everything and makes B start from the first slot.
- Only the gateway PC may send firmware, because the operator page has no login. Other PCs get error 403.
- The files are not signed. Whoever has B's secret key can install firmware on it.
- Station A has no Wi-Fi link in this project, so its firmware is still installed over its USB cable.

## Results on the real boards

Evidence is in `logs/milestone2/wireless-update-20261224/`. All 28 checks passed.
The retry was added and checked later the same day.

| Check | Result |
| --- | --- |
| 1.1.0 to 1.2.0 on the same network (1 MB) | Done in 39.5 s, including the restart |
| 1.2.0 to 1.1.0 through the internet broker | Done in 143.2 s, including the restart |
| Firmware for station A, a damaged file, another file | Refused by the gateway. B also refused the first two itself |
| Update while a part is inspected | Refused by B |
| Gateway disappears, or B is reset, halfway | The old firmware kept running |
| B is reset halfway and the gateway starts over by itself (evidence in `sleep-mode-20261224/update-retry/`) | Updated after 77.6 s, including the reset |
| Firmware that crashes at the start | Back on the old version after 19.5 s |
| Firmware that never joins Wi-Fi | Back on the old version after 139.8 s |
| A 20-part batch after each update or failure | All verdicts correct |
| Search both update captures for pieces of the firmware | None readable |

To repeat a check, start the gateway, then:

```powershell
.\.venv\Scripts\python.exe scripts/make_test_firmware.py
.\.venv\Scripts\python.exe scripts/validate_firmware_update.py good --serial COM9 --board-port COM3 --inspector B_IP --output logs/update-check
```

The first command builds three test versions in `.tools/test-firmware/`. The other cases are `refused`,
`interrupted`, `retry`, `crash` and `silent`. Use `--link relay` for the internet link.

## Messages

They travel inside the encrypted inspection link. Numbers are big-endian, and `boot` is B's boot number.

| Type | Fields |
| --- | --- |
| 22 Query | type:u8, boot:u32 |
| 23 Info | type:u8, boot:u32, slot:u8, returned:u8, version:32 bytes |
| 24 Begin | type:u8, boot:u32, size:u32 |
| 25 Data | type:u8, boot:u32, offset:u32, 1 to 1024 bytes |
| 26 Finish | type:u8, boot:u32 |
| 27 Reply | type:u8, boot:u32, request:u8, result:u8, next_offset:u32 |

`returned` is 1 when the other slot holds firmware that B gave up. Results: 0 OK, 1 refused, 2 wrong order,
3 wrong firmware, 4 flash error, 5 damaged. The gateway keeps at most four blocks unanswered and continues
from `next_offset` after a loss. B ignores repeated blocks and blocks after a gap.
