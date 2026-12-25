"""One-off check: the gateway disappears without closing the internet link while B is inspecting."""
import json, sys, threading, time
from pathlib import Path
import serial
sys.path.insert(0, 'Gateway')
from inspection_client import InspectionClient
from relay_link import RelayConnection

lines = []
uart = serial.Serial(port=None, baudrate=115200, timeout=.2)
uart.port, uart.dtr, uart.rts = 'COM3', False, False
uart.open()
uart.rts = True; time.sleep(.12); uart.rts = False
def read():
    while True:
        text = uart.readline().decode(errors='replace').strip()
        if text.startswith('{'):
            lines.append((time.monotonic(), text))
threading.Thread(target=read, daemon=True).start()
def seen(word, after, timeout):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        for when, text in list(lines):
            if when >= after and word in text:
                return when, text
        time.sleep(.02)
    raise SystemExit(f'not seen: {word}; {lines[-5:]}')
seen('"ip"', 0, 25)
for attempt in range(4):
    try:
        client = InspectionClient(None, connection=RelayConnection()); break
    except ConnectionError as error:
        print('waiting for B:', error)
client.reset()
client.configure(5, 30000, 4, 0)
worker = threading.Thread(target=lambda: client.inspect(1), daemon=True)
threading.excepthook = lambda args: None
worker.start()
seen('inspection_request', 0, 5)
time.sleep(1)
lost = time.monotonic()
client.socket.client.socket().close()   # No goodbye, as when the network disappears.
client.socket.closed = True
ended, _ = seen('relay_session_ended', lost, 12)
time.sleep(1)
again = InspectionClient(None, connection=RelayConnection())
again.reset(); again.configure(5, 50, 4, 0)
result = dict(test='Gateway disappears during a 30 s inspection', b_ended_session_after_s=round(ended - lost, 1),
              verdicts_after_reconnecting=[again.inspect(part)['verdict'] for part in (3, 4)],
              board_messages=[text for when, text in lines if when > lost - 2])
again.close()
Path(__file__).with_name('gateway-loss.json').write_text(json.dumps(result, indent=2) + '\n')
print(json.dumps(result, indent=1))
