"""Encrypted inspection messages to ESP32 B, over direct TCP or through an internet broker.

SecureTcp and RelayConnection behave like the plain TCP socket that InspectionClient uses, so the
inspection protocol is the same on every link. The message format is in docs/encryption.md.
"""
import hashlib
import hmac
import json
import queue
import secrets
import socket
import ssl
import struct
import time
from pathlib import Path

import paho.mqtt.client as mqtt
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SETTINGS = Path(__file__).resolve().parents[1] / '.tools/cloud-broker.json'
ACCOUNT = 'cloud-gateway'
BOARD = 'esp32-b'
OPEN, ACCEPT, DATA = 1, 2, 3
HEADER = struct.Struct('>B8sQ')
START = b'\0'
MAX_MESSAGE = 161


def topics(link):
    """Topic to B and topic from B."""
    return f'mct431/link/{link}/to-b', f'mct431/link/{link}/from-b'


class SecureSession:
    """The gateway's half of the handshake and the encrypted messages."""
    def __init__(self, key):
        if len(key) != 32:
            raise ValueError('The relay key must be 32 bytes')
        self.key = key
        self.nonce = secrets.token_bytes(16)
        self.id = None
        self.sent = self.received = 0

    def mac(self, label, *parts):
        return hmac.new(self.key, label + b''.join(parts), hashlib.sha256).digest()

    def open(self):
        return bytes([OPEN]) + self.nonce + self.mac(b'mct431-open', self.nonce)[:16]

    def accept(self, message):
        """Check B's answer. A message for another session returns False."""
        if self.id or len(message) != 49 or message[0] != ACCEPT or message[1:17] != self.nonce:
            return False
        other = message[17:33]
        if not hmac.compare_digest(message[33:], self.mac(b'mct431-accept', self.nonce, other)[:16]):
            return False
        self.id = other[:8]
        self.send_key = AESGCM(self.mac(b'mct431-to-b', self.nonce, other))
        self.receive_key = AESGCM(self.mac(b'mct431-from-b', self.nonce, other))
        return True

    def seal(self, payload):
        self.sent += 1
        header = HEADER.pack(DATA, self.id, self.sent)
        return header + self.send_key.encrypt(struct.pack('>4xQ', self.sent), payload, header)

    def receive(self, message):
        """Return the payload, or None for a repeated, damaged or foreign message."""
        if not self.id or len(message) < HEADER.size + 16:
            return None
        header = message[:HEADER.size]
        kind, session, counter = HEADER.unpack(header)
        if kind != DATA or session != self.id or counter <= self.received:
            return None
        try:
            payload = self.receive_key.decrypt(struct.pack('>4xQ', counter), message[HEADER.size:], header)
        except InvalidTag:
            return None
        self.received = counter
        return payload


def saved_key(path=SETTINGS):
    """The key shared with B, or None before scripts/setup_relay.py has been used."""
    if not path.is_file():
        return None
    key = json.loads(path.read_text(encoding='utf-8')).get('key')
    return bytes.fromhex(key) if key else None


class NotSetUp(ConnectionError):
    """Waiting does not help."""


class SecureTcp:
    """A TCP connection to B that carries only encrypted messages. It never falls back to plain TCP."""
    def __init__(self, host, port, key, timeout=3):
        self.session = SecureSession(key)
        self.buffer = b''
        self.timeout = timeout
        self.socket = socket.create_connection((host, port), timeout=timeout)
        try:
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.send_frame(self.session.open())
            try:
                answer = self.receive_frame()
            except (ConnectionError, socket.timeout):
                answer = b''
            if not self.session.accept(answer):
                raise NotSetUp('ESP32 B did not prove that it has the same key. Run scripts/setup_relay.py '
                                      'with B on USB, or close the other gateway that is using B')
            self.send_frame(self.session.seal(START))
        except Exception:
            self.socket.close()
            raise

    def send_frame(self, message):
        self.socket.sendall(struct.pack('>H', len(message)) + message)

    def receive_frame(self):
        deadline = time.monotonic() + self.timeout
        while True:
            if len(self.buffer) >= 2:
                size = struct.unpack_from('>H', self.buffer)[0]
                if not size or size > MAX_MESSAGE:
                    raise ConnectionError('ESP32 B sent an invalid message')
                if len(self.buffer) >= 2 + size:
                    message, self.buffer = self.buffer[2:2 + size], self.buffer[2 + size:]
                    return message
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout
            self.socket.settimeout(remaining)
            data = self.socket.recv(512)
            if not data:
                raise ConnectionError('Inspector disconnected; active outcome is unknown')
            self.buffer += data

    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        """Send one framed inspection message."""
        self.socket.settimeout(3)
        self.send_frame(self.session.seal(data[2:]))

    def recv(self, size):
        """Return one message with its length prefix, as plain TCP would."""
        payload = self.session.receive(self.receive_frame())
        if not payload:
            raise ConnectionError('A message from ESP32 B was changed or repeated on the way')
        return struct.pack('>H', len(payload)) + payload

    def close(self):
        try:
            self.socket.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.socket.close()


