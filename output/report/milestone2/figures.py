"""Draw the report's graphs from the saved measurements. Run from the project root."""
import csv, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import font_manager as fm, pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

HERE = Path(__file__).parent; IMG = HERE / 'img'
for f in (HERE / 'fonts').glob('*.ttf'): fm.fontManager.addfont(f)
for e in fm.fontManager.ttflist:
    if e.name in ('Barlow Medium', 'Barlow SemiBold'): object.__setattr__(e, 'weight', 500 if 'Medium' in e.name else 600); object.__setattr__(e, 'name', 'Barlow')
INK, SOFT, RULE, ENAMEL = '#17312d', '#4b645f', '#d5e0d8', '#245049'
NORMAL, FAULT = '#2f73b5', '#d98a00'
plt.rcParams.update({'font.family': ['Barlow', 'DejaVu Sans'], 'font.size': 10, 'text.color': INK, 'axes.edgecolor': RULE,
    'axes.labelcolor': SOFT, 'xtick.color': SOFT, 'ytick.color': SOFT, 'svg.fonttype': 'path', 'axes.axisbelow': True,
    'figure.facecolor': 'none', 'axes.facecolor': 'none', 'savefig.facecolor': 'none'})
CMP = Path('logs/milestone2/comparison-20261223'); USB = Path('logs/milestone2/usb-serial-20261223')
NAMES = {'tcp': 'TCP', 'udp': 'UDP', 'mqtt-q0': 'MQTT QoS 0', 'mqtt-q1': 'MQTT QoS 1', 'modbus-tcp': 'Modbus TCP', 'usb': 'USB serial'}
COL = {'tcp': '#1f8a70', 'udp': '#2f73b5', 'mqtt-q0': '#d98a00', 'mqtt-q1': '#c4472f', 'modbus-tcp': '#8a5fbf', 'usb': INK}
WIFI = list(NAMES)[:5]
def rows(p): return list(csv.DictReader(open(p, encoding='utf-8')))
RUNS = {t: rows((USB if t == 'usb' else CMP / t) / 'runs.csv') for t in NAMES}
def F(r, k): return float(r[k]) if r[k] else None
def med(rs, k): return st.median(F(r, k) for r in rs)
def bare(ax, grid='x'):
    ax.grid(axis=grid, color=RULE, lw=.8); ax.tick_params(length=0, pad=5)
    for s in ax.spines.values(): s.set_visible(False)
def title(ax, text): ax.set_title(text, loc='left', fontsize=11.5, fontweight=600, color=INK, pad=10)
def save(fig, name): fig.savefig(IMG / f'{name}.svg', bbox_inches='tight', pad_inches=.04); plt.close(fig); print(name)
def logms(ax, lo, hi, ticks):
    ax.set_xscale('log'); ax.set_xlim(lo, hi); ax.xaxis.set_major_locator(FixedLocator(ticks)); ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f'{x:,.0f}'))
MODES = [Line2D([], [], marker='o', ls='', ms=6, color=NORMAL, label='Normal run'), Line2D([], [], marker='o', ls='', ms=6, color=FAULT, label='Run with planned faults')]

def dots(ax, order, key, modes=('normal', 'fault')):
    for y, t in enumerate(order):
        for m in modes:
            v = [F(r, key) for r in RUNS[t] if r['mode'] == m and r[key]]
            c = y + (0 if len(modes) == 1 else -.17 if m == 'normal' else .17)
            ax.scatter(v, [c + .03 * (i % 5 - 2) for i in range(len(v))], s=24, color=NORMAL if m == 'normal' else FAULT, alpha=.8, ec='white', lw=.6, zorder=3)
    ax.set_ylim(len(order) - .45, -.55); ax.set_yticks(range(len(order)), [NAMES[t] for t in order]); ax.tick_params(axis='y', labelsize=10.5, colors=INK)

