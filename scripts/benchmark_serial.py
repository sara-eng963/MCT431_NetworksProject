"""Run the MCT431 USB serial matrix against production station ESP32 A.

Each record is one ATR in a SLIP frame at 115200 baud. The controlled interruption
closes the COM port and reopens it. A stays powered and the cable stays connected.
"""
import argparse
import struct
import threading
from pathlib import Path

import serial

from benchmark_tcp import clock, matrix, run_trial, send_segment, used_ids
from protocol import SlipDecoder, decode_atr, slip_encode

BAUD = 115200


def open_port(port):
    # DTR/RTS drive the ESP32 reset circuit, so release both before opening.
    uart = serial.Serial(port=None, baudrate=BAUD, timeout=0.05, write_timeout=1)
    uart.dtr = False
    uart.rts = False
    uart.port = port
    uart.open()
    return uart


def receive_serial(uart, events, stopping, errors):
    decoder = SlipDecoder()
    seen_errors = 0
    try:
        while not stopping.is_set():
            data = uart.read(max(1, min(256, uart.in_waiting)))
            when = clock()
            for frame in decoder.feed(data):
                try:
                    test_id, seq, _ = decode_atr(frame)
                except ValueError:
                    events.append((when, "rx", -1, frame.hex()))
                    continue
                # A reports production status once per second with test_id 0.
                events.append((when, "rx" if test_id else "station_status", seq, frame.hex()))
            if decoder.errors != seen_errors:
                seen_errors = decoder.errors
                events.append((when, "framing_error", -1, ""))
    except (OSError, struct.error) as error:
        if not stopping.is_set():
            errors.append(error if isinstance(error, OSError) else OSError(str(error)))


def exchange_serial(port, frames, rate, mode, events, start, stop, transport, *, opener=open_port):
    errors = []
    stopping = threading.Event()
    uart = opener(port)
    try:
        # A local port open. Serial has no connection handshake.
        events.append((clock(), "connected", start, ""))
        reader = threading.Thread(target=receive_serial, args=(uart, events, stopping, errors))
        reader.start()

        def send(record):
            wire = slip_encode(record)
            if uart.write(wire) != len(wire):
                raise OSError("Incomplete serial write")

        try:
            send_segment(send, frames, rate, mode, events, start, stop, transport, errors)
        finally:
            stopping.set()
            reader.join()
        if errors:
            raise errors[0]
    finally:
        uart.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True, help="A's COM port; confirm the board's MAC first")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    used = used_ids(args.output)
    for number, condition in enumerate(matrix(), 1):
        run_trial(args.port, args.output, "usb-serial", condition, used, f"{number}/36",
                  port=args.port, run_exchange=exchange_serial)


if __name__ == "__main__":
    main()
