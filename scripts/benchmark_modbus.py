"""Run the MCT431 Modbus TCP register benchmark on ESP32 B."""
import argparse
import socket
import struct
import threading
from pathlib import Path

from benchmark_tcp import clock, matrix, run_trial, send_segment, used_ids

PORT = 502
UNIT = 1
READ = 0x03
WRITE = 0x10
REQUEST_ADDRESS = 0
RESULT_ADDRESS = 100
MBAP = struct.Struct(">HHHB")


def adu(transaction, pdu):
    return MBAP.pack(transaction, 0, len(pdu) + 1, UNIT) + pdu


class ModbusConnection:
    def __init__(self, peer, events):
        self.peer = peer
        self.events = events
        self.transaction = 1
        self.pending = {}
        self.acknowledged = set()
        self.stopping = threading.Event()
        self.errors = []

    def send(self, record):
        seq, = struct.unpack_from(">I", record, 2)
        count = len(record) // 2
        write_id = self.transaction
        read_id = write_id + 1
        self.transaction += 2
        write_pdu = struct.pack(">BHHB", WRITE, REQUEST_ADDRESS, count, len(record))
        read_pdu = struct.pack(">BHH", READ, RESULT_ADDRESS, count + 1)
        self.pending[write_id] = (WRITE, seq, count, record[:6])
        self.pending[read_id] = (READ, seq, count, record[:6])
        for transaction, kind, pdu in (
            (write_id, "modbus_write_sent", write_pdu + record),
            (read_id, "modbus_read_sent", read_pdu),
        ):
            frame = adu(transaction, pdu)
            when = clock()
            self.peer.sendall(frame)
            self.events.append((when, kind, seq, frame.hex()))

    def receive(self):
        buffer = bytearray()
        try:
            while True:
                chunk = self.peer.recv(8192)
                when = clock()
                if not chunk:
                    if self.stopping.is_set():
                        return
                    raise ConnectionError("Unexpected EOF from the Modbus server.")
                buffer.extend(chunk)
                while len(buffer) >= MBAP.size:
                    transaction, protocol, size, unit = MBAP.unpack_from(buffer)
                    if protocol != 0 or unit != UNIT or not 2 <= size <= 254:
                        raise ConnectionError("Invalid Modbus TCP header.")
                    end = 6 + size
                    if len(buffer) < end:
                        break
                    frame = bytes(buffer[:end])
                    del buffer[:end]
                    self.response(transaction, when, frame)
        except OSError as error:
            if not self.stopping.is_set():
                self.errors.append(error)

    def response(self, transaction, when, frame):
        pdu = frame[MBAP.size:]
        pending = self.pending.pop(transaction, None)
        if pending is None:
            raise ConnectionError(f"Unexpected Modbus transaction {transaction}.")
        function, seq, count, identity = pending
        if pdu[0] != function:
            raise ConnectionError(f"Modbus transaction {transaction} returned {pdu.hex()}.")

        if function == WRITE:
            if pdu != struct.pack(">BHH", WRITE, REQUEST_ADDRESS, count):
                raise ConnectionError("Write acknowledgement did not match the request.")
            self.acknowledged.add(transaction)
            self.events.append((when, "modbus_write_ack", seq, frame.hex()))
            return

        byte_count = 2 * (count + 1)
        if transaction - 1 not in self.acknowledged or len(pdu) != 2 + byte_count or pdu[1] != byte_count:
            raise ConnectionError("Read response did not match the acknowledged write.")
        self.acknowledged.remove(transaction - 1)
        self.events.append((when, "modbus_result", seq, frame.hex()))
        status, = struct.unpack_from(">H", pdu, 2)
        record = pdu[4:]
        if status == 1 and record[:6] == identity:
            self.events.append((when, "rx", seq, record.hex()))
        elif status == 2:
            self.events.append((when, "modbus_rejected", seq, ""))
        else:
            self.events.append((when, "modbus_stale", seq, ""))


def exchange_modbus(host, frames, rate, mode, events, start, stop, transport):
    with socket.create_connection((host, PORT), timeout=3) as peer:
        peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        connection = ModbusConnection(peer, events)
        events.append((clock(), "connected", start, ""))
        reader = threading.Thread(target=connection.receive)
        reader.start()
        try:
            send_segment(connection.send, frames, rate, mode, events, start, stop,
                         transport, connection.errors)
        finally:
            connection.stopping.set()
            try:
                peer.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            reader.join()
        if connection.errors:
            raise connection.errors[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    used = used_ids(args.output)
    for number, conditions in enumerate(matrix(), 1):
        run_trial(args.host, args.output, "modbus-tcp", conditions, used, f"{number}/36",
                  port=PORT, run_exchange=exchange_modbus)


if __name__ == "__main__":
    main()
