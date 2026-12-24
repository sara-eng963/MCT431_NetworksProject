"""Sleep mode: B's rules in C, then how the gateway handles a sleeping or returning B."""
import ctypes
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import system as system_module
from inspection_client import Asleep, InspectionClient
from inspection_protocol import NOTICE, SETTINGS, STATUS
from relay_link import NotSetUp
from server import create_app
from system import ProductionSystem
from test_system import Inspector, Source, configure, wait

BOARD = Path(__file__).resolve().parents[1] / 'Inspection_ESP/main'
NONE, IDLE, SENSOR, NETWORK = range(4)


class Memory(ctypes.Structure):
    _fields_ = [('idle_s', ctypes.c_uint16), ('sensor_failed', ctypes.c_bool), ('failed_joins', ctypes.c_uint8),
                ('last_reason', ctypes.c_uint8)]


class State(ctypes.Structure):
    _fields_ = [(name, ctypes.c_bool) for name in ('wifi', 'gateway', 'settled', 'busy', 'relay', 'resumed', 'on_trial')
                ] + [('wifi_ms', ctypes.c_uint32), ('quiet_ms', ctypes.c_uint32)]


@pytest.fixture(scope='module')
def rules(tmp_path_factory):
    target = tmp_path_factory.mktemp('sleep') / 'sleep.dll'
    subprocess.run([sys.executable, '-m', 'ziglang', 'cc', '-shared', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    BOARD / 'sleep_rules.c', '-o', target], check=True)
    library = ctypes.CDLL(str(target))
    library.sleep_apply.restype = ctypes.c_bool

    def check(memory, **state):
        seconds = ctypes.c_uint16()
        reason = library.sleep_check(ctypes.byref(memory), ctypes.byref(State(**state)), ctypes.byref(seconds))
        return reason, seconds.value
    check.library = library
    return check


def test_idle_board_sleeps_but_never_during_a_batch(rules):
    memory = Memory(idle_s=300)
    awake = dict(wifi=True, gateway=True, settled=True, wifi_ms=10**6)
    assert rules(memory, **awake, quiet_ms=299_999)[0] == NONE
    assert rules(memory, **awake, quiet_ms=300_000) == (IDLE, 30)
    assert rules(memory, **awake, quiet_ms=10**7, busy=True)[0] == NONE
    assert rules(memory, wifi=True, wifi_ms=10**6, quiet_ms=300_000) == (IDLE, 30)     # No gateway at all.
    memory.idle_s = 0
    assert rules(memory, **awake, quiet_ms=10**9)[0] == NONE


def test_after_waking_the_board_waits_briefly_for_the_gateway(rules):
    memory = Memory(idle_s=300)
    for relay, window in ((False, 5000), (True, 10000)):
        woken = dict(wifi=True, resumed=True, relay=relay, quiet_ms=3000)
        assert rules(memory, **woken, wifi_ms=window - 1)[0] == NONE
        assert rules(memory, **woken, wifi_ms=window) == (IDLE, 30)
        assert rules(memory, **woken, wifi_ms=window, gateway=True)[0] == NONE
    assert rules(memory, wifi=True, wifi_ms=60000, quiet_ms=3000)[0] == NONE           # A normal start.


def test_lost_network_sleeps_longer_each_time_and_recovers(rules):
    memory = Memory(idle_s=0)
    assert rules(memory, wifi_ms=19_999)[0] == NONE
    assert [rules(memory, wifi_ms=20_000) for _ in range(4)] == [(NETWORK, 10), (NETWORK, 20), (NETWORK, 30), (NETWORK, 30)]
    assert rules(memory, wifi=True)[0] == NONE
    assert rules(memory, wifi_ms=20_000) == (NETWORK, 10)


