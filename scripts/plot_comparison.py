"""Summarize and draw the same-session comparison of the five protocols on ESP32 B."""
import argparse
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

from analyze_tcp import load_runs, verify_matrix, write_csv

INK = "#142c40"
MUTED = "#475d70"
COLORS = {"normal": "#008a7a", "fault": "#c95428"}
NAMES = {"tcp": "TCP", "udp": "UDP", "mqtt-q0": "MQTT QoS 0", "mqtt-q1": "MQTT QoS 1",
         "modbus-tcp": "Modbus TCP"}
OUTAGE_MS = 1000


def longest_silence(times):
    """Longest gap between correct replies in one run, in milliseconds."""
    ordered = sorted(times)
    return max(b - a for a, b in zip(ordered, ordered[1:])) / 1e6


def summarize(transport, trials, records):
    replies = defaultdict(list)
    for row in records:
        if row["receive_ns"] is not None:
            replies[row["test_id"]].append(row["receive_ns"])
    silent = [t for t in trials if longest_silence(replies[t["test_id"]]) > OUTAGE_MS]
    row = dict(transport=transport, runs=len(trials),
               median_of_run_medians_ms=statistics.median(t["median_ms"] for t in trials),
               median_of_run_p95_ms=statistics.median(t["p95_ms"] for t in trials))
    for mode in COLORS:
        chosen = [t for t in trials if t["mode"] == mode]
        sent = sum(t["intact_sent"] for t in chosen)
        valid = sum(t["intact_valid"] for t in chosen)
        row.update({f"{mode}_intact_sent": sent, f"{mode}_on_time": valid,
                    f"{mode}_on_time_pct": 100 * valid / sent,
                    f"{mode}_late": sum(t["late"] for t in chosen),
                    # The damaged record in each fault run is meant to go unanswered.
                    f"{mode}_intact_unanswered": sum(t["unanswered"] for t in chosen)
                    - (len(chosen) if mode == "fault" else 0)})
    recovery = [t["recovery_s"] for t in trials if t["recovery_s"] is not None]
    row.update(runs_below_99_pct=sum(t["intact_success_pct"] < 99 for t in trials),
               runs_with_1s_silence=len(silent),
               unplanned_duplicates=sum(t["duplicate_replies"] for t in trials)
               - sum(t["mode"] == "fault" for t in trials),
               recovered=len(recovery), median_recovery_s=statistics.median(recovery),
               max_recovery_s=max(recovery))
    return row


def strip(axis, trials, field, modes, median=True):
    for row, runs in enumerate(trials.values()):
        for mode in modes:
            values = [t[field] for t in runs if t["mode"] == mode and t[field] is not None]
            centre = row + (0 if len(modes) == 1 else -0.17 if mode == "normal" else 0.17)
            heights = [centre + 0.028 * (i % 5 - 2) for i in range(len(values))]
            axis.scatter(values, heights, s=44, color=COLORS[mode], alpha=0.75,
                         edgecolor="white", linewidth=0.9, zorder=3)
        if median:
            middle = statistics.median(t[field] for t in runs if t[field] is not None)
            axis.plot([middle] * 2, [row - 0.34, row + 0.34], color=INK, linewidth=2, zorder=4)


def style(axis, title, units):
    axis.set_title(title, loc="left", fontsize=14, pad=30, color=INK, weight="bold")
    axis.set_xlabel(units, color=MUTED, fontsize=10.5, labelpad=8)
    axis.set_ylim(4.6, -0.6)
    axis.set_axisbelow(True)
    axis.grid(axis="x", color="#dfe7ed", linewidth=0.8)
    axis.tick_params(axis="both", length=0, pad=6, colors=MUTED, labelsize=10)
    for spine in axis.spines.values():
        spine.set_visible(False)


def values_column(axis, heading, labels):
    axis.text(1.03, 1.02, heading, transform=axis.transAxes, fontsize=9.5, color=MUTED, va="bottom")
    for row, label in enumerate(labels):
        axis.text(1.03, row, label, transform=axis.get_yaxis_transform(), va="center",
                  fontsize=11, color=INK)


def chart(trials, summary, destination):
    fig, axes = plt.subplots(1, 3, figsize=(16.4, 7.4), sharey=True)
    fig.subplots_adjust(left=0.092, right=0.94, top=0.73, bottom=0.225, wspace=0.46)
    fig.text(0.02, 0.925, "Five protocols, same board, same session", color=INK, fontsize=23, weight="bold")
    fig.text(0.02, 0.872, "ESP32 B over Wi-Fi. Each dot is one run of 500 scheduled records; "
             "36 runs per protocol, rotated so each condition was measured back to back.",
             fontsize=11.5, color=MUTED)
    dot = dict(marker="o", linestyle="", markersize=8)
    fig.legend(handles=[Line2D([], [], color=COLORS["normal"], label="Normal run", **dot),
                        Line2D([], [], color=COLORS["fault"], label="Controlled-fault run", **dot),
                        Line2D([], [], color=INK, linewidth=2, label="Median of the runs")],
               loc="upper right", bbox_to_anchor=(0.985, 0.975), ncol=3, frameon=False,
               fontsize=11, labelcolor=INK)

    delay, on_time, recovery = axes
    style(delay, "Typical reply time", "Median round trip per run, ms (log scale)")
    delay.set_xscale("log")
    delay.set_xlim(3.5, 1100)
    delay.xaxis.set_major_locator(FixedLocator([5, 10, 30, 100, 300, 1000]))
    delay.xaxis.set_minor_locator(NullLocator())
    delay.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}"))
    strip(delay, trials, "median_ms", COLORS)
    delay.set_yticks(range(5), [NAMES[t] for t in trials])
    delay.tick_params(axis="y", labelsize=12, colors=INK)
    values_column(delay, "Median", [f"{s['median_of_run_medians_ms']:.1f} ms" for s in summary])

    style(on_time, "Correct replies within one second", "% of undamaged records sent, per run")
    on_time.set_xlim(45, 101.5)
    strip(on_time, trials, "intact_success_pct", COLORS, median=False)
    values_column(on_time, "Normal / fault, all runs",
                  [f"{s['normal_on_time_pct']:.2f} / {s['fault_on_time_pct']:.2f}" for s in summary])

    style(recovery, "Recovery after a disconnect", "Seconds, including the planned 0.25 s hold")
    recovery.set_xlim(0, 2)
    strip(recovery, trials, "recovery_s", ["fault"])
    values_column(recovery, "Median", [f"{s['median_recovery_s']:.2f} s" for s in summary])

    fig.text(0.02, 0.072, "Short link interruptions hit whichever protocol was running and explain most runs far from the "
             "rest, so small differences in the middle panel are not protocol effects.",
             color=MUTED, fontsize=10.5)
    fig.text(0.02, 0.036, "The middle panel leaves out the one record per fault run that is damaged on purpose. "
             "USB serial is a wired link to ESP32 A and is reported separately.",
             color=MUTED, fontsize=10.5)
    fig.savefig(destination, dpi=140, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    trials, summary = {}, []
    for transport in NAMES:
        runs, records = load_runs(folder / transport)
        verify_matrix(runs)
        trials[transport] = runs
        summary.append(summarize(transport, runs, records))
    write_csv(folder / "summary.csv", summary)
    chart(trials, summary, folder / "protocol-comparison.png")
    for row in summary:
        print(row)


if __name__ == "__main__":
    main()
