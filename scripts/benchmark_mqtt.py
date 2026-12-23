"""Run the MCT431 MQTT matrix with alternating QoS 0 and QoS 1 trials."""
import argparse
import json
import queue
import socket
import struct
import threading
from functools import partial
from pathlib import Path

import paho.mqtt.client as mqtt

from benchmark_tcp import clock, matrix, run_trial, send_segment, used_ids
from mqtt_broker import GATEWAY, PROFILE, REPLIES, REQUESTS


def exchange_mqtt(host, frames, rate, mode, events, start, stop, transport, *, profile, qos):
    peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                       clean_session=True, reconnect_on_failure=False)
    peer.username_pw_set(GATEWAY, profile["accounts"][GATEWAY])
    peer.max_inflight_messages_set(100)
    subscribed = queue.Queue()
    closing = threading.Event()
    errors = []
    reply_topic = REPLIES[qos]

    def on_socket_open(client, userdata, sock):
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

    def on_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            subscribed.put(f"Broker refused the connection: {reason}.")
        else:
            result, _ = client.subscribe(reply_topic, qos)
            if result != mqtt.MQTT_ERR_SUCCESS:
                subscribed.put(f"Could not request the QoS {qos} subscription: {result}.")

    def on_subscribe(client, userdata, mid, codes, properties):
        subscribed.put(None if [code.value for code in codes] == [qos]
                       else f"Broker did not grant the QoS {qos} subscription.")

    def on_disconnect(client, userdata, flags, reason, properties):
        if not closing.is_set():
            errors.append(ConnectionError(f"Unexpected broker disconnect: {reason}."))
            subscribed.put(str(errors[-1]))

    def on_message(client, userdata, message):
        now = clock()
        if message.topic != reply_topic or message.qos != qos or message.retain:
            errors.append(ConnectionError(f"Unexpected topic, QoS or retained reply on {reply_topic}."))
            return
        frame = bytes(message.payload)
        seq = struct.unpack_from(">I", frame, 2)[0] if len(frame) >= 6 else -1
        events.append((now, "rx", seq, frame.hex()))

    def send(frame):
        publish = peer.publish(REQUESTS[qos], frame, qos=qos)
        if publish.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError(f"MQTT publish failed: {publish.rc}.")

    peer.on_socket_open = on_socket_open
    peer.on_connect = on_connect
    peer.on_subscribe = on_subscribe
    peer.on_disconnect = on_disconnect
    peer.on_message = on_message
    peer.connect(host, profile["port"], keepalive=20)
    peer.loop_start()
    try:
        try:
            failure = subscribed.get(timeout=8)
        except queue.Empty as error:
            raise TimeoutError("No MQTT subscription acknowledgment from the broker.") from error
        if failure:
            raise ConnectionError(failure)
        events.append((clock(), "connected", start, ""))
        send_segment(send, frames, rate, mode, events, start, stop, transport, errors)
        if errors:
            raise errors[0]
    finally:
        closing.set()
        peer.disconnect()
        peer.loop_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    profile = json.loads(PROFILE.read_text(encoding="utf-8"))
    seen = used_ids(args.output)
    for number, condition in enumerate(matrix()):
        # Reverse the order on alternating conditions to distribute any network drift.
        for order, qos in enumerate((0, 1) if number % 2 == 0 else (1, 0), 1):
            transport = f"mqtt-q{qos}"
            run_trial(profile["host"], args.output / f"qos{qos}", transport, condition, seen,
                      f"{2 * number + order}/72 QoS {qos}", port=profile["port"],
                      run_exchange=partial(exchange_mqtt, profile=profile, qos=qos))


if __name__ == "__main__":
    main()
