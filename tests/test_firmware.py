"""Firmware updates: the gateway's Python code against the board's C code, then the whole gateway."""
import concurrent.futures
import hashlib
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import firmware
import system as system_module
from firmware import BEGIN, DATA, FINISH, MESSAGE, REPLY_MESSAGE, UpdateRefused
from relay_link import NotSetUp
from server import create_app
from system import ProductionSystem
from test_system import Inspector, Source, wait

BOARD = Path(__file__).resolve().parents[1] / 'Inspection_ESP'
BOOT = 7


def make_image(size=5000, project=b'inspection_esp', version=b'2.0.0'):
    body = bytearray(b'\xe9' + bytes(31) + bytes.fromhex('3254cdab') + bytes(12))
    body += version.ljust(32, b'\0') + project.ljust(32, b'\0')
    body += bytes(index % 251 for index in range(size - len(body) - 32))
    return bytes(body) + hashlib.sha256(body).digest()


@pytest.fixture(scope='module')
def program(tmp_path_factory):
    target = tmp_path_factory.mktemp('firmware') / 'firmware_peer.exe'
    subprocess.run([sys.executable, '-m', 'ziglang', 'cc', '-std=c11', '-Wall', '-Wextra', '-Werror',
                    '-I', BOARD / 'main', BOARD / 'main/firmware_update.c', BOARD / 'tests/firmware_peer.c',
                    '-o', target], check=True)
    return target


