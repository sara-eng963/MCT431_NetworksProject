"""Send new firmware to ESP32 B over the encrypted gateway link. See docs/wireless-updates.md."""
import hashlib
import struct
import time

QUERY, INFO, BEGIN, DATA, FINISH, REPLY = range(22, 28)
MESSAGE = struct.Struct('>BI')
INFO_MESSAGE = struct.Struct('>BIBB32s')
REPLY_MESSAGE = struct.Struct('>BIBBI')
PROJECT = 'inspection_esp'
SLOT_SIZE = 0x1f0000
BLOCK = 1024
RETRY = 2       # seconds without an answer before sending again
TRIES = 10      # B also gives up after 20 s of silence.
WINDOW = 4      # B queues 8 messages on the internet link, and heartbeats need room too.
ERRORS = {1: 'ESP32 B is inspecting a part, or the link is not encrypted',
          2: 'ESP32 B lost track of the update. Start it again',
          3: 'ESP32 B refused the file: it is not made for this station',
          4: 'ESP32 B could not write its flash memory',
          5: 'ESP32 B refused the file: it is damaged'}


class UpdateRefused(ValueError):
    """The link still works and B keeps its current firmware."""


def text(value):
    return value.split(b'\0')[0].decode('ascii', 'replace')


def check_image(image):
    """Check a firmware.bin before sending it. Return its version."""
    if len(image) < 320 or image[0] != 0xe9 or image[32:36] != bytes.fromhex('3254cdab'):
        raise UpdateRefused('This is not an ESP32 firmware file. Choose firmware.bin')
    project = text(image[80:112])
    if project != PROJECT:
        raise UpdateRefused(f'This firmware is for "{project}", not for station B')
    if len(image) > SLOT_SIZE:
        raise UpdateRefused('This firmware is too large for ESP32 B')
    if hashlib.sha256(image[:-32]).digest() != image[-32:]:
        raise UpdateRefused('This firmware file is damaged or incomplete')
    return text(image[48:80])


def wait(client, kind, seconds, accept=lambda fields: True):
    """Return the next matching firmware message, or None."""
    layout = INFO_MESSAGE if kind == INFO else REPLY_MESSAGE
    end = time.monotonic() + seconds
    while True:
        while client.firmware_messages:
            payload = client.firmware_messages.pop(0)
            if payload[0] == kind and len(payload) == layout.size:
                fields = layout.unpack(payload)
                if fields[1] == client.boot and accept(fields):
                    return fields
        if time.monotonic() >= end:
            return None
        client.poll()


def read_info(client):
    """Return what B runs, or None for firmware that cannot be updated over the link."""
    client.firmware_messages.clear()
    for _ in range(3):
        client.send(MESSAGE.pack(QUERY, client.boot))
        info = wait(client, INFO, RETRY / 2)
        if info:
            return {'version': text(info[4]), 'slot': info[2], 'returned': bool(info[3])}
    return None


def check_reply(reply, link='ESP32 B stopped answering. It keeps its current firmware'):
    if reply is None:
        raise TimeoutError(link)
    if reply[3]:
        raise UpdateRefused(ERRORS.get(reply[3], f'ESP32 B refused the update ({reply[3]})'))
    return reply[4]


def send_image(client, image, progress=lambda sent: None):
    """Send the image and wait until B has checked it. B then restarts."""
    client.firmware_messages.clear()
    for _ in range(4):
        client.send(MESSAGE.pack(BEGIN, client.boot) + struct.pack('>I', len(image)))
        reply = wait(client, REPLY, RETRY, lambda fields: fields[2] == BEGIN)
        if reply:
            break
    check_reply(reply)
    received = sent = 0
    while received < len(image):
        while sent < len(image) and sent - received < WINDOW * BLOCK:
            client.send(MESSAGE.pack(DATA, client.boot) + struct.pack('>I', sent) + image[sent:sent + BLOCK])
            sent += BLOCK
        # Continue from the last block that B confirmed if nothing moves.
        for _ in range(TRIES):
            reply = wait(client, REPLY, RETRY, lambda fields: fields[2] == DATA and (fields[3] or fields[4] > received))
            if reply:
                break
            for offset in range(received, min(sent, len(image)), BLOCK):
                client.send(MESSAGE.pack(DATA, client.boot) + struct.pack('>I', offset) + image[offset:offset + BLOCK])
        received = check_reply(reply)
        progress(received)
    for _ in range(3):
        client.send(MESSAGE.pack(FINISH, client.boot))
        reply = wait(client, REPLY, 5, lambda fields: fields[2] == FINISH)
        if reply:
            break
    check_reply(reply)
