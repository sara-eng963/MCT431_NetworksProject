"""Operator commands through a real broker on a private port, with throwaway accounts."""
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from test_system import Inspector, Source, wait
from mqtt_bridge import MqttBridge
from mqtt_topics import COMMAND, IDENTIFIER, OPERATOR, REJECTED, SERVICE, VIEWER
from operator_mqtt import LoginRefused, OperatorClient
from system import ProductionSystem

BROKER = ROOT / '.tools/mqtt-venv/Scripts/python.exe'
SETTINGS = {'target': 2, 'cycle_ms': 100, 'inspection_ms': 200, 'n': 5, 'k': 0, 'capacity': 2}
pytestmark = pytest.mark.skipif(not BROKER.is_file(), reason='needs the MQTT environment (requirements-mqtt.txt)')


@pytest.fixture(scope='module')
def broker(tmp_path_factory):
    folder = tmp_path_factory.mktemp('broker')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    log = folder / 'rejections.jsonl'
    process = subprocess.Popen([BROKER, '-B', '-u', ROOT / 'scripts/mqtt_broker.py', '--host', '127.0.0.1',
                                '--port', str(port), '--accounts', folder, '--rejection-log', log],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    assert 'listening' in process.stdout.readline()
    accounts = json.loads((folder / 'connection.json').read_text())['accounts']
    yield port, accounts, log
    process.kill()
    process.wait()


@pytest.fixture
def setup(broker, tmp_path):
    port, accounts, log = broker
    system = ProductionSystem(tmp_path, Source, Inspector)
    system.connect('COM7', '127.0.0.1')
    bridge = MqttBridge(system, '127.0.0.1', port, accounts[SERVICE], heartbeat=.3)
    assert bridge.ready.wait(5)
    clients = []

    def login(name, password=None, **options):
        clients.append(OperatorClient('127.0.0.1', port, name, password or accounts[name], **options))
        return clients[-1]
    yield system, bridge, login, log
    for client in clients:
        client.close()
    bridge.close()
    system.close()


def logged(log, kind):
    return [item for item in map(json.loads, log.read_text().splitlines()) if item['kind'] == kind] if log.exists() else []


def events(system, kind):
    return [item for item in system.snapshot()['events'] if item['event'] == kind]


def test_batch_runs_with_separate_phases_and_one_identifier(setup):
    system, _, login, _ = setup
    operator = login(OPERATOR)
    phases = operator.command('configure', SETTINGS)
    assert [item['phase'] for item in phases] == ['delivery', 'acceptance', 'completion']
    identifier = phases[0]['cmd_id']
    # The operator's identifier reaches both stations unchanged.
    assert system.source.commands[-1][-1] == identifier == system.inspector.commands[-1][-1]
    assert operator.command('start')[-1]['state'] == 'Running'
    assert operator.command('pause')[-1]['state'] == 'Paused'
    assert operator.command('resume')[-1]['state'] == 'Running'
    assert operator.command('stop')[-1]['state'] == 'Idle'
    wait(lambda: any(status['outcome'] == 'Aborted' for _, status in list(operator.status.queue)))


def test_duplicate_command_runs_once(setup):
    system, _, login, _ = setup
    operator = login(OPERATOR)
    operator.command('configure', SETTINGS)
    identifier = operator.new_identifier()
    assert operator.command('start', cmd_id=identifier)[-1]['duplicate'] is False
    repeated = operator.command('start', cmd_id=identifier)
    assert repeated[-1]['duplicate'] is True and 'acceptance' not in [item['phase'] for item in repeated]
    assert [item[0] for item in system.source.commands].count('start') == 1
    assert events(system, 'duplicate_suppressed')
    changed = operator.command('stop', cmd_id=identifier)
    assert changed[-1]['phase'] == 'rejected' and system.snapshot()['state'] == 'Running'


@pytest.mark.parametrize('payload,reason', [
    (b'not json', 'Malformed'), (b'\xff\xfe', 'Malformed'), (b'[]', 'Malformed'), (b'', 'Malformed'),
    ({'action': 'start'}, 'cmd_id'), ({'cmd_id': '7', 'action': 'start'}, 'cmd_id'),
    ({'cmd_id': 7, 'action': 'start', 'extra': 1}, 'extra'),
    ({'cmd_id': 7, 'action': 'configure', 'values': {'target': True}}, 'target'),
    (b'{"cmd_id":7,"action":"' + b'a' * 2000 + b'"}', 'exceeds'),
])
def test_malformed_commands_are_rejected_and_logged(setup, payload, reason):
    system, _, login, _ = setup
    operator = login(OPERATOR)
    before = list(system.source.commands)
    operator.publish(COMMAND, payload)
    assert reason in operator.wait_reply(lambda item: item['phase'] == 'rejected', timeout=5)['reason']
    assert reason in events(system, 'command_rejected')[-1]['reason']
    assert system.source.commands == before


def test_valid_format_but_wrong_state_or_values_is_rejected(setup):
    system, _, login, _ = setup
    operator = login(OPERATOR)
    for action, values in (('start', {}), ('fly', {}), ('configure', {**SETTINGS, 'n': 0}), ('pause', {})):
        phases = operator.command(action, values)
        assert [item['phase'] for item in phases] == ['delivery', 'rejected']
        assert events(system, 'command_rejected')[-1]['source'] == 'mqtt'
    old = operator.command('configure', SETTINGS, cmd_id=1)
    assert old[-1]['phase'] == 'rejected' and 'exceed' in old[-1]['reason']


def test_viewer_can_watch_but_not_command(setup):
    system, _, login, log = setup
    viewer = login(VIEWER)
    before = list(system.source.commands)
    viewer.publish(COMMAND, {'cmd_id': 99, 'action': 'stop', 'values': {}})
    assert "'viewer'" in viewer.wait_reply(lambda item: item['phase'] == 'rejected', timeout=5)['reason']
    assert logged(log, 'publish')[-1]['topic'] == COMMAND
    assert events(system, 'access_rejected')[-1]['username'] == VIEWER
    assert system.source.commands == before
    assert viewer.status.get(timeout=2)


def test_wrong_password_unknown_user_and_missing_login_are_refused(setup, broker):
    system, _, login, log = setup
    for name, password in ((OPERATOR, 'wrong'), ('intruder', 'x'), ('', 'x')):
        count = len(logged(log, 'login'))
        with pytest.raises(LoginRefused):
            login(name, password)
        assert len(logged(log, 'login')) == count + 1
    wait(lambda: len(events(system, 'access_rejected')) >= 3)
    text = log.read_text()
    assert 'wrong"' not in text and not any(password in text for password in broker[1].values())


def test_refused_login_cannot_disconnect_the_gateway(setup):
    system, bridge, login, _ = setup
    for password in ('wrong', None):
        with pytest.raises(LoginRefused):
            login(VIEWER, password, client_id=SERVICE)
    assert bridge.ready.is_set() and not events(system, 'mqtt_disconnected')
    assert login(OPERATOR).command('configure', SETTINGS)[-1]['result'] == 'success'


def test_last_will_cannot_carry_a_command(setup, broker):
    import paho.mqtt.client as mqtt
    port, accounts, log = broker
    reasons = []
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='viewer-will', protocol=mqtt.MQTTv311,
                         reconnect_on_failure=False)
    client.username_pw_set(VIEWER, accounts[VIEWER])
    client.will_set(COMMAND, json.dumps({'cmd_id': 9, 'action': 'stop'}), qos=1)
    client.on_connect = lambda c, u, f, reason, p: reasons.append(reason)
    client.connect('127.0.0.1', port)
    client.loop_start()
    wait(lambda: reasons)
    client.loop_stop()
    assert reasons[0].is_failure and 'will' in logged(log, 'login')[-1]['reason']


