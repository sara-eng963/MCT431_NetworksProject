"""Mode selection and benchmark trials started by the operator."""
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import benchmark_run
import benchmark_serial
import benchmark_tcp
from benchmark_mode import PROTOCOLS, BenchmarkMode, BenchmarkRequest
from server import create_app
from system import ProductionSystem
from test_serial_benchmark import FakeStation
from test_system import Inspector, Source, configure, wait

RESULT = {'sent': 500, 'on_time': 499, 'late': 1, 'lost': 0, 'median_ms': 7.5}
# Stands in for benchmark_run.py, so no board or waiting is needed.
FAKE = '''
import json, sys, time
arguments = dict(item[2:].split("=", 1) for item in sys.argv[1:])
print(json.dumps({"sent": 250, "replies": 249}), flush=True)
if arguments["rate"] == "10": time.sleep(30)
if arguments["protocol"] == "udp": print(json.dumps({"error": "No replies"})); sys.exit(1)
if arguments["protocol"] == "tcp" and arguments["size"] == "16": raise RuntimeError("unexpected")
print(json.dumps({"result": %r}))
''' % RESULT


@pytest.fixture
def system(tmp_path):
    instance = ProductionSystem(tmp_path, Source, Inspector)
    instance.connect('COM7', '127.0.0.1')
    yield instance
    instance.close()


@pytest.fixture
def benchmark(system):
    instance = BenchmarkMode(system, [sys.executable, '-c', FAKE.replace("'", '"')])
    yield instance
    instance.close()


def request(protocol='tcp', **values):
    return BenchmarkRequest(**{'protocol': protocol, 'serial_port': 'COM7', 'host': '127.0.0.1', **values})


def finish(benchmark):
    benchmark.thread.join(timeout=20)
    assert not benchmark.active
    return benchmark.snapshot()['results']


def test_benchmark_mode_releases_both_stations_and_blocks_production(system, benchmark):
    source, inspector = system.source, system.inspector
    benchmark.switch('benchmark')
    assert not source.gateway.running and not inspector.running
    assert system.snapshot()['mode'] == 'benchmark' and not system.connected
    with pytest.raises(ValueError, match='Production mode'):
        configure(system)
    with pytest.raises(ValueError, match='Production mode'):
        system.connect('COM7', '127.0.0.1')
    benchmark.switch('production')
    system.connect('COM7', '127.0.0.1')
    configure(system)


def test_mode_cannot_change_during_a_batch(system, benchmark):
    configure(system)
    system.command('start')
    for action in (None, 'pause'):
        if action:
            system.command(action)
        with pytest.raises(ValueError, match='Stop the batch'):
            benchmark.switch('benchmark')
    assert system.mode == 'production' and system.connected


def test_connected_fault_must_be_cleared_first(system, benchmark):
    system.set_fault('Inspector status is stale')
    with pytest.raises(ValueError, match='Press Stop'):
        benchmark.switch('benchmark')
    with pytest.raises(ValueError, match='Send Stop to clear it'):
        configure(system)
    system.command('stop')
    benchmark.switch('benchmark')


def test_benchmark_needs_its_mode_and_the_right_address(system, benchmark):
    with pytest.raises(ValueError, match='Benchmarking mode'):
        benchmark.start(request())
    benchmark.switch('benchmark')
    with pytest.raises(ValueError, match='ESP32 B'):
        benchmark.start(request(host=''))
    with pytest.raises(ValueError, match='ESP32 A'):
        benchmark.start(request('all', serial_port=''))


def test_all_protocols_run_in_turn_and_one_failure_does_not_end_the_rest(system, benchmark):
    benchmark.switch('benchmark')
    benchmark.start(request('all'))
    with pytest.raises(ValueError, match='already running'):
        benchmark.start(request())
    with pytest.raises(ValueError, match='Stop the benchmark'):
        benchmark.switch('production')
    results = finish(benchmark)
    assert [row['protocol'] for row in results] == list(PROTOCOLS)
    assert [row['status'] for row in results] == ['completed', 'completed', 'failed'] + ['completed'] * 3
    assert results[1]['on_time'] == 499 and results[2]['error'] == 'No replies'
    kinds = [item['event'] for item in system.snapshot()['events']]
    assert kinds.count('benchmark_completed') == 5 and kinds.count('benchmark_failed') == 1


def test_crashed_trial_is_a_failure_not_a_result(benchmark):
    benchmark.switch('benchmark')
    benchmark.start(request(payload_bytes=16))
    row, = finish(benchmark)
    assert row['status'] == 'failed' and 'unexpected' in row['error'] and 'on_time' not in row


def test_stop_ends_the_running_trial_and_skips_the_rest(benchmark):
    benchmark.switch('benchmark')
    benchmark.start(request('all', rate=10))
    wait(lambda: (benchmark.snapshot()['current'] or {}).get('sent') == 250)
    process = benchmark.process
    benchmark.stop()
    row, = finish(benchmark)
    assert row['status'] == 'stopped' and process.poll() is not None
    benchmark.switch('production')


def test_http_mode_selection_and_logged_refusals(system, benchmark):
    with TestClient(create_app(system, benchmark=benchmark)) as client:
        assert client.post('/api/benchmark/start', json={'protocol': 'tcp', 'host': 'x'}).status_code == 409
        assert client.post('/api/mode', json={'mode': 'other'}).status_code == 422
        assert client.post('/api/mode', json={'mode': 'benchmark'}).json()['mode'] == 'benchmark'
        assert client.post('/api/benchmark/start', json={'protocol': 'tcp', 'host': 'x', 'rate': 7}).status_code == 422
        assert client.post('/api/benchmark/start', json={'protocol': 'tcp', 'host': 'x'}).status_code == 200
        finish(benchmark)
        with client.websocket_connect('/ws/status') as ws:
            assert ws.receive_json()['benchmark']['results'][0]['status'] == 'completed'
        assert client.post('/api/benchmark/stop').status_code == 409
    rejected = [item for item in system.snapshot()['events'] if item['event'] == 'command_rejected']
    assert len(rejected) == 4


def test_real_trial_saves_raw_data_and_a_matching_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(benchmark_tcp, 'DEADLINE_NS', 500_000_000)
    monkeypatch.setattr(benchmark_tcp, 'PAUSE_NS', 10_000_000)

    def exchange(*args):
        return benchmark_serial.exchange_serial(*args, opener=lambda port: FakeStation())
    monkeypatch.setattr(benchmark_run, 'exchange_serial', exchange)
    folder = tmp_path / 'trial'
    result = benchmark_run.run_one('usb-serial', 64, 2000, 'fault', folder, serial_port='COMX')
    # 100 is skipped and 300 is corrupted; the reply to 399 may be cut off by the disconnect.
    assert result['sent'] == 498 and result['on_time'] + result['lost'] == 498 and result['lost'] <= 1
    assert result['duplicates'] == 1 and result['recovery_s'] >= .01
    assert {path.name for path in folder.iterdir()} == {'events.csv', 'run.json', 'measurements.csv', 'summary.json'}
    assert json.loads((folder / 'summary.json').read_text())['test_id'] == result['test_id']


def test_errors_name_the_likely_cause():
    assert 'broker is not running' in benchmark_run.explain(ConnectionRefusedError(), 'mqtt-q0')
    assert 'ESP32 A' in benchmark_run.explain(ConnectionError('No replies recorded'), 'usb-serial')
    assert 'ESP32 B' in benchmark_run.explain(TimeoutError('timed out'), 'tcp')
