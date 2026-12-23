"""Provision the broker on ESP32 B or verify one application echo per MQTT QoS."""
import argparse
import csv
import json
import queue
import secrets
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
import serial

from mqtt_broker import BOARD, GATEWAY, PROFILE, REPLIES, REQUESTS, ROOT

sys.path.insert(0, str(ROOT / "Gateway"))
from protocol import encode_atr


def provision(port, profile):
    settings = dict(uri=f"mqtt://{profile['host']}:{profile['port']}",
                    username=BOARD, password=profile["accounts"][BOARD])
    command = json.dumps({"mqtt_benchmark": settings}).encode() + b"\n"
    uart = serial.Serial(port=None, baudrate=115200, timeout=0.25, write_timeout=2)
    uart.port = port
    uart.dtr = False
    uart.rts = False
    with uart:
        uart.reset_input_buffer()
        uart.rts = True
        time.sleep(0.12)
        uart.rts = False
        deadline = time.monotonic() + 25
        configured = False
        while time.monotonic() < deadline:
            try:
                msg = json.loads(uart.readline())
            except (UnicodeError, ValueError):
                continue
            if msg.get("setup_required"):
                if not msg.get("saved_network"):
                    raise RuntimeError("Use the Wi-Fi setup window first.")
                uart.write(command)
            elif msg.get("error"):
                raise RuntimeError(f"Board setup failed: {msg['error']}")
            elif msg.get("mqtt_benchmark_configured"):
                configured = True
            elif configured and msg.get("ip"):
                print(f"MQTT broker configured. ESP32 B is at {msg['ip']}.", flush=True)
                return msg["ip"]
    raise TimeoutError("ESP32 B did not acknowledge MQTT configuration and report a Wi-Fi address.")


def smoke(profile, output):
    subscribed = queue.Queue()
    received = queue.Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311)
    client.username_pw_set(GATEWAY, profile["accounts"][GATEWAY])

    def on_connect(peer, data, flags, reason, properties):
        if reason.is_failure:
            subscribed.put(reason)
        else:
            peer.subscribe([(topic, qos) for qos, topic in enumerate(REPLIES)])

    def on_subscribe(peer, data, mid, reason_codes, properties):
        subscribed.put([code.value for code in reason_codes])

    def on_message(peer, data, message):
        received.put((time.perf_counter_ns(), message.topic, message.qos, bytes(message.payload)))

    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.connect(profile["host"], profile["port"], keepalive=20)
    client.loop_start()
    results = []
    try:
        if subscribed.get(timeout=8) != [0, 1]:
            raise RuntimeError("The gateway could not subscribe at the requested QoS levels.")
        for qos, topic in enumerate(REQUESTS):
            test_id = secrets.randbelow(65535) + 1
            payload = encode_atr(bytes((qos + i) % 256 for i in range(64)), qos, test_id)
            started = time.perf_counter_ns()
            sent = client.publish(topic, payload, qos=qos)
            if sent.rc != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError(f"QoS {qos} publish failed.")
            deadline = time.monotonic() + 5
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError(f"No matching ESP32 reply at QoS {qos}.")
                try:
                    when, reply_topic, reply_qos, reply = received.get(timeout=remaining)
                except queue.Empty as error:
                    raise TimeoutError(f"No matching ESP32 reply at QoS {qos}.") from error
                if reply == payload and reply_topic == REPLIES[qos]:
                    if reply_qos != qos:
                        raise RuntimeError(f"Expected reply QoS {qos}, got {reply_qos}.")
                    break
            rtt_ms = (when - started) / 1e6
            results.append(dict(qos=qos, test_id=test_id, payload_bytes=64, rtt_ms=rtt_ms,
                                request_topic=topic, reply_topic=reply_topic, atr_hex=reply.hex()))
            print(f"QoS {qos}: matching application reply in {rtt_ms:.2f} ms.", flush=True)
    finally:
        client.disconnect()
        client.loop_stop()
    output.mkdir(parents=True, exist_ok=False)
    with (output / "round-trips.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=results[0])
        writer.writeheader()
        writer.writerows(results)
    print(f"Saved {output / 'round-trips.csv'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provision", metavar="COM_PORT")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    if args.provision:
        provision(args.provision, profile)
    else:
        now = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        smoke(profile, args.output or ROOT / "logs" / "milestone2" / f"mqtt-smoke-{now}")


if __name__ == "__main__":
    main()