def test_failed_sensor_sleeps_until_the_gateway_clears_it(rules):
    memory = Memory(idle_s=300, sensor_failed=True)
    assert rules(memory, wifi=True, gateway=True, settled=True, busy=True) == (SENSOR, 15)
    woken = dict(wifi=True, resumed=True)
    assert rules(memory, **woken, wifi_ms=1000)[0] == NONE
    assert rules(memory, **woken, wifi_ms=1000, gateway=True)[0] == NONE               # Its settings are on the way.
    assert rules(memory, **woken, wifi_ms=5000) == (SENSOR, 15)
    message, busy = SETTINGS.pack(28, 7, 120, 0, 1), ctypes.c_bool()
    assert rules.library.sleep_apply(ctypes.byref(memory), message, len(message), ctypes.byref(busy))
    assert (memory.idle_s, memory.sensor_failed, busy.value) == (120, False, True)
    assert rules(memory, wifi=True, gateway=True, settled=True)[0] == NONE
    for bad in (SETTINGS.pack(28, 7, 19, 0, 0), SETTINGS.pack(28, 7, 60, 2, 0), message[:-1]):
        assert not rules.library.sleep_apply(ctypes.byref(memory), bad, len(bad), ctypes.byref(busy))
    assert memory.idle_s == 120


def test_new_firmware_on_trial_never_sleeps(rules):
    # Waking up is a restart, and a restart before the confirmation undoes the update.
    memory = Memory(idle_s=20, sensor_failed=True)
    assert rules(memory, on_trial=True, wifi_ms=10**6, quiet_ms=10**6)[0] == NONE
    assert rules(memory, on_trial=True, wifi=True, wifi_ms=10**6, quiet_ms=10**6)[0] == NONE


class Pipe:
    """A connection whose board answers with a status, then with the given messages."""
    def __init__(self):
        self.sent, self.incoming = [], [STATUS.pack(20, 0, 7, 0, 0, 0, 0, 0)]

    def settimeout(self, seconds): pass
    def close(self): pass

    def sendall(self, data):
        self.sent.append(data[2:])

    def recv(self, size):
        if not self.incoming:
            raise socket.timeout
        message = self.incoming.pop(0)
        return struct.pack('>H', len(message)) + message


def test_client_repeats_settings_until_confirmed_and_reports_sleep():
    pipe = Pipe()
    client = InspectionClient(None, connection=pipe)
    client.settings = (120, False, True)

    def sent():
        return [message for message in pipe.sent if message[0] == 28]
    client.poll()
    client.poll()
    assert sent() == [SETTINGS.pack(28, 7, 120, 0, 1)]
    client.last_settings -= 1
    client.poll()
    assert len(sent()) == 2
    pipe.incoming.append(SETTINGS.pack(29, 7, 120, 0, 1))
    client.poll()
    client.last_settings -= 5
    client.poll()
    assert len(sent()) == 2
    client.settings = (120, True, True)
    client.poll()
    assert len(sent()) == 3
    pipe.incoming.append(NOTICE.pack(30, 7, SENSOR, 15))
    with pytest.raises(Asleep) as sleep:
        client.poll()
    assert sleep.value.reason == 'sensor' and sleep.value.seconds == 15


class Sleepy(Inspector):
    """open_errors: what happens at each attempt to connect; None means that B answers."""
    open_errors = []
    opened = 0

    def __init__(self, *args):
        super().__init__(*args)
        error = Sleepy.open_errors.pop(0) if Sleepy.open_errors else None
        if error:
            raise error
        Sleepy.opened += 1

    def sleep(self, reason, *jobs):
        self.failure, self.running = Asleep(reason, 15), False
        for job in jobs:
            job[0].set_exception(self.failure)


@pytest.fixture
def sleepy(tmp_path, monkeypatch):
    monkeypatch.setattr(system_module.time, 'sleep', lambda seconds, real=time.sleep: real(min(seconds, .01)))
    monkeypatch.setattr(system_module, 'RETRY_S', .01)
    Sleepy.open_errors, Sleepy.opened = [], 0
    instance = ProductionSystem(tmp_path, Source, Sleepy)
    instance.connect('COM9', '127.0.0.1')
    yield instance
    instance.close()


