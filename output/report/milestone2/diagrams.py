"""Diagrams in the dashboard's style, as inline SVG."""
from html import escape as X
INK, SOFT, EN, WALL, LOW, YEL, RED, GRN, BLU, STL, PAPER = '#17312d', '#4b645f', '#245049', '#e6eee6', '#b7cdbf', '#f2b70c', '#b9301f', '#2f8f4e', '#2f73b5', '#7f9691', '#f8fbf7'

def svg(w, h, body): return f'<svg class="dia" viewBox="0 0 {w} {h}" role="img"><defs>' + ''.join(
    f'<marker id="a{n}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>' for n, c in dict(i=INK, r=RED, g=GRN, b=BLU).items()) + f'</defs>{body}</svg>'
def text(x, y, s, size=15, w=400, fill=INK, anchor='middle', cond=False):
    out = ''
    for i, line in enumerate(str(s).split('|')):
        out += f'<text x="{x}" y="{y + i * size * 1.25:.1f}" font-size="{size}" font-weight="{w}" fill="{fill}" text-anchor="{anchor}"' + (' font-family="Barlow Condensed"' if cond else '') + f'>{X(line)}</text>'
    return out
def box(x, y, w, h, title, sub='', kind='dark', size=22):
    fill, ink, st = dict(dark=(EN, '#fff', EN), light=(PAPER, INK, EN), soft=(WALL, INK, STL), warn=('#f3d3cd', INK, RED), ok=('#cfe9d5', INK, GRN), yellow=(YEL, INK, YEL), blue=('#d5e4f2', INK, BLU))[kind]
    lines = len(sub.split('|')) if sub else 0; top = y + h / 2 - lines * 9 + size * .34
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}" stroke="{st}" stroke-width="2"/>' + text(x + w / 2, top, title, size, 600, ink, cond=True) + (text(x + w / 2, top + size * .95, sub, 14, 400, '#d5e6de' if kind == 'dark' else SOFT if kind != 'yellow' else INK) if sub else '')
def line(d, c='i', both=False, dash=False, w=2.2):
    col = dict(i=INK, r=RED, g=GRN, b=BLU)[c]
    return f'<path d="{d}" fill="none" stroke="{col}" stroke-width="{w}" marker-end="url(#a{c})"' + (f' marker-start="url(#a{c})"' if both else '') + (' stroke-dasharray="7 5"' if dash else '') + '/>'

def architecture():
    b = f'<rect x="335" y="150" width="330" height="276" rx="12" fill="{WALL}" stroke="{STL}" stroke-width="1.5"/>' + text(400, 176, 'Gateway PC', 15, 500, SOFT)
    b += box(360, 14, 280, 82, 'Operator PC', 'Dashboard in the browser, MQTT client', 'light')
    b += box(360, 192, 280, 112, 'Gateway', 'Queue, states, jobs, logs,|benchmark tests', 'dark', 26)
    b += box(360, 352, 280, 58, 'MQTT broker', '', 'soft', 19)
    b += box(20, 202, 200, 100, 'ESP32 A', 'Production station', 'dark', 26) + box(780, 202, 200, 100, 'ESP32 B', 'Inspection station', 'dark', 26)
    b += box(780, 28, 200, 74, 'Internet broker', 'Only between two networks', 'soft', 19)
    b += line('M500 98V190', both=True) + text(488, 122, 'HTTP commands, WebSocket status', 13.5, anchor='end') + text(488, 140, 'MQTT commands and status', 13.5, anchor='end')
    b += line('M224 252H357', both=True) + text(279, 238, 'USB serial', 14, 600) + text(279, 272, 'SLIP, ATR, CRC', 13, fill=SOFT)
    b += line('M643 252H777', both=True) + text(722, 238, 'Wi-Fi, TCP', 14, 600) + text(722, 272, 'AES-256-GCM', 13, fill=SOFT)
    b += line('M643 210C700 170 700 90 777 68', 'b', True, True) + line('M880 104V200', 'b', True, True) + text(888, 156, 'MQTT, TLS', 13.5, fill=BLU, anchor='start')
    b += line('M643 381H880V304', both=True) + text(765, 402, 'MQTT, benchmark only', 13.5, fill=SOFT)
    b += line('M500 306V350', both=True)
    return svg(1000, 436, b)

