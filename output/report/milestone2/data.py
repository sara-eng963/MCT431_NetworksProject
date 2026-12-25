"""Numbers for the tables, calculated from the saved runs."""
import csv, statistics as st
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3] / 'logs/milestone2'
NAMES = {'tcp': 'TCP', 'udp': 'UDP', 'mqtt-q0': 'MQTT QoS 0', 'mqtt-q1': 'MQTT QoS 1', 'modbus-tcp': 'Modbus TCP', 'usb': 'USB serial'}
RUNS = {t: list(csv.DictReader(open(ROOT / ('usb-serial-20261223' if t == 'usb' else f'comparison-20261223/{t}') / 'runs.csv', encoding='utf-8'))) for t in NAMES}
f = lambda r, k: float(r[k]) if r[k] else 0.0
med = lambda rs, k: st.median(f(r, k) for r in rs)
tot = lambda rs, k: int(sum(f(r, k) for r in rs))
pick = lambda t, **w: [r for r in RUNS[t] if all(r[k] == v for k, v in w.items())]
lost = lambda rs: tot(rs, 'unanswered') - sum(r['mode'] == 'fault' for r in rs)
extra = lambda rs: tot(rs, 'duplicate_replies') - sum(r['mode'] == 'fault' for r in rs)
pct = lambda rs: 100 * tot(rs, 'intact_valid') / tot(rs, 'intact_sent')
fmt = lambda v: f'{v:.1f}' if v >= 1 else f'{v:.2f}'
def pc(v): return '100%' if v == 100 else f'{v:.2f}%'
MAIN, ERR, APP = [], [], {}
for t in NAMES:
    a, n, x = RUNS[t], pick(t, mode='normal'), pick(t, mode='fault')
    MAIN.append([NAMES[t], f"{med(a, 'median_ms'):.1f}", *[fmt(med(n, k)) for k in ('p95_ms', 'stddev_ms', 'jitter_ms')], pc(pct(n)), pc(pct(x)), tot(a, 'late'), lost(a), f"{med(x, 'recovery_s'):.2f}"])
    ERR.append([NAMES[t], f"{tot(a, 'intact_sent'):,}", f"{tot(a, 'intact_valid'):,}", tot(a, 'late'), lost(a), extra(a), tot(a, 'out_of_order'), tot(a, 'invalid_replies')])
    APP[t] = []
    for size in ('16', '64', '128'):
        for rate in ('10', '50'):
            for m in ('normal', 'fault'):
                r = pick(t, payload_bytes=size, requested_rate=rate, mode=m); assert len(r) == 3
                APP[t].append([size, rate, 'normal' if m == 'normal' else 'faults', f"{med(r, 'achieved_messages_s'):.2f}", *[fmt(med(r, k)) for k in ('mean_ms', 'median_ms', 'p95_ms', 'stddev_ms', 'jitter_ms')],
                    f"{med(r, 'goodput_bytes_s'):,.0f}", pc(pct(r)), tot(r, 'late'), lost(r), tot(r, 'duplicate_replies'), f"{med(r, 'recovery_s'):.2f}" if m == 'fault' else ''])
def span(rate):
    v = [f(r, 'achieved_messages_s') for t in NAMES for r in RUNS[t] if r['requested_rate'] == rate]; return f'{min(v):.2f} to {max(v):.2f}'
RATE10, RATE50 = span('10'), span('50')
q0, q1 = RUNS['mqtt-q0'], RUNS['mqtt-q1']
row = lambda n, g: [n, g(q0), g(q1)]
QOS = [row('Median round trip', lambda r: f"{med(r, 'median_ms'):.1f} ms"), row('95th percentile, normal runs', lambda r: f"{med([k for k in r if k['mode'] == 'normal'], 'p95_ms'):.1f} ms"),
       row('On time, normal runs', lambda r: pc(pct([k for k in r if k['mode'] == 'normal']))), row('Late', lambda r: tot(r, 'late')), row('Lost', lost), row('Unplanned repeats', extra),
       row('Slowest recovery', lambda r: f"{max(f(k, 'recovery_s') for k in r):.2f} s"), ['Packets on Wi-Fi for one record', '2', '4']]
