"""Cut the empty part at the bottom of each Wireshark window. Nothing inside the picture is changed."""
import sys, glob
from pathlib import Path
from PIL import Image
S = Path(sys.argv[1]); O = Path(__file__).parent / 'img'
for n in 'tcp reconnect udp mqttlogin qos0 qos1 qos1bad modbus modbusbad login malformed sameid duplicate attacks encrypted hotspot ota sleep'.split():
    im = Image.open(S / f'{n}.png').convert('RGB'); right = 1866 if n in ('malformed', 'duplicate', 'sleep') else 1918
    g = im.crop((0, 0, right, im.height - 62)); px = g.load(); w, h = g.size
    # The last row with something dark in the text area of the details or bytes pane.
    last = max(y for y in range(h - 50) if any(sum(px[x, y]) < 330 for x in range(40, int(w * .93), 3)))
    g = g.crop((0, 0, w, min(h, last + 22))); g.save(O / f'ws-{n}.png', optimize=True); print(n, g.size)