def states():
    b = box(30, 150, 190, 84, 'Idle', 'No batch is open', 'blue', 26) + box(405, 24, 190, 84, 'Running', 'Parts are made', 'ok', 26) + box(780, 150, 190, 84, 'Paused', 'No new parts', 'yellow', 26) + box(405, 290, 190, 84, 'Fault', 'Safe state', 'warn', 26)
    b += line('M150 148C190 70 290 50 402 52') + text(196, 62, 'Start', 14.5, 600)
    b += line('M402 90C320 96 250 120 200 148') + text(322, 156, 'All parts inspected,|or Stop', 14)
    b += line('M598 52C710 50 800 80 850 148') + text(780, 66, 'Pause', 14.5, 600)
    b += line('M800 148C750 118 690 96 598 90') + text(690, 138, 'Resume', 14.5, 600)
    b += line('M482 110V288', 'r') + text(472, 180, 'B lost, A lost,|queue full,|wrong result', 14, fill=RED, anchor='end')
    b += line('M520 288V110', 'g') + text(530, 180, 'B is back:|the batch|continues', 14, fill=GRN, anchor='start')
    b += line('M402 340C250 340 140 310 124 238') + text(196, 336, 'Stop', 14.5, 600)
    b += line('M860 236C840 310 720 352 598 346', 'r') + text(800, 330, 'B or A lost', 14, fill=RED, anchor='start')
    b += line('M598 314C690 306 770 280 812 238', 'g') + text(668, 276, 'B is back', 14, fill=GRN)
    return svg(1000, 384, b)

def sequence(cols, steps, h, w=1000):
    n = len(cols); xs = [w / n * (i + .5) for i in range(n)]; b = ''
    for x, c in zip(xs, cols): b += box(x - 95, 6, 190, 44, c, '', 'dark', 20) + f'<path d="M{x} 50V{h - 6}" stroke="{STL}" stroke-width="1.6" stroke-dasharray="3 5"/>'
    for s in steps:
        if s[0] == 'note':
            _, i, y, t, k, ww = s; hh = 14 + 19 * len(t.split('|')); fill = dict(soft=WALL, ok='#cfe9d5', warn='#f3d3cd')[k]
            b += f'<rect x="{xs[i] - ww / 2}" y="{y - 16}" width="{ww}" height="{hh}" rx="6" fill="{fill}"/>' + text(xs[i], y + 3, t, 14)
        else:
            i, j, y, t, c = s; d = 6 if j > i else -6
            b += line(f'M{xs[i] + d} {y}H{xs[j] - d}', c) + text((xs[i] + xs[j]) / 2, y - 8, t, 14, 500, INK if c == 'i' else dict(b=BLU, g=GRN, r=RED)[c])
    return svg(w, h, b)

def job():
    return sequence(['ESP32 A', 'Gateway', 'ESP32 B'], [
        (0, 1, 88, 'PART 41 (repeated until confirmed)', 'i'), (1, 0, 122, 'PART_ACK 41', 'i'), ('note', 1, 154, 'Part 41 goes into the queue', 'soft', 230),
        (1, 2, 204, 'INSPECT, job 87, part 41', 'i'), (2, 1, 240, '1. Delivery, job 87', 'b'), (2, 1, 276, '2. Acceptance, job 87: OK', 'b'),
        ('note', 2, 308, 'Inspection time passes,|then B calculates the verdict', 'soft', 230), (2, 1, 374, '3. Completion, job 87, part 41: PASS', 'g'), ('note', 1, 406, 'Part 41 is counted once', 'ok', 210)], 432)

def session():
    return sequence(['Gateway', 'ESP32 B'], [
        (0, 1, 92, 'OPEN: random number, proof of the shared key', 'i'), ('note', 1, 122, 'Wrong proof: B closes the link', 'warn', 250),
        (1, 0, 172, 'ACCEPT: B\'s own random number and proof', 'i'), ('note', 0, 202, 'Both sides calculate new keys,|one for each direction', 'soft', 260),
        (0, 1, 268, 'DATA: session, counter, encrypted message, tag', 'g'), (1, 0, 304, 'DATA: session, counter, encrypted message, tag', 'g'),
        ('note', 1, 334, 'Old counter or changed byte: refused', 'warn', 280)], 366)

