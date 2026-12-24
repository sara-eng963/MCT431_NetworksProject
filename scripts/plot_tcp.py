"""Draw the six workloads from the verified gateway measurements."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator, StrMethodFormatter

from analyze_tcp import aggregate, load_runs, verify_matrix

INK = "#142c40"
MUTED = "#475d70"
COLORS = {"normal": "#087b79", "fault": "#c95428"}
WORKLOADS = [(size, rate) for size in (16, 64, 128) for rate in (10, 50)]


def format_axis(axis, title, units):
    axis.set_title(title, loc="left", fontsize=15, pad=12, color=INK, weight="bold")
    axis.set_ylabel(units, color=MUTED, fontsize=10, labelpad=9)
    labels = [f"{size} B\n{rate}/s" for size, rate in WORKLOADS]
    axis.set_xticks(range(len(labels)), labels)
    axis.set_xlim(-0.55, len(labels) - 0.45)
    axis.yaxis.set_major_locator(MaxNLocator(nbins=5))
    axis.yaxis.set_major_formatter(StrMethodFormatter("{x:,.2f}" if units == "Seconds" else "{x:,.0f}"))
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#dfe7ed", linewidth=0.8)
    axis.tick_params(axis="both", length=0, pad=6, colors=MUTED, labelsize=10)
    for spine in axis.spines.values():
        spine.set_visible(False)


def bars(axis, by_workload, field, number_format):
    for mode, offset in (("normal", -0.2), ("fault", 0.2)):
        values = [by_workload[size, rate, mode][field] for size, rate in WORKLOADS]
        positions = [i + offset for i in range(len(values))]
        series = axis.bar(positions, values, width=0.37, color=COLORS[mode])
        axis.bar_label(series, labels=[format(x, number_format) for x in values],
                       padding=4, fontsize=9, color=INK)
    axis.set_ylim(0, axis.get_ylim()[1] * 1.09)


def chart(trials, conditions, destination):
    transport = trials[0].get("transport", "tcp").upper()
    title = {"MQTT-Q0": "MQTT QoS 0", "MQTT-Q1": "MQTT QoS 1", "MODBUS-TCP": "Modbus TCP",
             "USB-SERIAL": "USB serial"}.get(
        transport, transport)
    indexed = {(row["payload_bytes"], row["requested_rate"], row["mode"]): row for row in conditions}
    fig, axes = plt.subplots(2, 2, figsize=(15.6, 10.4))
    fig.subplots_adjust(left=0.080, right=0.974, top=0.80, bottom=0.14, wspace=0.22, hspace=0.53)
    station = "A" if transport == "USB-SERIAL" else "B"
    fig.text(0.049, 0.926, f"ESP32 {station}    /    {title} benchmark", color=INK, fontsize=25, weight="bold")
    fig.text(0.05, 0.875,
             "Each workload shows payload size and requested messages per second. "
             "Each mode combines three runs of 500 scheduled records.",
             fontsize=12, color=MUTED)
    fig.legend(handles=[Patch(color=COLORS["normal"], label="Normal"),
                        Patch(color=COLORS["fault"], label="Controlled faults")],
               loc="upper right", bbox_to_anchor=(0.974, 0.965), ncol=2,
               frameon=False, fontsize=12, labelcolor=INK)
    format_axis(axes[0, 0], "Replies within one second", "% of unique requests sent")
    bars(axes[0, 0], indexed, "success_pct", ".1f")
    format_axis(axes[0, 1], "95th percentile round-trip time", "Milliseconds")
    bars(axes[0, 1], indexed, "p95_ms", ",.0f")
    format_axis(axes[1, 0], "Goodput", "Unique payload bytes/s")
    bars(axes[1, 0], indexed, "goodput_bytes_s", ",.0f")
    recovery = axes[1, 1]
    recovery_titles = {
        "TCP": "Recovery after TCP disconnect",
        "UDP": "Recovery after UDP socket closure",
        "MODBUS-TCP": "Recovery after Modbus disconnect",
        "USB-SERIAL": "Recovery after closing the COM port",
    }
    format_axis(recovery, recovery_titles.get(transport, "Recovery after MQTT disconnect"), "Seconds")
    for i, (size, rate) in enumerate(WORKLOADS):
        values = [t["recovery_s"] for t in trials if t["mode"] == "fault"
                  and t["payload_bytes"] == size and t["requested_rate"] == rate
                  and t["recovery_s"] is not None]
        if not values:
            recovery.text(i, 0.04, "No reply", transform=recovery.get_xaxis_transform(),
                          ha="center", color=MUTED, fontsize=9)
            continue
        mean = indexed[size, rate, "fault"]["mean_recovery_s"]
        positions = [i - 0.27 + 0.17 * j for j in range(len(values))]
        recovery.scatter(positions, values, s=42, facecolor="white",
                         edgecolor=COLORS["fault"], linewidth=1.5, zorder=3)
        recovery.scatter(i + 0.26, mean, s=55, marker="D", color=COLORS["fault"], zorder=4)
        recovery.annotate(f"{mean:.3f}", (i, max(values)), xytext=(0, 9),
                          textcoords="offset points", ha="center", color=INK, fontsize=10)
    recovery.set_ylim(0, recovery.get_ylim()[1] * 1.14)
    recovery_notes = {
        "TCP": "Recovery spans the 250 ms hold, reconnection and first correct reply.",
        "UDP": "Recovery spans the 250 ms hold, opening a new socket and receiving the first correct reply.",
        "MODBUS-TCP": "Recovery spans the 250 ms hold, reconnection and the first validated register read.",
        "USB-SERIAL": "Recovery spans the 250 ms hold, reopening the COM port and the first correct reply.",
    }
    recovery_note = recovery_notes.get(
        transport, "Recovery includes the 250 ms hold, connecting, subscribing, and the first valid reply.")
    fig.text(0.05, 0.059, "RTT and goodput include valid late replies. Duplicates count once. " + recovery_note,
             color=MUTED, fontsize=10.5)
    recovery_caption = (
        "Recovery circles show individual runs with a valid reply. Diamonds and labels show their mean."
        if transport.startswith("MQTT-")
        else "Recovery circles show individual runs. Diamonds and labels show the mean. "
             "The fault runs also omit, duplicate and corrupt one record each."
    )
    fig.text(0.05, 0.031, recovery_caption,
             color=MUTED, fontsize=10.5)
    fig.savefig(destination, dpi=140, facecolor="white")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    trials, rows = load_runs(folder)
    verify_matrix(trials)
    transport = trials[0].get("transport", "tcp")
    chart(trials, aggregate(trials, rows), folder / f"{transport}-comparison.png")


if __name__ == "__main__":
    main()
