"""The gateway's Python relay code against the board's C code."""
import json
import secrets
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import setup_relay
from inspection_client import InspectionClient
from inspection_protocol import REPLY, STATUS
from relay_link import RelayConnection, SecureSession, SecureTcp, topics
from system import ProductionSystem
from test_system import Inspector, Source

BOARD = ROOT / 'Inspection_ESP'
MBEDTLS = ROOT / '.tools/pio/packages/framework-espidf/components/mbedtls/mbedtls'
pytestmark = pytest.mark.skipif(not MBEDTLS.is_dir(), reason='needs the ESP-IDF build tools')
KEY = secrets.token_bytes(32)
SOURCES = ('aes', 'gcm', 'cipher', 'cipher_wrap', 'md', 'sha256', 'constant_time', 'platform', 'platform_util')


@pytest.fixture(scope='module')
def program(tmp_path_factory):
    target = tmp_path_factory.mktemp('relay') / 'relay_peer.exe'
    subprocess.run([sys.executable, '-m', 'ziglang', 'cc', '-std=c11', '-O1', '-Wall', '-Wextra', '-Werror',
                    '-DMBEDTLS_CONFIG_FILE="relay_mbedtls.h"', '-I', BOARD / 'tests', '-I', BOARD / 'main',
                    '-isystem', MBEDTLS / 'include', '-I', MBEDTLS / 'library', BOARD / 'main/relay_link.c',
                    BOARD / 'tests/relay_peer.c', *(MBEDTLS / f'library/{name}.c' for name in SOURCES),
                    '-lbcrypt', '-o', target], check=True)
    return target


class Peer:
    def __init__(self, program, key=KEY):
        self.process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.ask('k', key)

    def ask(self, command, data=b''):
        self.process.stdin.write(f'{command} {data.hex()}\n')
        self.process.stdin.flush()
        name, _, value = self.process.stdout.readline().rstrip('\n').partition(' ')
        return name, bytes.fromhex(value)

    def receive(self, message):
        return self.ask('r', message)


@pytest.fixture
def board(program):
    peer = Peer(program)
    yield peer
    peer.process.kill()


def start(board, key=KEY):
    session = SecureSession(key)
    name, answer = board.receive(session.open())
    assert name == 'reply' and session.accept(answer)
    assert board.receive(session.seal(b'first')) == ('started', b'first')
    return session


def test_messages_pass_both_ways_at_every_size(board):
    session = start(board)
    for size in (1, 15, 16, 17, 21, 128):
        text = secrets.token_bytes(size)
        sealed = session.seal(text)
        assert text not in sealed or size == 1
        assert board.receive(sealed) == ('message', text)
        name, reply = board.ask('s', text)
        assert name == 'sealed' and session.receive(reply) == text


def test_repeated_old_and_changed_messages_are_ignored(board):
    session = start(board)
    first, second = session.seal(b'one'), session.seal(b'two')
    assert board.receive(second) == ('message', b'two')
    assert board.receive(first)[0] == board.receive(second)[0] == 'ignored'
    third = session.seal(b'three')
    for index in range(len(third)):
        assert board.receive(third[:index] + bytes([third[index] ^ 1]) + third[index + 1:])[0] == 'ignored'
    assert board.receive(third[:-1])[0] == board.receive(b'')[0] == 'ignored'
    assert board.receive(third) == ('message', b'three')
    _, reply = board.ask('s', b'status')
    assert session.receive(reply[:-1] + bytes([reply[-1] ^ 1])) is None
    assert session.receive(reply) == b'status' and session.receive(reply) is None


def test_wrong_key_gets_no_answer(board):
    assert board.receive(SecureSession(secrets.token_bytes(32)).open())[0] == 'ignored'


def test_recorded_session_cannot_be_replayed(board):
    recorded = SecureSession(KEY)
    opening = recorded.open()
    assert recorded.accept(board.receive(opening)[1])
    commands = [recorded.seal(b'start'), recorded.seal(b'job')]
    assert [board.receive(item)[0] for item in commands] == ['started', 'message']
    current = start(board)
    # B answers the old opening with a new nonce, so the old commands no longer fit.
    assert board.receive(opening)[0] == 'reply'
    assert [board.receive(item)[0] for item in commands] == ['ignored', 'ignored']
    assert board.receive(current.seal(b'still here')) == ('message', b'still here')


def test_repeated_opening_gets_the_same_answer(board):
    session = SecureSession(KEY)
    first = board.receive(session.open())
    assert board.receive(session.open()) == first
    assert session.accept(first[1]) and not session.accept(first[1])


def test_new_session_replaces_the_old_and_close_ends_it(board):
    old = start(board)
    new = start(board)
    assert board.receive(old.seal(b'late'))[0] == 'ignored'
    assert board.receive(new.seal(b''))[0] == 'closed'
    assert board.receive(new.seal(b'after'))[0] == 'ignored'
    assert board.ask('s', b'status') == ('sealed', b'')