def frames():
    rows = [('USB serial', [('C0', 34, 'y'), ('ATR, 74 bytes', 0, 'e'), ('C0', 34, 'y')], '76 bytes or more'), ('TCP', [('Length 2', 74, 'y'), ('ATR, 74 bytes', 0, 'e')], '76 bytes'), ('UDP', [('ATR, 74 bytes', 0, 'e')], '74 bytes'),
            ('MQTT', [('Header 2', 78, 'y'), ('Topic', 120, 'y'), ('ATR, 74 bytes', 0, 'e')], '99 to 103 bytes'), ('Modbus TCP', [('MBAP 7', 74, 'y'), ('Function, address, count', 176, 'y'), ('ATR in 37 registers', 0, 'e')], '87 bytes, then a read')]
    b = ''; X0, W = 130, 560
    fields = [('test_id', 2, 74), ('seq', 4, 90), ('payload_len', 2, 100), ('payload', '16, 64 or 128', 214), ('crc16', 2, 82)]; x = X0
    b += text(X0 - 14, 33, 'ATR', 19, 600, INK, 'end', True)
    for n, s, w in fields:
        b += f'<rect x="{x}" y="8" width="{w - 3}" height="40" rx="4" fill="{EN}"/>' + text(x + w / 2 - 1, 33, n, 14.5, 500, '#fff') + text(x + w / 2, 66, f'{s} bytes', 13, fill=SOFT); x += w
    for i, (n, parts, tot) in enumerate(rows):
        y = 96 + i * 46; b += text(X0 - 14, y + 23, n, 15, 600, INK, 'end'); free = W - sum(p[1] for p in parts); x = X0
        for t, w, k in parts:
            w = w or free; b += f'<rect x="{x}" y="{y}" width="{w - 3}" height="34" rx="4" fill="{YEL if k == "y" else LOW}"/>' + text(x + w / 2 - 1, y + 22, t, 13.5, 500); x += w
        b += text(X0 + W + 14, y + 22, tot, 14, anchor='start')
    return svg(870, 326, b)

def networks():
    b = f'<rect x="14" y="30" width="380" height="236" rx="14" fill="{WALL}" stroke="{STL}" stroke-width="1.6"/><rect x="706" y="30" width="280" height="236" rx="14" fill="{WALL}" stroke="{STL}" stroke-width="1.6"/>'
    b += text(204, 56, 'Network 1: house Wi-Fi', 15, 500, SOFT) + text(846, 56, 'Network 2: phone hotspot', 15, 500, SOFT)
    b += box(34, 104, 130, 84, 'ESP32 A', 'USB', 'dark', 22) + box(236, 104, 138, 84, 'Gateway', 'Laptop', 'dark', 22) + box(776, 104, 140, 84, 'ESP32 B', '', 'dark', 22) + box(460, 100, 180, 92, 'Internet broker', 'Cannot read|the messages', 'soft', 20)
    b += line('M166 146H233', both=True) + line('M377 146H457', 'b', True) + line('M643 146H773', 'b', True) + text(418, 134, 'TLS', 14, 600, BLU) + text(674, 134, 'TLS', 14, 600, BLU)
    b += line('M305 190V236H846', 'r', False, True).replace('H846', 'H690') + text(560, 228, 'Direct connection: no answer', 14, 500, RED) + f'<path d="M694 226l20 20M714 226l-20 20" stroke="{RED}" stroke-width="3.5"/>'
    return svg(1000, 280, b)

def ota():
    b = ''; y = 20
    st = [('1. Send', 'Encrypted blocks|of 1,024 bytes', 'light'), ('2. Check', 'Project name|and SHA-256', 'light'), ('3. Restart', 'New version runs|on trial', 'yellow'), ('4. Confirm', 'Gateway connects|to the new version', 'ok')]
    for i, (t, s, k) in enumerate(st):
        x = 20 + i * 250; b += box(x, y, 200, 96, t, s, k, 23)
        if i < 3: b += line(f'M{x + 203} {y + 48}H{x + 247}')
    b += box(20, 186, 700, 60, 'The previous version is still in the other slot and starts again', '', 'warn', 20)
    b += line('M120 118V183', 'r') + text(130, 156, 'Link lost', 14, fill=RED, anchor='start') + line('M370 118V183', 'r') + text(380, 156, 'Damaged file', 14, fill=RED, anchor='start') + line('M620 118V183', 'r') + text(630, 156, 'Crash, or silent for 120 s', 14, fill=RED, anchor='start')
    return svg(1000, 256, b)

def sleep():
    b = ''; W = [('Batch running', 150, EN, '#fff'), ('15 s asleep', 170, '#3b4a63', '#fff'), ('Asks', 56, YEL, INK), ('15 s asleep', 170, '#3b4a63', '#fff'), ('Asks', 56, YEL, INK), ('Gets the rule again', 150, BLU, '#fff'), ('Batch continues', 218, EN, '#fff')]
    b += text(12, 58, 'B', 22, 600, INK, 'start', True) + text(12, 118, 'A', 22, 600, INK, 'start', True); x = 34
    for t, w, c, i in W: b += f'<rect x="{x}" y="32" width="{w - 3}" height="42" rx="4" fill="{c}"/>' + text(x + w / 2, 58, t, 14, 500, i); x += w
    x = 34
    for t, w, c, i in [('Makes parts', 150, EN, '#fff'), ('Paused, with heartbeats from the gateway', 602, LOW, INK), ('Makes the remaining parts', 218, EN, '#fff')]: b += f'<rect x="{x}" y="92" width="{w - 3}" height="42" rx="4" fill="{c}"/>' + text(x + w / 2, 118, t, 14, 500, i); x += w
    b += f'<path d="M184 16V90M548 16V90" stroke="{RED}" stroke-width="2" stroke-dasharray="5 4"/>' + text(190, 18, 'Sensor fails', 14, 600, RED, 'start') + text(554, 18, 'Sensor repaired', 14, 600, GRN, 'start')
    return svg(1010, 154, b)