def test_other_accounts_cannot_read_the_command_topics(setup, broker):
    import paho.mqtt.client as mqtt
    port, accounts, log = broker
    codes = []
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='viewer-sub', protocol=mqtt.MQTTv311)
    client.username_pw_set(VIEWER, accounts[VIEWER])
    client.on_connect = lambda c, *rest: c.subscribe([(COMMAND, 1), (REJECTED, 1), ('mct431/#', 1), ('#', 1)])
    client.on_subscribe = lambda c, u, mid, result, p: codes.extend(result)
    client.connect('127.0.0.1', port)
    client.loop_start()
    wait(lambda: codes)
    client.disconnect()
    client.loop_stop()
    assert len(codes) == 4 and all(code.is_failure for code in codes)
    assert logged(log, 'subscribe')


def test_retained_command_is_not_run_when_the_gateway_reconnects(setup, broker, tmp_path):
    system, bridge, login, _ = setup
    operator = login(OPERATOR)
    operator.publish(COMMAND, {'cmd_id': 5000, 'action': 'stop', 'values': {}}, retain=True)
    operator.wait_reply(lambda item: item.get('cmd_id') == 5000 and item['phase'] == 'completion')
    bridge.close()
    count = len(system.source.commands)
    again = MqttBridge(system, '127.0.0.1', broker[0], broker[1][SERVICE])
    try:
        assert again.ready.wait(5)
        assert 'Retained' in operator.wait_reply(lambda item: item['phase'] == 'rejected', timeout=5)['reason']
        assert len(system.source.commands) == count
    finally:
        operator.publish(COMMAND, b'', retain=True)
        again.close()