def test_board_cannot_be_impersonated():
    session = SecureSession(KEY)
    other = secrets.token_bytes(16)
    forged = b'\x02' + session.nonce + other + SecureSession(secrets.token_bytes(32)).mac(
        b'mct431-accept', session.nonce, other)[:16]
    assert not session.accept(forged)


# The whole path: InspectionClient, a real broker and a simulated board that uses the C code.
MQTT_PYTHON = ROOT / '.tools/mqtt-venv/Scripts/python.exe'
SERVER = '''
import asyncio, sys
from amqtt.broker import Broker
async def main():
    await Broker({'listeners': {'default': {'type': 'tcp', 'bind': f'127.0.0.1:{sys.argv[1]}'}},
                  'plugins': {'amqtt.plugins.authentication.AnonymousAuthPlugin': {'allow_anonymous': True}}}).start()
    print('listening', flush=True)
    await asyncio.Event().wait()
asyncio.run(main())
'''


@pytest.fixture(scope='module')
def settings():
    if not MQTT_PYTHON.is_file():
        pytest.skip('needs the MQTT environment (requirements-mqtt.txt)')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([MQTT_PYTHON, '-c', SERVER, str(port)], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, text=True)
    assert 'listening' in process.stdout.readline()
    yield dict(host='127.0.0.1', port=port, tls=False, link='test', key=KEY.hex(), accounts={'cloud-gateway': 'x'})
    process.kill()
    process.wait()


class SimulatedBoard:
    """Answers inspection messages like B, with every MQTT message delivered twice."""
    def __init__(self, program, settings):
        self.peer = Peer(program)
        self.results = []
        self.online = True
        incoming, self.outgoing = topics(settings['link'])
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        self.client.on_message = lambda c, u, message: [self.handle(message.payload) for _ in range(2)]
        subscribed = threading.Event()
        self.client.on_subscribe = lambda *args: subscribed.set()
        self.client.connect(settings['host'], settings['port'])
        self.client.subscribe(incoming, 1)
        self.client.loop_start()
        assert subscribed.wait(5)

    def send(self, payload):
        _, message = self.peer.ask('s', payload)
        if self.online:
            self.client.publish(self.outgoing, message, qos=1)

    def handle(self, message):
        name, payload = self.peer.receive(message)
        self.results.append(name)
        if name == 'reply':
            self.client.publish(self.outgoing, payload, qos=1)
        elif name == 'started' or name == 'message' and payload[0] == 19:
            self.send(STATUS.pack(20, 0, 7, 0, 0, 0, 0, 0))
        elif name == 'message':
            identifier, = struct.unpack_from('>I', payload, 5)
            part = struct.unpack_from('>Q', payload, 13)[0] if payload[0] == 17 else 0
            for phase in (1, 2, 3):
                verdict = (1 + (part % 4 == 0)) if phase == 3 and part else 0
                self.send(REPLY.pack(18, 7, identifier, phase, 0, verdict, part if phase > 1 else 0))

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()
        self.peer.process.kill()


@pytest.fixture
def simulated(program, settings):
    peer = SimulatedBoard(program, settings)
    yield peer
    peer.close()


def test_inspection_works_through_a_broker_with_repeated_delivery(simulated, settings, tmp_path):
    client = InspectionClient(None, connection=RelayConnection(settings), log_path=tmp_path / 'relay.jsonl')
    client.configure(5, 200, 4, 0)
    assert [client.inspect(part)['verdict'] for part in (3, 4, 5)] == [1, 2, 1]
    client.close()
    end = time.monotonic() + 3
    while 'closed' not in simulated.results and time.monotonic() < end:
        time.sleep(.01)
    # One configure and three jobs; the second copy of each message was ignored.
    assert simulated.results.count('started') == 1 and simulated.results.count('closed') == 1
    assert simulated.results.count('ignored') >= 5


def test_silent_board_is_stale_not_healthy(simulated, settings):
    client = InspectionClient(None, connection=RelayConnection(settings))
    simulated.online = False
    client.last_status -= 3
    with pytest.raises(TimeoutError, match='stale'):
        for _ in range(20):
            client.poll()
    client.close()


def test_absent_board_and_wrong_key_give_a_clear_error(settings):
    with pytest.raises(ConnectionError, match='did not answer through the internet'):
        RelayConnection(settings, timeout=1)


def test_system_uses_the_selected_link(tmp_path):
    opened = []
    system = ProductionSystem(tmp_path, Source, Inspector,
                              lambda folder, allocate: opened.append('relay') or Inspector(None, None, folder, allocate))
    try:
        system.connect('COM7', '', link='relay')
        assert opened == ['relay'] and system.snapshot()['link'] == 'relay'
        # Stop reopens a failed link of the same kind.
        system.set_fault('Inspector status is stale')
        system.inspector.running = False
        system.command('stop')
        assert opened == ['relay', 'relay'] and system.state == 'Idle'
        system.connect('COM7', '127.0.0.1')
        assert len(opened) == 2 and system.snapshot()['link'] == 'tcp'
    finally:
        system.close()


