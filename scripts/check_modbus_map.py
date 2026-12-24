"""Check docs/modbus-registers.md against the Modbus server on ESP32 B."""
import argparse
import json
import socket
import struct
from pathlib import Path

from benchmark_modbus import MBAP, PORT, READ, WRITE, adu
from benchmark_tcp import corrupt_payload, request

SIZES = {16: 13, 64: 37, 128: 69}


class Client:
    def __init__(self, host, port=PORT):
        self.peer = socket.create_connection((host, port), timeout=3)
        self.transaction = 0

    def exchange(self, pdu):
        self.transaction += 1
        self.peer.sendall(adu(self.transaction, pdu))
        transaction, protocol, size, unit = MBAP.unpack(self.receive(MBAP.size))
        if (transaction, protocol, unit) != (self.transaction, 0, 1):
            raise ValueError("Unexpected Modbus header")
        return self.receive(size - 1)

    def receive(self, size):
        data = b""
        while len(data) < size:
            chunk = self.peer.recv(size - len(data))
            if not chunk:
                raise ConnectionError("Connection closed")
            data += chunk
        return data

    def write(self, record, address=0):
        return self.exchange(struct.pack(">BHHB", WRITE, address, len(record) // 2, len(record)) + record)

    def read(self, address, count):
        return self.exchange(struct.pack(">BHH", READ, address, count))

    def closes(self, data):
        self.peer.sendall(data)
        try:
            return self.peer.recv(1) == b""
        except ConnectionResetError:
            return True


def check(host, port=PORT):
    """Yield (name, passed) for every rule in the document."""
    client = Client(host, port)
    yield "Status is 0 before the first write", client.read(100, 1) == bytes([READ, 2, 0, 0])
    for number, (size, registers) in enumerate(SIZES.items(), 1):
        record = request(0x4D42, number, size, "modbus-tcp")
        reply = client.write(record)
        result = client.read(100, registers + 1)
        fields = struct.unpack(">HHIH", result[2:12])
        yield (f"{size}-byte record: {registers} registers, status 1, same record returned",
               reply == struct.pack(">BHH", WRITE, 0, registers) and result[2:] == b"\0\1" + record and
               fields == (1, 0x4D42, number, size))
    bad = corrupt_payload(request(0x4D42, 9, 64, "modbus-tcp"), "modbus-tcp")
    accepted = client.write(bad) == struct.pack(">BHH", WRITE, 0, 37)
    yield ("Corrupted record: write succeeds, status 2, old result cleared",
           accepted and client.read(100, 70)[2:] == b"\0\2" + bytes(138))
    good = request(0x4D42, 10, 16, "modbus-tcp")
    for name, pdu, code in (
        ("Unsupported function 0x06 gives exception 01", b"\x06\0\0\0\1", 1),
        ("Reading the request block gives exception 02", struct.pack(">BHH", READ, 0, 1), 2),
        ("Reading past address 169 gives exception 02", struct.pack(">BHH", READ, 169, 2), 2),
        ("Writing the result block gives exception 02",
         struct.pack(">BHHB", WRITE, 100, 13, 26) + good, 2),
        ("Writing 12 registers gives exception 03", struct.pack(">BHHB", WRITE, 0, 12, 24) + good[:24], 3),
        ("Reading 71 registers gives exception 03", struct.pack(">BHH", READ, 100, 71), 3),
    ):
        yield name, client.exchange(pdu) == bytes([pdu[0] | 0x80, code])
    client.write(good)
    client.peer.close()
    fresh = Client(host, port)
    yield "A new connection cannot read the old result", fresh.read(100, 1) == bytes([READ, 2, 0, 0])
    yield "Wrong unit ID closes the connection", fresh.closes(MBAP.pack(9, 0, 6, 2) + struct.pack(">BHH", READ, 100, 1))
    fresh.peer.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--output", type=Path, help="Also save the results as JSON")
    args = parser.parse_args()
    results = []
    for name, passed in check(args.host):
        results.append(dict(test=name, passed=passed))
        print(f"{'PASS' if passed else 'FAIL'}  {name}", flush=True)
    if args.output:
        args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    passed = sum(item["passed"] for item in results)
    print(f"{passed}/{len(results)} checks passed")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
