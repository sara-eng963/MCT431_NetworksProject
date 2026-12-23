"""Verify benchmark records and write per-request, per-run and condition CSVs."""
import argparse
import csv
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from benchmark_tcp import COUNT, corrupt_payload, matrix, request
from protocol import decode_atr


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def latency_metrics(rtts):
    if not rtts:
        raise ValueError("No valid on-time replies to measure")
    changes = [abs(b - a) for a, b in zip(rtts, rtts[1:])]
    return dict(mean_ms=statistics.mean(rtts), median_ms=statistics.median(rtts),
                p95_ms=sorted(rtts)[math.ceil(len(rtts) * 0.95) - 1],
                stddev_ms=statistics.pstdev(rtts),
                jitter_ms=statistics.mean(changes) if changes else None)


def analyze(folder):
    meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    if "error" in meta or meta["slots"] != COUNT:
        raise ValueError(f"Incomplete trial in {folder}")
    with (folder / "events.csv").open(encoding="utf-8", newline="") as csvfile:
        events = list(csv.DictReader(csvfile))
    attrs = {key: meta[key] for key in ("test_id", "mode", "payload_bytes", "requested_rate", "repeat")}
    transport = meta.get("transport", "tcp")
    prefix_bytes = 2 if transport == "tcp" else 0
    expected = [request(meta["test_id"], seq, meta["payload_bytes"], transport) for seq in range(COUNT)]
    deadline_ns = meta["deadline_ms"] * 1_000_000
    fault = meta["mode"] == "fault"
    sent = {}
    replies = {}
    duplicates = Counter()
    out_of_order = set()
    highest = -1
    invalid = 0
    stale = 0
    injected = []
    cut = reconnected = first_after = None
    wire_sends = []

    for event in events:
        seq = int(event["sequence"])
        when = int(event["monotonic_ns"])
        kind = event["event"]
        frame = bytes.fromhex(event["frame_hex"])
        if kind == "disconnect":
            cut = when
            injected.append((seq, kind))
        elif kind == "connected" and cut is not None:
            reconnected = when
        elif kind == "omit":
            injected.append((seq, kind))
        elif kind.startswith("tx"):
            wire_sends.append(when)
            original = expected[seq]
            if kind != "tx":
                injected.append((seq, kind))
            if kind == "tx_corrupt":
                original = corrupt_payload(original, transport)
            if frame != original:
                raise ValueError(f"Invalid outgoing bytes in {folder} at {seq}")
            if kind != "tx_duplicate":
                if seq in sent:
                    raise ValueError(f"Unexpected repeated send in {folder} at {seq}")
                sent[seq] = when
        elif kind == "rx":
            try:
                reply_test_id, _, _ = decode_atr(frame[prefix_bytes:])
            except ValueError:
                invalid += 1
                continue
            if transport.startswith("mqtt-") and reply_test_id != meta["test_id"]:
                stale += 1
                continue
            if seq not in sent or frame != expected[seq]:
                invalid += 1
                continue
            if seq in replies:
                duplicates[seq] += 1
                continue
            if seq < highest:
                out_of_order.add(seq)
            highest = max(seq, highest)
            replies[seq] = when
            if reconnected is not None and seq >= 400 and first_after is None:
                first_after = when

    plan = [(100, "omit"), (200, "tx_duplicate"), (300, "tx_corrupt"), (400, "disconnect")]
    planned_ids = set(range(COUNT)) - ({100} if fault else set())
    if injected != (plan if fault else []) or set(sent) != planned_ids or len(wire_sends) != COUNT:
        raise ValueError(f"Unexpected injection schedule or request count in {folder}")
    if fault and reconnected is None:
        raise ValueError(f"Reopening the connection was not recorded in {folder}")

    rows = []
    injections = dict(plan) if fault else {}
    rtts = []
    on_time = []
    end_times = []
    for seq in range(COUNT):
        tx = sent.get(seq)
        rx = replies.get(seq)
        rtt = None
        if tx is None:
            status = "omitted"
        elif rx is None:
            status = "unanswered"
            end_times.append(tx + deadline_ns)
        else:
            rtt = (rx - tx) / 1e6
            if rtt < 0:
                raise ValueError(f"Invalid timing in {folder} at {seq}")
            status = "late" if rx - tx > deadline_ns else "valid"
            rtts.append(rtt)
            if status == "valid":
                on_time.append(rtt)
            end_times.append(rx)
        rows.append(dict(**attrs, sequence=seq, send_ns=tx, receive_ns=rx, rtt_ms=rtt,
                         status=status, duplicate_replies=duplicates[seq],
                         out_of_order=int(seq in out_of_order),
                         injection=injections.get(seq, "")))

    statuses = Counter(row["status"] for row in rows)
    valid = statuses["valid"]
    elapsed = (max(end_times) - wire_sends[0]) / 1e9
    actual_rate = (len(wire_sends) - 1) * 1e9 / (wire_sends[-1] - wire_sends[0])
    eligible = len(sent) - int(fault)
    eligible_valid = valid - int(fault and rows[300]["status"] == "valid")
    summary = dict(
        **attrs, started_utc=meta["started_utc"], host=meta["host"],
        wire_sends=len(wire_sends), achieved_messages_s=actual_rate,
        deadline_ms=meta["deadline_ms"], unique_sent=len(sent), valid=valid,
        success_pct=100 * valid / len(sent), scheduled_success_pct=100 * valid / COUNT,
        intact_sent=eligible, intact_valid=eligible_valid,
        intact_success_pct=100 * eligible_valid / eligible,
        goodput_bytes_s=len(replies) * meta["payload_bytes"] / elapsed,
        goodput_window_s=elapsed, on_time_p95_ms=latency_metrics(on_time)["p95_ms"] if on_time else None,
        **latency_metrics(rtts), omitted=statuses["omitted"], unanswered=statuses["unanswered"],
        missing_sequences=COUNT - len(replies), corrupt_sent=int(fault), invalid_replies=invalid,
        duplicate_replies=sum(duplicates.values()), out_of_order=len(out_of_order),
        late=statuses["late"], recovery_s=(first_after - cut) / 1e9 if first_after is not None else None,
        reconnect_s=(reconnected - cut) / 1e9 if fault else None,
    )
    if transport != "tcp":
        summary["transport"] = transport
    if transport.startswith("mqtt-"):
        summary["stale_replies"] = stale
        summary["recovered"] = int(first_after is not None) if fault else None
    if transport == "modbus-tcp":
        modbus_events = Counter(event["event"] for event in events)
        summary.update(write_acks=modbus_events["modbus_write_ack"],
                       result_reads=modbus_events["modbus_result"],
                       rejected_records=modbus_events["modbus_rejected"],
                       stale_results=modbus_events["modbus_stale"],
                       recovered=int(first_after is not None) if fault else None)
    return summary, rows