def overview():
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(10.2, 3.9), sharey=True, gridspec_kw=dict(wspace=.42, width_ratios=[1.25, 1, 1]))
    S = {r['transport']: r for r in rows(CMP / 'summary.csv')}
    dots(a, WIFI, 'median_ms'); logms(a, 3.5, 1100, [5, 10, 30, 100, 300, 1000]); bare(a); title(a, 'Typical reply time'); a.set_xlabel('Median round trip of each run, ms (log scale)')
    for y, t in enumerate(WIFI): a.plot([float(S[t]['median_of_run_medians_ms'])] * 2, [y - .36, y + .36], color=INK, lw=2, zorder=4)
    dots(b, WIFI, 'intact_success_pct'); b.set_xlim(45, 102); bare(b); title(b, 'Correct replies within 1 s'); b.set_xlabel('% of undamaged records, each run')
    dots(c, WIFI, 'recovery_s', ('fault',)); c.set_xlim(0, 2); bare(c); title(c, 'Recovery after a disconnect'); c.set_xlabel('s, including the planned 0.25 s pause')
    T = lambda ax, y, s: ax.text(1.02, y, s, transform=ax.get_yaxis_transform(), va='center', fontsize=9.5, fontweight=500)
    for y, t in enumerate(WIFI):
        T(a, y, f"{float(S[t]['median_of_run_medians_ms']):.1f} ms"); T(b, y, f"{float(S[t]['normal_on_time_pct']):.1f} /\n{float(S[t]['fault_on_time_pct']):.1f}"); T(c, y, f"{float(S[t]['median_recovery_s']):.2f} s")
    fig.legend(handles=MODES + [Line2D([], [], color=INK, lw=2, label='Median of the 36 runs')], loc='upper left', bbox_to_anchor=(.115, 1.08), ncol=3, frameon=False, fontsize=10, handletextpad=.3)
    save(fig, 'overview')

def conditions():
    order = list(NAMES); fig, ax = plt.subplots(2, 3, figsize=(10.2, 5.6), sharex=True, sharey=True, gridspec_kw=dict(wspace=.1, hspace=.32))
    for i, rate in enumerate(('10', '50')):
        for j, size in enumerate(('16', '64', '128')):
            x = ax[i][j]
            for y, t in enumerate(order):
                r = [r for r in RUNS[t] if r['mode'] == 'normal' and r['requested_rate'] == rate and r['payload_bytes'] == size]
                m, p = med(r, 'median_ms'), med(r, 'p95_ms'); c = SOFT if t == 'usb' else NORMAL
                x.plot([m, p], [y, y], color=c, lw=3, alpha=.35, solid_capstyle='round'); x.scatter([m], [y], s=46, color=c, zorder=3, ec='white', lw=.8); x.scatter([p], [y], s=44, marker='|', color=c, lw=2, zorder=3)
                x.text(*((p * 1.13, y) if t == 'usb' else (m, y - .27)), f'{m:.1f}', ha='left' if t == 'usb' else 'center', va='center' if t == 'usb' else 'bottom', fontsize=8.5, color=INK)
            logms(x, 3.8, 420, [5, 10, 30, 100, 300]); x.set_ylim(5.55, -.75); x.set_yticks(range(6), [NAMES[t] for t in order]); bare(x); x.axhline(4.5, color=SOFT, lw=.8, ls=(0, (3, 3)))
            x.tick_params(axis='y', labelsize=10, colors=INK); title(x, f'{size} bytes, {rate} messages/s')
    fig.supxlabel('Round trip, ms (log scale)', fontsize=10, color=SOFT, y=.03)
    fig.legend(handles=[Line2D([], [], marker='o', ls='', ms=7, color=NORMAL, label='Median'), Line2D([], [], marker='|', ls='', ms=9, mew=2, color=NORMAL, label='95th percentile'), Line2D([], [], marker='o', ls='', ms=7, color=SOFT, label='USB serial: wired, to ESP32 A')], loc='upper left', bbox_to_anchor=(.115, 1.0), ncol=3, frameon=False, handletextpad=.3)
    save(fig, 'conditions')

def pooled(t, mode='normal'):
    f = (USB if t == 'usb' else CMP / t) / 'measurements.csv'
    return [float(r['rtt_ms']) if r['rtt_ms'] else None for r in rows(f) if r['mode'] == mode]
