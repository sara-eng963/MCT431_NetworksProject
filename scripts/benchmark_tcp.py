"""Record the MCT431 TCP or UDP matrix from the ESP32 B benchmark services."""
import argparse
import csv
import json
import secrets
import socket
import struct
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Gateway"))
from protocol import encode_atr

COUNT = 500
DEADLINE_NS = 1_000_000_000
PAUSE_NS = 250_000_000
FAULTS = {100: "omit", 200: "duplicate", 300: "corrupt", 400: "reconnect"}
PORT = 9001
PORTS = {"tcp": PORT, "udp": 9002}
clock = time.perf_counter_ns


def matrix():
    for repeat in range(1, 4):
        for size in (64, 16, 128):
            for rate in (50, 10):
                for mode in ("normal", "fault"):
                    yield size, rate, mode, repeat


def request(test_id, seq, size, transport="tcp"):
    data = bytes((seq + i) % 256 for i in range(size))
    record = encode_atr(data, seq, test_id)
    return struct.pack(">H", len(record)) + record if transport == "tcp" else record


def corrupt_payload(frame, transport):
    # Change one bit after the ATR CRC has already been computed.
    offset = 10 if transport == "tcp" else 8
    return frame[:offset] + bytes([frame[offset] ^ 1]) + frame[offset + 1:]


def wait_until(when):
    remaining = when - clock()
    if remaining > 0:
        time.sleep(remaining / 1e9)


def receive_frames(peer, events, stopping, errors):
    buffer = bytearray()
    try:
        while True:
            chunk = peer.recv(8192)
            timestamp = clock()
            if not chunk:
                if stopping.is_set():
                    return
                raise ConnectionError("Unexpected EOF from the benchmark service")
            buffer.extend(chunk)
            while len(buffer) >= 2:
                size, = struct.unpack_from(">H", buffer)
                if not 10 <= size <= 138:
                    raise ConnectionError(f"Invalid reply frame length {size}")
                if len(buffer) < size + 2:
                    break
                frame = bytes(buffer[:size + 2])
                del buffer[:size + 2]
                seq, = struct.unpack_from(">I", frame, 4)
                events.append((timestamp, "rx", seq, frame.hex()))
    except OSError as error:
        if not stopping.is_set():
            errors.append(error)


def receive_datagrams(peer, events, stopping, errors):
    try:
        while not stopping.is_set():
            try:
                frame = peer.recv(65535)
            except socket.timeout:
                continue
            timestamp = clock()
            seq = struct.unpack_from(">I", frame, 2)[0] if len(frame) >= 6 else -1
            events.append((timestamp, "rx", seq, frame.hex()))
    except OSError as error:
        if not stopping.is_set():
            errors.append(error)


def send_segment(send, frames, rate, mode, events, start, stop, transport, errors):
    interval = 1_000_000_000 // rate
    base = clock()
    timestamp = base
    for seq in range(start, stop):
        wait_until(base + (seq - start) * interval)
        if errors:
            raise errors[0]
        fault = FAULTS.get(seq) if mode == "fault" else None
        frame = frames[seq]
        if fault == "omit":
            events.append((clock(), "omit", seq, ""))
            continue
        if fault == "corrupt":
            frame = corrupt_payload(frame, transport)
        event = "tx_corrupt" if fault == "corrupt" else "tx"
        timestamp = clock()
        send(frame)
        events.append((timestamp, event, seq, frame.hex()))
        if fault == "duplicate":
            timestamp = clock()
            send(frame)
            events.append((timestamp, "tx_duplicate", seq, frame.hex()))
    if stop == COUNT:
        wait_until(timestamp + DEADLINE_NS + interval)
    else:
        wait_until(base + (stop - start) * interval)
        events.append((clock(), "disconnect", stop, ""))


