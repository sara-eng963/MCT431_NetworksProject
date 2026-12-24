"""Serial benchmark harness against a simulated station A."""
import sys
import threading
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import analyze_tcp
import benchmark_serial
import benchmark_tcp
from protocol import SlipDecoder, decode_atr, encode_atr, slip_encode


class FakeStation:
    """Echoes valid benchmark records, like benchmark.c, with a status frame first."""
    def __init__(self, silent=False):
        self.silent = silent
        self.decoder = SlipDecoder()
        self.lock = threading.Lock()
        self.ready = threading.Event()
        self.output = bytearray(b'noise' + slip_encode(encode_atr(b'\x01' + bytes(17), 3)))

    @property
    def in_waiting(self):
        return len(self.output)

    def read(self, size):
        if not self.output:
            self.ready.wait(0.002)
        with self.lock:
            data = bytes(self.output[:size])
            del self.output[:size]
            self.ready.clear()
        return data

    def write(self, wire):
        for frame in self.decoder.feed(wire):
            try:
                test_id, seq, payload = decode_atr(frame)
            except ValueError:
                continue
            if self.silent or not test_id or payload != bytes((seq + i) % 256 for i in range(len(payload))):
                continue
            with self.lock:
                self.output += slip_encode(frame)
                self.ready.set()
        return len(wire)

    def close(self):
        pass


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setattr(benchmark_tcp, 'DEADLINE_NS', 500_000_000)
    monkeypatch.setattr(benchmark_tcp, 'PAUSE_NS', 10_000_000)


def run(folder, mode, station=FakeStation):
    opened = []

    def opener(port):
        opened.append(port)
        return station()

    def exchange(*args):
        return benchmark_serial.exchange_serial(*args, opener=opener)

    benchmark_tcp.collect('COMX', folder, 64, 2000, mode, 1, 0xC0DB, 'usb-serial',
                          port='COMX', run_exchange=exchange)
    return opened, *analyze_tcp.analyze(folder)


def test_normal_run_delivers_every_record(tmp_path, fast):
    opened, result, _ = run(tmp_path / 'run', 'normal')
    assert opened == ['COMX']
    assert (result['valid'], result['invalid_replies'], result['duplicate_replies']) == (500, 0, 0)
    assert result['transport'] == 'usb-serial'


def test_fault_run_applies_the_schedule_and_recovers(tmp_path, fast):
    opened, result, rows = run(tmp_path / 'run', 'fault')
    assert opened == ['COMX', 'COMX']
    assert result['unique_sent'] == 499 and result['omitted'] == 1 and result['corrupt_sent'] == 1
    # The reply to 399 may still be in transit when the port closes right after it.
    unanswered = {row['sequence'] for row in rows if row['status'] == 'unanswered'}
    assert {300} <= unanswered <= {300, 399}
    assert result['valid'] == 499 - len(unanswered)
    assert result['duplicate_replies'] == 1
    assert result['recovery_s'] >= 0.01


def test_silent_station_is_an_error_not_a_result(tmp_path, fast):
    with pytest.raises(ConnectionError, match='No replies'):
        run(tmp_path / 'run', 'normal', lambda: FakeStation(silent=True))


def test_status_frames_are_not_counted_as_replies():
    events = []
    stopping = threading.Event()
    station = FakeStation()
    station.output += slip_encode(b'\x00\x07' + bytes(14))
    timer = threading.Timer(0.05, stopping.set)
    timer.start()
    benchmark_serial.receive_serial(station, events, stopping, [])
    assert Counter(kind for _, kind, _, _ in events) == {'station_status': 1, 'rx': 1}
    assert [seq for _, kind, seq, _ in events if kind == 'rx'] == [-1]