def distribution():
    fig, x = plt.subplots(figsize=(10.2, 3.9)); at = {}
    for t in NAMES:
        v = pooled(t); n = len(v); v = sorted(k for k in v if k is not None)
        x.plot(v, [100 * (i + 1) / n for i in range(len(v))], color=COL[t], lw=2.2 if t != 'usb' else 1.8, ls='-' if t != 'usb' else (0, (4, 2)))
        at[t] = v[n // 2]
    bare(x, 'both'); logms(x, 3, 12000, [3, 5, 10, 20, 50, 100, 300, 1000, 3000, 10000]); x.set_ylim(0, 101); x.set_ylabel('% of all requests answered'); x.set_xlabel('Round trip, ms (log scale)')
    x.axvline(1000, color=SOFT, lw=1, ls=(0, (3, 3))); x.text(1040, 6, '1 s deadline', color=SOFT, fontsize=9.5)
    x.legend(handles=[Line2D([], [], color=COL[t], lw=2.4, ls='-' if t != 'usb' else (0, (4, 2)), label=f'{NAMES[t]}   (half within {at[t]:.1f} ms)') for t in sorted(NAMES, key=at.get)], loc='lower right', bbox_to_anchor=(.995, .12), fontsize=10, facecolor='white', edgecolor='none', framealpha=1)
    save(fig, 'distribution')

def variability():
    order = list(NAMES); fig, (a, b, c) = plt.subplots(1, 3, figsize=(10.2, 3.3), sharey=True, gridspec_kw=dict(wspace=.18))
    for ax, k, lab in ((a, 'p95_ms', '95th percentile'), (b, 'stddev_ms', 'Standard deviation'), (c, 'jitter_ms', 'Jitter')):
        v = [med([r for r in RUNS[t] if r['mode'] == 'normal'], k) for t in order]
        ax.barh(range(6), v, height=.55, color=[SOFT if t == 'usb' else NORMAL for t in order])
        for y, q in enumerate(v): ax.text(q + max(v) * .02, y, f'{q:.1f}' if q >= 1 else f'{q:.2f}', va='center', fontsize=9.5, fontweight=500)
        bare(ax); ax.set_ylim(5.5, -.5); ax.set_xlim(0, max(v) * 1.15); ax.set_yticks(range(6), [NAMES[t] for t in order]); ax.tick_params(axis='y', labelsize=10.5, colors=INK); title(ax, lab); ax.set_xlabel('ms, median of 18 normal runs')
    save(fig, 'variability')

def goodput():
    order = list(NAMES); fig, ax = plt.subplots(1, 3, figsize=(10.2, 3.2), sharey=True, gridspec_kw=dict(wspace=.12))
    for x, size in zip(ax, (16, 64, 128)):
        for y, t in enumerate(order):
            for m, d in (('normal', -.15), ('fault', .15)):
                r = [r for r in RUNS[t] if r['mode'] == m and r['requested_rate'] == '50' and r['payload_bytes'] == str(size)]
                x.scatter([F(q, 'goodput_bytes_s') for q in r], [y + d] * 3, s=30, color=NORMAL if m == 'normal' else FAULT, ec='white', lw=.6, zorder=3, alpha=.85)
        x.axvline(size * 50, color=INK, lw=1.4, ls=(0, (3, 2))); x.set_xlim(size * 50 * .38, size * 50 * 1.08); bare(x); x.set_ylim(5.5, -.5); x.set_yticks(range(6), [NAMES[t] for t in order]); x.tick_params(axis='y', labelsize=10.5, colors=INK)
        x.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:,.0f}')); title(x, f'{size} bytes'); x.set_xlabel('Goodput, bytes/s')
    fig.legend(handles=MODES + [Line2D([], [], color=INK, lw=1.4, ls=(0, (3, 2)), label='Payload × 50 messages/s')], loc='upper left', bbox_to_anchor=(.115, 1.1), ncol=3, frameon=False, handletextpad=.4)
    save(fig, 'goodput')

def interruption():
    def worst(t):
        r = min((r for r in RUNS[t] if r['mode'] == 'normal'), key=lambda r: F(r, 'intact_success_pct')); return r['test_id'], r
    fig, ax = plt.subplots(1, 3, figsize=(10.2, 3.3), sharey=True, gridspec_kw=dict(wspace=.1)); info = {}
    for x, t in zip(ax, ('udp', 'modbus-tcp', 'mqtt-q1')):
        tid, r = worst(t); m = [q for q in rows(CMP / t / 'measurements.csv') if q['test_id'] == tid]; t0 = int(m[0]['send_ns'])
        ok = [(int(q['send_ns']) - t0, float(q['rtt_ms'])) for q in m if q['rtt_ms']]; no = [(int(q['send_ns']) - t0) / 1e9 for q in m if not q['rtt_ms']]
        x.scatter([a / 1e9 for a, _ in ok], [b for _, b in ok], s=9, color=NORMAL, zorder=3, lw=0)
        x.scatter(no, [16000] * len(no), marker='x', s=22, color='#b9301f', lw=1.3, zorder=3); x.axhline(1000, color=SOFT, lw=1, ls=(0, (3, 3)))
        x.set_yscale('log'); x.set_ylim(3, 26000); x.yaxis.set_major_locator(FixedLocator([10, 100, 1000, 10000])); x.yaxis.set_minor_locator(NullLocator()); x.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f'{v:,.0f}'))
        bare(x, 'y'); title(x, f"{NAMES[t]}, {r['payload_bytes']} B, {r['requested_rate']}/s"); x.set_xlabel('Time in the run, s')
        info[t] = dict(on_time=r['intact_valid'], sent=r['intact_sent'], late=r['late'], unanswered=r['unanswered'], pct=r['intact_success_pct'], worst_ms=max(b for _, b in ok), run=[r['payload_bytes'], r['requested_rate'], r['repeat']])
    ax[0].set_ylabel('Round trip, ms (log scale)')
    fig.legend(handles=[Line2D([], [], marker='o', ls='', ms=5, color=NORMAL, label='Reply'), Line2D([], [], marker='x', ls='', ms=6, mew=1.4, color='#b9301f', label='Never answered'), Line2D([], [], color=SOFT, lw=1, ls=(0, (3, 3)), label='1 s deadline')], loc='upper left', bbox_to_anchor=(.115, 1.1), ncol=3, frameon=False, handletextpad=.4)
    print(json.dumps(info)); save(fig, 'interruption')