def modes():
    b = box(30, 24, 400, 130, 'Production mode', 'Both stations are connected.|A batch runs through production and inspection.', 'dark', 26) + box(570, 24, 400, 130, 'Benchmarking mode', 'The production links are closed.|One test at a time uses a selected protocol.', 'light', 26)
    b += line('M433 66H567') + text(500, 56, 'No batch open', 14) + line('M567 116H433') + text(500, 138, 'No test running', 14)
    return svg(1000, 168, b)

def cover_line():
    B = lambda x, n: f'<g transform="translate({x} 214)"><rect x="-20" y="-38" width="40" height="38" rx="4" fill="#dda65a" stroke="#7d5320" stroke-width="2"/><path d="M-20 -29h40" stroke="#a87431" stroke-width="3"/><text y="-10" font-size="14" font-weight="600" text-anchor="middle" fill="{INK}">{n}</text></g>'
    M = lambda x, ok: f'<g transform="translate({x} 214)"><rect x="-20" y="-38" width="40" height="38" rx="4" fill="{GRN if ok else RED}" stroke="{"#1b5e31" if ok else "#741c11"}" stroke-width="2"/><path d="{"M-8 1l6 6l11 -13" if ok else "M-7 -6l14 13M7 -6l-14 13"}" transform="translate(0 -17)" fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></g>'
    belt = lambda x, w: f'<g transform="translate({x} 214)"><path d="M30 16v84M{w - 30} 16v84" stroke="{STL}" stroke-width="8"/><rect width="{w}" height="22" rx="11" fill="#173733"/><path d="M12 4H{w - 12}M{w - 12} 18H12" stroke="#89a59d" stroke-width="3" stroke-dasharray="10 16"/></g>'
    lamps = ''.join(f'<rect x="-13" y="{i * 17}" width="26" height="16" rx="{2 if i else 5}" fill="{c}" opacity="{1 if i == 2 else .3}" stroke="#173733" stroke-width="1.5"/>' for i, c in enumerate(['#e0412d', YEL, '#35b35f', '#3f8fd8']))
    crate = lambda x, n, c, f: f'<g transform="translate({x} 0)"><path d="M-52 262h104l-7 56h-90z" fill="{f}" stroke="{c}" stroke-width="3"/><text y="301" font-size="34" font-weight="600" font-family="Barlow Condensed" text-anchor="middle" fill="{INK}">{n}</text></g>'
    return f'''<svg viewBox="0 0 1200 346" class="floor"><rect width="1200" height="346" fill="#d3e1d6"/><rect y="120" width="1200" height="186" fill="{LOW}"/><rect y="306" width="1200" height="40" fill="#dfe7e0"/><path d="M0 313H1200" stroke="{YEL}" stroke-width="5"/>
<rect x="684" y="168" width="108" height="48" fill="#0f2a27"/>{belt(196, 470)}{belt(806, 256)}{"".join(B(604 - i * 58, 19 + i) for i in range(6))}{B(736, 18)}{M(868, True)}{M(984, True)}
<path d="M736 170L704 214H768z" fill="{YEL}" opacity=".5"/>
<g transform="translate(66 28)"><rect x="-4" y="66" width="8" height="24" fill="{STL}"/>{lamps}</g><rect x="30" y="116" width="180" height="190" rx="10" fill="{EN}"/><rect x="52" y="138" width="136" height="62" rx="5" fill="#cfe3da"/><rect x="111" y="138" width="18" height="22" fill="{STL}"/><rect x="96" y="160" width="48" height="12" rx="2" fill="{STL}"/><rect x="186" y="172" width="26" height="46" rx="3" fill="#173733"/><text x="120" y="258" font-size="40" font-weight="600" font-family="Barlow Condensed" text-anchor="middle" fill="#fff">24</text>
<path d="M650 306V122a14 14 0 0 1 14 -14h148a14 14 0 0 1 14 14V306h-34V170h-108V306z" fill="{EN}"/><rect x="676" y="124" width="124" height="34" rx="5" fill="#cfe3da"/><circle cx="713" cy="146" r="7" fill="{INK}"/><circle cx="763" cy="146" r="7" fill="{INK}"/>
<path d="M872 236h72l-8 26h-56z" fill="{STL}"/>{crate(908, 3, RED, "#f3d3cd")}{crate(1112, 14, GRN, "#cfe9d5")}</svg>'''
ALL = dict(architecture=architecture, states=states, job=job, frames=frames, networks=networks, session=session, ota=ota, sleep=sleep, modes=modes, cover=cover_line)