def test_same_identifier_request_twice_gets_one_identifier(setup):
    _, _, login, _ = setup
    operator = login(OPERATOR)
    for _ in range(2):
        operator.publish(IDENTIFIER, {'nonce': 'same-nonce'})
    first, second = (operator.wait_reply(lambda item: item.get('nonce') == 'same-nonce', 5) for _ in range(2))
    assert first['cmd_id'] == second['cmd_id']


def test_clients_see_the_gateway_go_offline(setup):
    _, bridge, login, _ = setup
    viewer = login(VIEWER)
    wait(lambda: viewer.online is True)
    bridge.close()
    wait(lambda: viewer.online is False)


def test_gateway_keeps_working_without_a_broker(tmp_path):
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    system = ProductionSystem(tmp_path, Source, Inspector)
    system.connect('COM7', '127.0.0.1')
    started = time.monotonic()
    bridge = MqttBridge(system, '127.0.0.1', port, 'x')
    try:
        assert time.monotonic() - started < 1
        assert system.command('configure', SETTINGS)['phase'] == 'completion'
    finally:
        bridge.close()
        system.close()


def test_broker_can_change_subscriptions_while_it_is_sending():
    """The live fault: a topic was added while the broker looped over its subscriptions."""
    script = f"""
import asyncio, sys
sys.path.insert(0, {str(ROOT / 'scripts')!r})
import mqtt_broker
async def check():
    kind = getattr(mqtt_broker, 'LocalBroker', None) or mqtt_broker.LowDelayBroker
    topics = kind({{'listeners': {{'default': {{'type': 'tcp', 'bind': '127.0.0.1:0'}}}}, 'plugins': {{}}}})._subscriptions
    topics['status'] = ['operator', 'viewer', 'board']
    for name in topics:
        topics['added during login'] = []
    told = []
    for name, clients in topics.items():
        for client in clients:
            told.append(client)
            topics['status'].remove(client)
            topics['added by ' + client] = []
    assert told == ['operator', 'viewer', 'board'], told
asyncio.run(check())
"""
    result = subprocess.run([BROKER, '-B', '-c', script], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr[-500:]


def test_stored_command_is_not_shown_to_other_clients(setup, broker):
    import paho.mqtt.client as mqtt
    port, accounts, _ = broker
    _, _, login, _ = setup
    operator = login(OPERATOR)
    operator.publish(COMMAND, {'cmd_id': 6000, 'action': 'stop', 'values': {}}, retain=True)
    seen = []
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='viewer-quiet', protocol=mqtt.MQTTv311)
    client.username_pw_set(VIEWER, accounts[VIEWER])
    client.on_message = lambda c, u, message: seen.append(message.topic)
    client.connect('127.0.0.1', port)
    client.loop_start()
    try:
        time.sleep(1)
        assert client.is_connected() and seen == []
    finally:
        client.disconnect()
        client.loop_stop()
        operator.publish(COMMAND, b'', retain=True)
