import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from benchmark_comparison import NAMES, order, schedule
from benchmark_tcp import matrix


def test_every_protocol_runs_every_condition_once():
    counts = Counter(schedule())
    assert len(counts) == 180 and set(counts.values()) == {1}
    assert set(counts) == {(name, condition) for name in NAMES for condition in matrix()}


def test_order_is_balanced():
    for position in range(5):
        seen = Counter(order(number)[position] for number in range(36))
        assert set(seen) == set(NAMES) and max(seen.values()) - min(seen.values()) <= 2


def test_summary_separates_planned_damage_from_real_losses():
    from plot_comparison import longest_silence, summarize
    assert longest_silence([0, 3_000_000, 1_000_000]) == 2
    common = dict(median_ms=8, p95_ms=20, intact_sent=2, duplicate_replies=0, late=0)
    trials = [dict(common, test_id=1, mode='normal', intact_valid=2, unanswered=0,
                   intact_success_pct=100, recovery_s=None),
              dict(common, test_id=2, mode='fault', intact_valid=1, unanswered=2,
                   intact_success_pct=50, recovery_s=0.3, duplicate_replies=1)]
    records = [dict(test_id=i, receive_ns=t) for i in (1, 2) for t in (0, i * 900_000_000)]
    row = summarize('tcp', trials, records)
    assert row['normal_on_time_pct'] == 100 and row['fault_on_time_pct'] == 50
    # One of the two unanswered records was damaged on purpose.
    assert row['fault_intact_unanswered'] == 1 and row['unplanned_duplicates'] == 0
    assert row['runs_below_99_pct'] == 1 and row['runs_with_1s_silence'] == 1


def test_capture_redaction_keeps_the_packet_length():
    from capture_comparison import redact
    data = b'\x00\x06secret\x00user secret'
    assert redact(data, ['secret']) == b'\x00\x06xxxxxx\x00user xxxxxx'