def exchange(host, frames, rate, mode, events, start, stop, transport="tcp"):
    errors = []
    stopping = threading.Event()
    endpoint = (host, PORTS[transport])
    tcp = transport == "tcp"
    peer = socket.create_connection(endpoint, timeout=3) if tcp else socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    with peer:
        if tcp:
            peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        else:
            peer.connect(endpoint)
            peer.settimeout(0.1)
        # For UDP this marks a locally opened socket. It involves no handshake.
        events.append((clock(), "connected", start, ""))
        receive = receive_frames if tcp else receive_datagrams
        send = peer.sendall if tcp else peer.send
        reader = threading.Thread(target=receive, args=(peer, events, stopping, errors))
        reader.start()
        try:
            send_segment(send, frames, rate, mode, events, start, stop, transport, errors)
        finally:
            stopping.set()
            if tcp:
                try:
                    peer.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass
            reader.join()
        if errors:
            raise errors[0]


def collect(host, folder, size, rate, mode, repeat, test_id, transport="tcp", *,
            port=None, run_exchange=exchange):
    frames = [request(test_id, seq, size, transport) for seq in range(COUNT)]
    events = []
    metadata = dict(host=host, port=PORTS[transport] if port is None else port,
                    transport=transport, test_id=test_id, payload_bytes=size,
                    requested_rate=rate, mode=mode, repeat=repeat, slots=COUNT,
                    deadline_ms=DEADLINE_NS // 1_000_000,
                    started_utc=datetime.now(timezone.utc).isoformat())
    folder.mkdir(parents=True)
    try:
        if mode == "fault":
            run_exchange(host, frames, rate, mode, events, 0, 400, transport)
            interruption = next(t for t, kind, _, _ in events if kind == "disconnect")
            wait_until(interruption + PAUSE_NS)
            events.append((clock(), "reconnect_attempt", 400, ""))
            run_exchange(host, frames, rate, mode, events, 400, COUNT, transport)
        else:
            run_exchange(host, frames, rate, mode, events, 0, COUNT, transport)
        if not any(kind == "rx" for _, kind, _, _ in events):
            raise ConnectionError("No replies recorded")
    except OSError as error:
        metadata["error"] = str(error)
        raise
    finally:
        with (folder / "events.csv").open("w", newline="", encoding="utf-8") as out:
            writer = csv.writer(out)
            writer.writerow(["monotonic_ns", "event", "sequence", "frame_hex"])
            writer.writerows(sorted(events, key=lambda event: event[0]))
        (folder / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return sum(kind == "rx" for _, kind, _, _ in events)


def used_ids(output):
    return {json.loads(path.read_text(encoding="utf-8"))["test_id"]
            for path in output.glob("**/run.json")}


def run_trial(host, output, transport, condition, used, progress, **options):
    size, rate, mode, repeat = condition
    name = f"{size:03d}B-{rate}pps-{mode}-r{repeat}"
    folder = output / "runs" / name
    if (folder / "run.json").exists():
        saved = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        if saved["host"] != host or saved.get("transport", "tcp") != transport:
            raise ValueError("Use a separate output folder for each host and transport")
        if "error" not in saved and (folder / "events.csv").exists():
            return
    for attempt in range(3):
        if folder.exists():
            archive = output / "interrupted"
            archive.mkdir(exist_ok=True)
            folder.rename(archive / f"{name}-{time.time_ns()}")
        test_id = secrets.randbelow(65535) + 1
        while test_id in used:
            test_id = secrets.randbelow(65535) + 1
        used.add(test_id)
        print(f"{progress} {name} test_id={test_id}", flush=True)
        try:
            replies = collect(host, folder, *condition, test_id, transport, **options)
        except OSError as error:
            print(f"Interrupted: {error}", flush=True)
            if attempt == 2:
                raise
            time.sleep(3)
        else:
            print(f"  {replies} response frames", flush=True)
            return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--transport", choices=PORTS, default="tcp")
    args = parser.parse_args()
    used = used_ids(args.output)
    for number, condition in enumerate(matrix(), 1):
        run_trial(args.host, args.output, args.transport, condition, used, f"{number}/36")


if __name__ == "__main__":
    main()
