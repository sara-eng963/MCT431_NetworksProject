"""Compare the two completed MQTT matrices and chart their measured results."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

from analyze_tcp import aggregate, load_runs, verify_matrix, write_csv
from plot_tcp import INK, MUTED, WORKLOADS, format_axis

COLORS = {0: "#007a75", 1: "#a94626"}


def comparison(root):
    all_conditions = {}
    for qos in (0, 1):
        trials, records = load_runs(root / f"qos{qos}")
        verify_matrix(trials)
        if {trial["transport"] for trial in trials} != {f"mqtt-q{qos}"}:
            raise ValueError(f"Expected valid MQTT QoS {qos} trials.")
        all_conditions[qos] = {
            (r["payload_bytes"], r["requested_rate"], r["mode"]): r
            for r in aggregate(trials, records)
        }
    rows = []
    for size, rate in WORKLOADS:
        for mode in ("normal", "fault"):
            row = dict(payload_bytes=size, requested_rate=rate, mode=mode)
            for qos in (0, 1):
                result = all_conditions[qos][size, rate, mode]
                for metric in ("success_pct", "intact_success_pct", "goodput_bytes_s",
                               "p95_ms", "median_ms", "mean_recovery_s",
                               "achieved_messages_s", "unanswered", "late",
                               "duplicate_replies", "stale_replies", "recovered"):
                    row[f"qos{qos}_{metric}"] = result[metric]
            rows.append(row)
    return all_conditions, rows


def report_chart(conditions, target):
    fig, axes = plt.subplots(2, 2, figsize=(15.6, 10))
    fig.subplots_adjust(left=0.080, right=0.973, top=0.79, bottom=0.13, wspace=0.23, hspace=0.53)
    fig.text(0.05, 0.93, "ESP32 B    /    MQTT QoS comparison", color=INK, fontsize=25, weight="bold")
    fig.text(0.05, 0.878, "Six workloads. Each line combines three 500-message runs per workload.",
             color=MUTED, fontsize=12)
    series = [
        Line2D([0], [0], color=COLORS[qos], marker="o", linestyle=style,
               label=f"QoS {qos} · {label}")
        for qos in (0, 1)
        for style, label in (("-", "Normal"), ("--", "Faults"))
    ]
    fig.legend(handles=series, loc="upper right", bbox_to_anchor=(0.973, 0.853),
               ncol=4, frameon=False, fontsize=11, labelcolor=INK)
    panels = (
        (axes[0, 0], "Replies within one second", "% of unique requests sent", "success_pct"),
        (axes[0, 1], "95th percentile round-trip time", "Milliseconds", "p95_ms"),
        (axes[1, 0], "Goodput", "Unique payload bytes/s", "goodput_bytes_s"),
        (axes[1, 1], "Mean recovery after disconnect", "Seconds", "mean_recovery_s"),
    )
    for axis, title, units, metric in panels:
        format_axis(axis, title, units)
        for qos in (0, 1):
            for mode in (("fault",) if metric == "mean_recovery_s" else ("normal", "fault")):
                y = [conditions[qos][size, rate, mode][metric] for size, rate in WORKLOADS]
                axis.plot(range(len(y)), y, color=COLORS[qos], linewidth=2, marker="o",
                          markersize=6, linestyle="-" if mode == "normal" else "--")
        if metric == "success_pct":
            axis.set_ylim(0, 105)
        else:
            axis.set_ylim(bottom=0)
    fig.text(0.05, 0.055, "RTT uses the ESP32 application reply. Goodput counts unique valid payload bytes, including late replies.",
             color=MUTED, fontsize=10.5)
    fig.text(0.05, 0.030, "Recovery includes the 250 ms hold, MQTT connection, subscription, and first valid reply.",
             color=MUTED, fontsize=10.5)
    fig.savefig(target, dpi=140, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    conditions, rows = comparison(args.folder)
    write_csv(args.folder / "qos-comparison.csv", rows)
    report_chart(conditions, args.folder / "qos-comparison.png")


if __name__ == "__main__":
    main()
