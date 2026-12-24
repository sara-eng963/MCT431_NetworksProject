"""Save and test the login for the internet broker used by the two-hotspot link.

Run it in your own terminal: it asks for the address and both passwords. What you type for a
password is not shown. The login is saved only in the ignored file .tools/cloud-broker.json.
"""
import argparse
import getpass
import json
import queue
import secrets
import socket
import ssl
from pathlib import Path

import paho.mqtt.client as mqtt

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / ".tools" / "cloud-broker.json"
BOARD = "esp32-b"
GATEWAY = "cloud-gateway"
PORT = 8883


def clean_address(text):
    """Accept an address copied with its prefix or port."""
    address = text.strip().split("://")[-1].split("/")[0].split(":")[0]
    if "." not in address or " " in address:
        raise ValueError("That does not look like a broker address, such as abc123.emqxsl.com")
    return address


def connect(address, port, username, password, ca=None, listen=None, received=None):
    """Log in over TLS with the server certificate checked, then optionally subscribe."""
    ready = queue.Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, protocol=mqtt.MQTTv311,
                         client_id=f"{username}-check-{secrets.token_hex(4)}", reconnect_on_failure=False)
    client.username_pw_set(username, password)
    client.tls_set_context(ssl.create_default_context(cafile=ca))

    def on_connect(client, userdata, flags, reason, properties):
        if reason.is_failure:
            ready.put(f"The broker refused the account '{username}'. Check its name and password.")
        elif listen:
            client.subscribe(listen, 1)
        else:
            ready.put(None)

    client.on_connect = on_connect
    client.on_subscribe = lambda c, u, mid, codes, p: ready.put(
        "The broker refused the subscription." if codes[0].is_failure else None)
    if received is not None:
        client.on_message = lambda c, u, message: received.put(message.payload)
    try:
        client.connect(address, port, keepalive=20)
    except socket.gaierror:
        raise ConnectionError("This address was not found. Copy it again from the Overview page.") from None
    except ssl.SSLCertVerificationError as error:
        raise ConnectionError("The broker's certificate could not be verified. Download the CA certificate from "
                              f"the Overview page and add --ca FILE. ({error.verify_message})") from None
    except (TimeoutError, ConnectionRefusedError):
        raise ConnectionError(f"No answer on port {port}. Check the address and your internet connection.") from None
    client.loop_start()
    try:
        failure = ready.get(timeout=10)
    except queue.Empty:
        failure = "The broker did not answer the login."
    if failure:
        client.loop_stop()
        raise ConnectionError(failure)
    return client


def test(settings):
    """Log in as both accounts and pass one random message in each direction."""
    address, port, ca = settings["host"], settings["port"], settings.get("ca")
    base = f"mct431/check/{secrets.token_hex(8)}"
    names = (GATEWAY, BOARD)
    inbox = {name: queue.Queue() for name in names}
    clients = {}
    try:
        for name in names:
            clients[name] = connect(address, port, name, settings["accounts"][name], ca,
                                    f"{base}/{name}", inbox[name])
        for sender, receiver in (names, names[::-1]):
            message = secrets.token_bytes(16)
            clients[sender].publish(f"{base}/{receiver}", message, qos=1)
            try:
                if inbox[receiver].get(timeout=10) != message:
                    raise ConnectionError("A test message was changed on the way.")
            except queue.Empty:
                raise ConnectionError(f"A message from {sender} did not reach {receiver}.") from None
    finally:
        for client in clients.values():
            client.disconnect()
            client.loop_stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ca", type=Path, help="CA certificate file, only if the script asks for it")
    parser.add_argument("--test", action="store_true", help="Only test the saved login")
    args = parser.parse_args()
    try:
        if args.test:
            if not SETTINGS.is_file():
                raise ConnectionError("Nothing is saved yet. Run this script without --test first.")
            settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        else:
            address = clean_address(input("Broker address from the Overview page: "))
            print("Passwords stay hidden while you type. Press Enter after each one.")
            accounts = {name: getpass.getpass(f"Password for {name}: ") for name in (GATEWAY, BOARD)}
            settings = dict(host=address, port=PORT, accounts=accounts)
            if args.ca:
                settings["ca"] = str(args.ca.resolve(strict=True))
        print("Testing both accounts...", flush=True)
        test(settings)
    except (OSError, ValueError) as error:
        raise SystemExit(f"Not saved: {error}" if not args.test else str(error))
    if not args.test:
        SETTINGS.parent.mkdir(exist_ok=True)
        SETTINGS.write_text(json.dumps(settings) + "\n", encoding="utf-8")
    print("Success. Both accounts work and messages pass in both directions.")


if __name__ == "__main__":
    main()