def recovery():
    order = list(NAMES); fig, x = plt.subplots(figsize=(10.2, 2.9)); dots(x, order, 'recovery_s', ('fault',)); x.set_xlim(.22, 2); bare(x); x.set_xlabel('Seconds from the disconnect to the first correct reply (planned pause: 0.25 s)')
    x.axvline(.25, color=INK, lw=1.2, ls=(0, (3, 2)))
    for y, t in enumerate(order):
        v = [F(r, 'recovery_s') for r in RUNS[t] if r['recovery_s']]; x.text(1.01, y, f'{st.median(v):.2f} s median, {max(v):.2f} s slowest', transform=x.get_yaxis_transform(), va='center', fontsize=9.5)
    save(fig, 'recovery')

def batch(ax, folder, bid, note):
    ev = [json.loads(l) for l in open(f'logs/milestone2/{folder}/gateway/events.jsonl', encoding='utf-8') if str(bid) in l]
    # The Start command has no batch number, so time starts at the first part.
    t0 = next(e for e in ev if e['event'] == 'part_queued')['monotonic_ns']; T = lambda e: (e['monotonic_ns'] - t0) / 1e9
    q, d, n, m = [], [], 0, 0
    for e in ev:
        if e['event'] == 'part_queued': n += 1; q.append((T(e), n))
        if e['event'] == 'inspection_completed': m += 1; d.append((T(e), m))
    ax.step(*zip(*q), where='post', color=NORMAL, lw=2.2); ax.step(*zip(*d), where='post', color=COL['tcp'], lw=2.2)
    bare(ax, 'both'); title(ax, note); ax.set_xlabel('Seconds since the first part'); return ev, T, q, d
def batches():
    fig, (a, b) = plt.subplots(1, 2, figsize=(10.2, 3.6), gridspec_kw=dict(wspace=.18, width_ratios=[1.6, 1]))
    ev, T, q, d = batch(a, 'batch-continue-20261224', 3028459807, 'B restarts: the batch waits, then continues')
    f = next(T(e) for e in ev if e['event'] == 'fault'); c = next(T(e) for e in ev if e['event'] == 'batch_continued')
    a.axvspan(f, c, color='#f3d3cd', zorder=0, lw=0); a.text((f + c) / 2, 47, f'Fault, {c-f:.1f} s\nA is paused', ha='center', va='top', fontsize=10)
    a.set_ylabel('Parts'); a.set_ylim(0, 52)
    ev, T, q2, d2 = batch(b, 'batch-continue-20261224', 3340549925, 'A is faster than B: the queue fills')
    f2 = next(T(e) for e in ev if e['event'] == 'fault'); b.axvline(f2, color='#b9301f', lw=2); b.set_ylim(0, 23); b.set_xlim(-.3, f2 + .6)
    b.text(f2 - .15, 22.6, 'Fault: queue full', ha='right', va='top', color='#b9301f', fontsize=10, fontweight=600); b.annotate('', (f2 - .3, 8.2), (f2 - .3, 18.8), arrowprops=dict(arrowstyle='<->', color=INK, lw=1)); b.text(f2 - .5, 11.4, '10 waiting,\n1 in B', ha='right', va='center', fontsize=9.5)
    fig.legend(handles=[Line2D([], [], color=NORMAL, lw=2.4, label='Parts made by A'), Line2D([], [], color=COL['tcp'], lw=2.4, label='Parts inspected by B')], loc='upper left', bbox_to_anchor=(.115, 1.09), ncol=2, frameon=False)
    print('batches', f, c, len(q), len(d), f2, len(q2), len(d2)); save(fig, 'batches')

overview(); conditions(); distribution(); variability(); goodput(); interruption(); recovery(); batches()