class Client:
    """Stands for InspectionClient, with the C code at the other end."""
    boot = BOOT

    def __init__(self, program, lose=()):
        self.process = subprocess.Popen([program], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.firmware_messages, self.arriving = [], []
        self.lose, self.count = set(lose), 0
        self.flash = None
        self.words = []

    def line(self, text):
        self.process.stdin.write(text + '\n')
        self.process.stdin.flush()
        self.words = self.process.stdout.readline().split()
        return self.words

    def send(self, payload, prefix=''):
        self.count += 1
        if self.count in self.lose:
            return
        words = self.line(prefix + payload.hex())
        if 'flash' in words:
            self.flash = bytes.fromhex(words[words.index('flash') + 1])
            words = words[words.index('flash') + 2:]
        self.arriving += [bytes.fromhex(word) for word in words if word not in ('other', 'dropped')]

    def poll(self):
        if self.arriving:
            self.firmware_messages.append(self.arriving.pop(0))
        else:
            time.sleep(.01)


@pytest.fixture
def connect(program):
    clients = []
    yield lambda **options: clients.append(Client(program, **options)) or clients[-1]
    for client in clients:
        client.process.kill()


def answer(client, payload, prefix=''):
    client.send(payload, prefix)
    return REPLY_MESSAGE.unpack(client.arriving.pop())[2:]


def begin(size):
    return MESSAGE.pack(BEGIN, BOOT) + struct.pack('>I', size)


def block(offset, data):
    return MESSAGE.pack(DATA, BOOT) + struct.pack('>I', offset) + data


def test_image_arrives_complete_even_when_messages_are_lost(connect, monkeypatch):
    monkeypatch.setattr(firmware, 'RETRY', .4)
    image = make_image()
    for lost in ((), (1, 3, 6), (3, 4, 5, 6, 8, 10)):
        client, progress = connect(lose=lost), []
        assert firmware.read_info(client) == {'version': '1.2.3', 'slot': 1, 'returned': True}
        firmware.send_image(client, image, progress.append)
        assert client.flash == image and progress[-1] == len(image)


def test_board_refuses_wrong_large_and_damaged_images(connect):
    for image, reason in ((b'\0' + make_image()[1:], 'not made for this station'), (make_image(9000), 'not made'),
                          (make_image()[:-1] + b'\xff', 'damaged')):
        client = connect()
        with pytest.raises(UpdateRefused, match=reason):
            firmware.send_image(client, image)
        assert client.flash is None
        firmware.send_image(client, make_image())     # A refusal does not block the next update.
        assert client.flash == make_image()


def test_board_rules(connect):
    client, image = connect(), make_image(2048)
    assert answer(client, block(0, image[:1024])) == (DATA, 2, 0)            # Nothing was begun.
    assert answer(client, MESSAGE.pack(FINISH, BOOT)) == (FINISH, 2, 0)
    assert answer(client, begin(2048), prefix='-') == (BEGIN, 1, 0)          # Busy, or not encrypted.
    assert answer(client, begin(0)) == (BEGIN, 3, 0)
    assert answer(client, begin(2048)) == answer(client, begin(2048)) == (BEGIN, 0, 0)
    assert answer(client, block(0, image[:1024])) == (DATA, 0, 1024)
    assert answer(client, block(0, image[:1024])) == (DATA, 0, 1024)         # Repeated: not written twice.
    assert answer(client, block(1500, image[1500:])) == (DATA, 0, 1024)      # Gap: not written.
    assert answer(client, MESSAGE.pack(FINISH, BOOT)) == (FINISH, 2, 1024)   # Incomplete.
    assert client.line('end') == ['dropped']                                 # The link ended.
    assert answer(client, block(1024, image[1024:])) == (DATA, 2, 1024)
    assert answer(client, begin(1500)) == (BEGIN, 0, 0)
    assert answer(client, block(0, image[:1024]))[1] == 0
    assert answer(client, block(1024, image[1024:]))[1] == 3                 # More data than announced.
    assert client.line((bytes([DATA]) + bytes(4) + b'\0\0\0\1' + bytes(8)).hex()) == []    # Another boot.
    assert client.line(b'\x13\0\0\0\7'.hex()) == ['other']                   # A heartbeat.


def test_gateway_checks_the_file_first():
    assert firmware.check_image(make_image()) == '2.0.0'
    damaged = bytearray(make_image())
    damaged[3000] ^= 1
    for image, reason in ((b'text file', 'not an ESP32 firmware'), (make_image(project=b'esp32_production'), 'not for station B'),
                          (bytes(damaged), 'damaged'), (make_image()[:-10], 'damaged'),
                          (make_image(firmware.SLOT_SIZE + 1), 'too large')):
        with pytest.raises(UpdateRefused, match=reason):
            firmware.check_image(image)


class Updatable(Inspector):
    """slots: the slot B runs each time the gateway connects; None means that it does not answer."""
    encrypted = True
    slots = []
    release = None
    refusal = None

    def __init__(self, *args):
        super().__init__(*args)
        slot = self.slots.pop(0)
        if slot is None:
            # A board that still waits for its previous link looks like one with a wrong key.
            raise NotSetUp('no answer')
        self.info = {'version': f'1.{slot}', 'slot': slot, 'returned': False}

    def submit(self, op, *args, identifier=None):
        if op != 'run':
            return super().submit(op, *args, identifier=identifier or self.last_id + 1)
        future = concurrent.futures.Future()
        if args[0] is firmware.read_info:
            future.set_result(self.info)
        else:
            def finish():
                self.release.wait(5)
                if self.refusal:
                    future.set_exception(self.refusal)
                else:
                    args[2](len(args[1]))
                    future.set_result(None)
            threading.Thread(target=finish).start()
        return future


@pytest.fixture
def updatable(tmp_path, monkeypatch):
    monkeypatch.setattr(system_module.time, 'sleep', lambda seconds, real=time.sleep: real(min(seconds, .01)))
    made = []

    def make(slots, refusal=None):
        Updatable.slots, Updatable.refusal, Updatable.release = list(slots), refusal, threading.Event()
        system = ProductionSystem(tmp_path, Source, Updatable)
        made.append(system)
        system.connect('COM9', '127.0.0.1')
        return system
    yield make
    for system in made:
        system.close()


@pytest.mark.parametrize('slots,state', [([0, None, None, 1], 'completed'), ([0, None, 0], 'returned')])
def test_update_reports_what_the_board_really_runs(updatable, slots, state):
    system = updatable(slots)
    system.update_firmware(make_image())
    assert system.snapshot()['update']['state'] == 'sending'
    for attempt in (lambda: system.command('stop'), lambda: system.connect('COM9', 'x'),
                    lambda: system.change_mode('benchmark')):
        with pytest.raises(ValueError, match='firmware update'):
            attempt()
    with pytest.raises(ValueError, match='already running'):
        system.update_firmware(make_image())
    Updatable.release.set()
    wait(lambda: not system.updating)
    status = system.snapshot()
    assert status['update']['state'] == state and status['firmware']['slot'] == slots[-1]
    assert status['connected'] and status['state'] == 'Idle' and not status['configured']
    system.command('stop')


def test_lost_link_during_an_update_is_tried_again(updatable, monkeypatch):
    system = updatable([0, None, None, None, 0, 1])
    first, submit = system.inspector, Updatable.submit
    Updatable.release.set()

    def broken(self, op, *args, identifier=None):
        if self is first and op == 'run' and args[0] is firmware.send_image:
            self.failure = ConnectionError('Inspector disconnected')
            future = concurrent.futures.Future()
            future.set_exception(self.failure)
            return future
        return submit(self, op, *args, identifier=identifier)
    monkeypatch.setattr(Updatable, 'submit', broken)
    system.update_firmware(make_image())
    wait(lambda: not system.updating)
    assert system.update['state'] == 'completed' and system.state == 'Idle' and system.connected
    assert [item['event'] for item in system.events].count('firmware_update_retry') == 1


def test_refused_update_keeps_the_link(updatable):
    system = updatable([0], UpdateRefused('damaged'))
    system.update_firmware(make_image())
    Updatable.release.set()
    wait(lambda: not system.updating)
    assert system.update['state'] == 'failed' and system.update['message'] == 'damaged'
    assert system.connected and system.state == 'Idle'


def test_missing_board_becomes_a_fault(updatable, monkeypatch):
    monkeypatch.setattr(system_module, 'UPDATE_WAIT', .2)
    system = updatable([0] + [None] * 500)
    system.update_firmware(make_image())
    Updatable.release.set()
    wait(lambda: system.state == 'Fault')
    assert system.update['state'] == 'failed' and 'did not come back' in system.fault


def test_update_needs_idle_encryption_and_a_connection(updatable):
    system = updatable([0])
    system.inspector.encrypted = False
    with pytest.raises(ValueError, match='encrypted'):
        system.update_firmware(make_image())
    system.inspector.encrypted = True
    system.state = 'Running'
    with pytest.raises(ValueError, match='Idle'):
        system.update_firmware(make_image())
    system.state = 'Idle'
    system.firmware = None
    with pytest.raises(ValueError, match='USB'):
        system.update_firmware(make_image())


def test_http_accepts_firmware_only_from_this_pc(updatable):
    system = updatable([0, 1])
    image, kind = make_image(), {'content-type': 'application/octet-stream'}
    with TestClient(create_app(system), client=('192.168.1.99', 5000)) as other:
        assert other.post('/api/firmware', content=image, headers=kind).status_code == 403
    with TestClient(create_app(system), client=('127.0.0.1', 5000)) as page:
        assert page.post('/api/firmware', content=image, headers={'content-type': 'text/plain'}).status_code == 415
        assert page.post('/api/firmware', content=b'x', headers=kind).status_code == 409
        assert page.post('/api/firmware', content=bytes(firmware.SLOT_SIZE + 1), headers=kind).status_code == 409
        reply = page.post('/api/firmware', content=image, headers=kind)
        assert reply.status_code == 200 and reply.json()['update']['version'] == '2.0.0'
        Updatable.release.set()
        wait(lambda: not system.updating)
        assert page.get('/api/status').json()['update']['state'] == 'completed'
    reasons = [item['reason'] for item in system.events if item['event'] == 'command_rejected']
    assert reasons[0] == 'Not sent from the gateway PC'