def test_idle_sleep_is_not_a_fault_and_new_settings_wake_the_board(sleepy):
    configure(sleepy)
    source = sleepy.source
    sleepy.inspector.sleep(IDLE)
    wait(lambda: not sleepy.connected)
    status = sleepy.snapshot()
    assert status['state'] == 'Idle' and not status['fault'] and status['asleep']['reason'] == 'idle'
    time.sleep(.1)
    assert Sleepy.opened == 1          # The gateway lets B sleep.
    with pytest.raises(ValueError, match='Connect both stations'):
        sleepy.command('start')
    Sleepy.open_errors = [TimeoutError('timed out')] * 3
    identifier = configure(sleepy)['cmd_id']
    assert sleepy.connected and sleepy.configured and not sleepy.asleep and sleepy.source is source
    assert [(op, number) for op, _, number in sleepy.inspector.commands] == [('reset', identifier - 1),
                                                                             ('configure', identifier)]
    sleepy.command('start')
    assert sleepy.state == 'Running'


def operations(link):
    return [command[0] for command in link.commands]


def start_with_one_job(system, target=3):
    configure(system, target, 5)
    system.command('start')
    system.receive_part(123, 77, 1, 1, target == 1)
    wait(lambda: system.inspector.jobs)
    return system.inspector


def test_batch_continues_with_the_same_part_after_a_sensor_failure(sleepy):
    first = start_with_one_job(sleepy)
    wait(lambda: first.settings == (300, False, True))
    first.finish(0, 2)
    sleepy.receive_part(123, 77, 2, 2, False)
    wait(lambda: len(first.jobs) == 2)
    sleepy.set_power(300, True)
    wait(lambda: sleepy.inspector.settings == (300, True, True))
    Sleepy.open_errors = [Asleep(SENSOR, 15)] * 5 + [TimeoutError('timed out')] * 5
    first.sleep(SENSOR, first.jobs[1])
    wait(lambda: sleepy.state == 'Fault')
    assert 'sensor' in sleepy.fault and sleepy.snapshot()['batch_waits']
    # A stops making parts, but stays alive because it cannot resume from its own fault.
    wait(lambda: operations(sleepy.source)[-1] == 'pause')
    assert sleepy.source.gateway.running
    sleepy.receive_part(123, 77, 3, 3, True)          # It was on its way when A got the pause.
    wait(lambda: Sleepy.opened == 2)
    time.sleep(.1)
    assert sleepy.state == 'Fault' and not sleepy.inspector.commands     # The sensor is still broken.
    sleepy.set_power(300, False)
    wait(lambda: sleepy.state == 'Running' and sleepy.inspector.jobs)
    assert operations(sleepy.inspector) == ['reset', 'configure', 'inspect']
    assert sleepy.inspector.commands[1][1] == (77, 200, 5, 0)
    assert sleepy.inspector.jobs[0][2] == 2 and not sleepy.fault          # The part without a verdict.
    sleepy.inspector.finish(0, 1)
    wait(lambda: len(sleepy.inspector.jobs) == 2)
    sleepy.inspector.finish(1, 1)
    status = sleepy.snapshot()
    assert (status['outcome'], status['state'], status['accepted'], status['rejected']) == ('Completed', 'Idle', 2, 1)
    assert [part['part_id'] for part in status['parts']] == [1, 2, 3]


def test_production_resumes_only_if_the_gateway_paused_it(sleepy):
    start_with_one_job(sleepy)
    sleepy.inspector.sleep(NETWORK, *sleepy.inspector.jobs)
    wait(lambda: sleepy.state == 'Running' and Sleepy.opened == 2 and sleepy.inspector.jobs)
    assert operations(sleepy.source) == ['configure', 'start', 'pause', 'resume']
    # A batch that the operator paused comes back paused.
    sleepy.command('pause')
    sleepy.inspector.sleep(NETWORK, *sleepy.inspector.jobs)
    wait(lambda: Sleepy.opened == 3 and sleepy.state == 'Paused')
    assert operations(sleepy.source)[4:] == ['pause']
    sleepy.command('resume')
    assert sleepy.state == 'Running'


def test_last_part_can_arrive_at_the_same_moment_as_the_pause(sleepy):
    start_with_one_job(sleepy, 2)
    accept = sleepy.source.command

    def refuse_pause(op, *args, **kwargs):
        if op == 'pause':
            sleepy.receive_part(123, 77, 2, 2, True)
            raise RuntimeError('Command rejected: INVALID_STATE')
        accept(op, *args, **kwargs)
    sleepy.source.command = refuse_pause
    sleepy.inspector.sleep(SENSOR, *sleepy.inspector.jobs)
    wait(lambda: Sleepy.opened == 2 and sleepy.state == 'Running' and sleepy.inspector.jobs)
    assert 'resume' not in operations(sleepy.source)
    sleepy.inspector.finish()
    wait(lambda: len(sleepy.inspector.jobs) == 2)
    sleepy.inspector.finish(1)
    assert sleepy.outcome == 'Completed' and sleepy.accepted == 2