def load_settings(path=SETTINGS):
    if not path.is_file():
        raise NotSetUp('The internet link is not set up. See docs/two-networks.md')
    settings = json.loads(path.read_text(encoding='utf-8'))
    if 'key' not in settings:
        raise NotSetUp('Give ESP32 B its key first: scripts/setup_relay.py')
    return settings


class RelayConnection:
    def __init__(self, settings=None, timeout=10):
        settings = settings or load_settings()
        self.outgoing, incoming = topics(settings['link'])
        self.session = SecureSession(bytes.fromhex(settings['key']))
        self.messages = queue.Queue()
        self.failure = None
        self.timeout = 0.1
        self.closed = False
        ready = queue.Queue()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                                  client_id=f'{ACCOUNT}-{secrets.token_hex(4)}', reconnect_on_failure=False)
        self.client.username_pw_set(ACCOUNT, settings['accounts'][ACCOUNT])
        if settings.get('tls', True):
            self.client.tls_set_context(ssl.create_default_context(cafile=settings.get('ca')))
        self.client.on_socket_open = lambda c, u, sock: sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def on_connect(client, userdata, flags, reason, properties):
            if reason.is_failure:
                ready.put(f'The internet broker refused the login: {reason}')
            else:
                client.subscribe(incoming, 1)

        def on_disconnect(client, userdata, flags, reason, properties):
            if not self.closed:
                self.failure = f'Lost the internet broker: {reason}'
                ready.put(self.failure)
        self.client.on_connect = on_connect
        self.client.on_subscribe = lambda c, u, mid, codes, p: ready.put(
            'The internet broker refused the topic' if codes[0].is_failure else None)
        self.client.on_disconnect = on_disconnect
        self.client.on_message = lambda c, u, message: self.messages.put(message.payload)
        self.client.connect_timeout = timeout
        try:
            self.client.connect(settings['host'], settings['port'], keepalive=20)
        except OSError as error:
            raise ConnectionError(f'Cannot reach the internet broker: {error}') from error
        self.client.loop_start()
        try:
            try:
                failure = ready.get(timeout=timeout)
            except queue.Empty:
                failure = 'The internet broker did not answer'
            if failure:
                raise ConnectionError(failure)
            self.handshake(timeout)
        except Exception:
            self.close()
            raise

    def handshake(self, timeout):
        deadline = time.monotonic() + timeout
        repeat = 0
        while time.monotonic() < deadline:
            if time.monotonic() >= repeat:
                self.publish(self.session.open())
                repeat = time.monotonic() + 2
            try:
                if self.session.accept(self.messages.get(timeout=0.1)):
                    self.publish(self.session.seal(START))
                    return
            except queue.Empty:
                pass
        raise ConnectionError('ESP32 B did not answer through the internet. Check that it is on, '
                              'has internet access and is not connected directly')

    def publish(self, message):
        if self.failure:
            raise ConnectionError(self.failure)
        if self.client.publish(self.outgoing, message, qos=1).rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError('Could not send to the internet broker')

    # The part of the socket interface that InspectionClient uses.
    def settimeout(self, timeout):
        self.timeout = timeout

    def sendall(self, data):
        """Send one framed inspection message."""
        self.publish(self.session.seal(data[2:]))

    def recv(self, size):
        """Return one message with its length prefix, as it would arrive over TCP."""
        deadline = time.monotonic() + self.timeout
        while True:
            if self.failure:
                raise ConnectionError(self.failure)
            try:
                payload = self.session.receive(self.messages.get(timeout=max(0, deadline - time.monotonic())))
            except queue.Empty:
                raise socket.timeout from None
            if payload:
                return struct.pack('>H', len(payload)) + payload

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            if self.session.id and not self.failure:
                # An empty message tells B that the session has ended.
                self.client.publish(self.outgoing, self.session.seal(b''), qos=1).wait_for_publish(timeout=1)
        except (ValueError, RuntimeError):
            pass
        self.client.disconnect()
        self.client.loop_stop()