def test_board_setup_keeps_the_key_and_fits_its_input_line():
    settings = dict(host='a' * 70 + '.emqxsl.com', port=8883, accounts={'esp32-b': 'p' * 64})
    first = setup_relay.prepare(settings)
    assert setup_relay.prepare(settings) == first
    assert len(json.dumps(first)) < 415 and len(first['relay']['uri']) < 96
    assert setup_relay.prepare(settings, new_key=True)['relay']['key'] != first['relay']['key']


# Direct TCP: a simulated board that uses the C code, with the 2-byte length used on port 9000.
class TcpBoard:
    def __init__(self, program, key=KEY, encrypted=True, damage=None):
        self.peer = Peer(program, key)
        self.encrypted, self.damage = encrypted, damage
        self.wire = bytearray()
        self.handled = []
        self.server = socket.create_server(('127.0.0.1', 0))
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.run, daemon=True).start()

    def write(self, connection, message):
        data = struct.pack('>H', len(message)) + message
        self.wire += data
        for index in range(0, len(data), 7):     # TCP may split a message anywhere.
            connection.sendall(data[index:index + 7])

    def run(self):
        try:
            self.serve()
        except ConnectionError:
            pass     # The gateway closed the connection first.

    def serve(self):
        connection, _ = self.server.accept()
        stream = connection.makefile('rb')
        with connection:
            while prefix := stream.read(2):
                message = stream.read(struct.unpack('>H', prefix)[0])
                self.wire += prefix + message
                if not self.encrypted:
                    self.write(connection, STATUS.pack(20, 0, 7, 0, 0, 0, 0, 0))
                    continue
                name, payload = self.peer.receive(message)
                self.handled.append(name)
                if name == 'reply':
                    self.write(connection, payload)
                    continue
                if name not in ('started', 'message'):
                    return
                replies = [STATUS.pack(20, 0, 7, 0, 0, 0, 0, 0)]
                if name == 'message' and payload[0] in (16, 17):
                    identifier, = struct.unpack_from('>I', payload, 5)
                    part = struct.unpack_from('>Q', payload, 13)[0] if payload[0] == 17 else 0
                    replies = [REPLY.pack(18, 7, identifier, phase, 0, 1 if phase == 3 and part else 0,
                                          part if phase > 1 else 0) for phase in (1, 2, 3)]
                for reply in replies:
                    _, sealed = self.peer.ask('s', reply)
                    if self.damage and payload[0] == self.damage:
                        sealed = sealed[:-1] + bytes([sealed[-1] ^ 1])
                    self.write(connection, sealed)


def test_direct_tcp_is_encrypted_and_carries_the_same_protocol(program):
    board = TcpBoard(program)
    client = InspectionClient(None, connection=SecureTcp('127.0.0.1', board.port, KEY))
    client.configure(0x12345678, 200, 4, 0)
    assert [client.inspect(part)['verdict'] for part in (0x1122334455667788, 6)] == [1, 1]
    client.close()
    assert board.handled.count('message') >= 3
    assert bytes.fromhex('12345678') not in board.wire and bytes.fromhex('1122334455667788') not in board.wire


def test_direct_tcp_refuses_a_plain_or_wrong_key_board(program):
    for board in (TcpBoard(program, encrypted=False), TcpBoard(program, key=secrets.token_bytes(32))):
        with pytest.raises(ConnectionError, match='same key'):
            SecureTcp('127.0.0.1', board.port, KEY, timeout=1)


def test_changed_tcp_message_ends_the_connection(program):
    board = TcpBoard(program, damage=17)
    client = InspectionClient(None, connection=SecureTcp('127.0.0.1', board.port, KEY))
    client.configure(5, 200, 4, 0)
    with pytest.raises(ConnectionError, match='changed or repeated'):
        client.inspect(3)
    client.close()


def test_system_never_uses_plain_tcp_when_a_key_is_saved(program, tmp_path, monkeypatch):
    import relay_link
    import system
    saved = tmp_path / 'cloud-broker.json'
    saved.write_text(json.dumps({'key': KEY.hex()}))
    key = relay_link.saved_key(saved)
    assert key == KEY and relay_link.saved_key(tmp_path / 'missing.json') is None
    monkeypatch.setattr(relay_link, 'saved_key', lambda: key)
    with pytest.raises(ConnectionError, match='same key'):
        system.open_tcp('127.0.0.1', TcpBoard(program, encrypted=False).port, tmp_path, lambda: 1)
    link = system.open_tcp('127.0.0.1', TcpBoard(program).port, tmp_path, lambda: 1)
    assert link.encrypted
    link.close()