def test_operator_can_stop_a_waiting_batch(sleepy):
    start_with_one_job(sleepy)
    Sleepy.open_errors = [TimeoutError('timed out')] * 5
    sleepy.inspector.sleep(SENSOR, *sleepy.inspector.jobs)
    wait(lambda: operations(sleepy.source)[-1] == 'pause')
    sleepy.command('stop')
    time.sleep(.1)
    assert sleepy.state == 'Idle' and sleepy.outcome == 'Aborted' and not sleepy.snapshot()['batch_waits']
    assert operations(sleepy.source)[-1] == 'stop' and sleepy.records[1]['status'] == 'Aborted'


def test_a_waiting_batch_ends_if_production_fails_too(sleepy):
    start_with_one_job(sleepy)
    Sleepy.open_errors = [TimeoutError('timed out')] * 20
    sleepy.inspector.sleep(NETWORK, *sleepy.inspector.jobs)
    wait(lambda: operations(sleepy.source)[-1] == 'pause')
    sleepy.source.failure = TimeoutError('No fresh ESP32 status for 3.5 seconds')
    wait(lambda: 'No fresh' in sleepy.fault)
    assert not sleepy.source.gateway.running and not sleepy.snapshot()['batch_waits']
    wait(lambda: Sleepy.opened == 2)
    time.sleep(.05)
    assert sleepy.state == 'Fault'


def test_lost_board_without_a_batch_recovers_by_itself(sleepy):
    Sleepy.open_errors = [TimeoutError('timed out')] * 3
    sleepy.inspector.failure = TimeoutError('Inspector status is stale')
    wait(lambda: sleepy.state == 'Fault')
    wait(lambda: sleepy.state == 'Idle' and sleepy.connected)
    assert not sleepy.fault and not sleepy.configured and Sleepy.opened == 2


def test_stop_works_while_the_gateway_is_busy_reconnecting(sleepy):
    configure(sleepy)
    sleepy.command('start')
    sleepy.set_fault('Inspector status is stale')
    identifier = sleepy.reserve_identifier()
    sleepy.reservation = (identifier, time.monotonic() + .05)
    sleepy.operation.acquire()
    threading.Timer(.2, sleepy.operation.release).start()
    assert sleepy.command('stop', cmd_id=identifier)['state'] == 'Idle'
    # A refused command changes nothing, so Stop can be used again.
    sleepy.set_fault('Inspector status is stale')
    with pytest.raises(ValueError, match='must exceed'):
        sleepy.command('stop', cmd_id=1)
    assert sleepy.state == 'Fault'
    assert sleepy.command('stop')['state'] == 'Idle'


def test_waiting_ends_for_setup_problems_and_after_the_limit(sleepy, monkeypatch):
    Sleepy.open_errors = [NotSetUp('same key')] * 9
    with pytest.raises(NotSetUp):
        sleepy.connect('COM9', '127.0.0.1')
    assert len(Sleepy.open_errors) == 7
    monkeypatch.setattr(system_module, 'WAKE_WAIT', .1)
    Sleepy.open_errors = [TimeoutError('timed out')] * 999
    with pytest.raises(TimeoutError):
        sleepy.connect('COM9', '127.0.0.1')
    Sleepy.open_errors = []
    sleepy.connect('COM9', '127.0.0.1')
    assert sleepy.state == 'Idle' and not sleepy.waking


def test_http_sets_sleep_options(sleepy):
    with TestClient(create_app(sleepy)) as page:
        reply = page.post('/api/power', json={'idle_s': 30, 'sensor_failed': True})
        assert reply.json()['power'] == {'idle_s': 30, 'sensor_failed': True}
        assert page.post('/api/power', json={'idle_s': 5, 'sensor_failed': False}).status_code == 409
        assert page.post('/api/power', json={'idle_s': 30, 'sensor_failed': 'no'}).status_code == 422