def load_runs(root):
    summaries = []
    records = []
    for path in sorted((root / "runs").glob("*/run.json")):
        summary, rows = analyze(path.parent)
        summaries.append(summary)
        records.extend(rows)
    return summaries, records


def verify_matrix(summaries):
    actual = [(s["payload_bytes"], s["requested_rate"], s["mode"], s["repeat"]) for s in summaries]
    if sorted(actual) != sorted(matrix()):
        raise ValueError(f"Expected all 36 conditions and repetitions, found {len(actual)} trials")
    if len({s["test_id"] for s in summaries}) != len(summaries):
        raise ValueError("Test ID reused")
    if len({s["host"] for s in summaries}) != 1:
        raise ValueError("Trials were run on different endpoints")
    if len({s.get("transport", "tcp") for s in summaries}) != 1:
        raise ValueError("Trials used different transports")


def aggregate(summaries, records):
    groups = defaultdict(list)
    for trial in summaries:
        key = (trial["payload_bytes"], trial["requested_rate"], trial["mode"])
        groups[key].append(trial)
    times = defaultdict(list)
    for row in records:
        if row["rtt_ms"] is not None:
            times[row["test_id"]].append(row["rtt_ms"])
    results = []
    for (size, rate, mode), trials in sorted(groups.items()):
        pooled = [t for trial in trials for t in times[trial["test_id"]]]
        latency = latency_metrics(pooled)
        # Compute successive changes only within a run.
        latency["jitter_ms"] = statistics.mean(t["jitter_ms"] for t in trials if t["jitter_ms"] is not None)
        totals = {key: sum(t[key] for t in trials) for key in (
            "wire_sends", "unique_sent", "valid", "intact_sent", "intact_valid",
            "omitted", "unanswered", "missing_sequences", "corrupt_sent",
            "invalid_replies", "duplicate_replies", "out_of_order", "late")}
        if "stale_replies" in trials[0]:
            totals["stale_replies"] = sum(t["stale_replies"] for t in trials)
        if "write_acks" in trials[0]:
            for key in ("write_acks", "result_reads", "rejected_records", "stale_results"):
                totals[key] = sum(t[key] for t in trials)
        if "recovered" in trials[0]:
            totals["recovered"] = sum(t["recovered"] for t in trials) if mode == "fault" else None
        duration = sum(t["goodput_window_s"] for t in trials)
        recovery = [t["recovery_s"] for t in trials if t["recovery_s"] is not None]
        results.append(dict(
            payload_bytes=size, requested_rate=rate, mode=mode, repeats=len(trials),
            achieved_messages_s=statistics.mean(t["achieved_messages_s"] for t in trials),
            **totals, success_pct=100 * totals["valid"] / totals["unique_sent"],
            intact_success_pct=100 * totals["intact_valid"] / totals["intact_sent"],
            goodput_bytes_s=len(pooled) * size / duration, **latency,
            mean_recovery_s=statistics.mean(recovery) if recovery else None,
        ))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    summaries, records = load_runs(folder)
    verify_matrix(summaries)
    conditions = aggregate(summaries, records)
    write_csv(folder / "runs.csv", summaries)
    write_csv(folder / "measurements.csv", records)
    write_csv(folder / "conditions.csv", conditions)
    print(f"Verified {len(summaries)} trials and {len(records)} scheduled records.")


if __name__ == "__main__":
    main()
