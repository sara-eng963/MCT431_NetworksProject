"""Broker access checks that record every refused login, publish and subscription.

aMQTT 0.12.2 has two gaps that matter here. It replaces an existing session before checking
the new client's password, and it does not check permissions on a client's last-will message.
EarlyLoginHandler closes the first; OperatorLogin closes the second.
"""
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import amqtt.broker
from amqtt.contexts import Action
from amqtt.errors import MQTTError
from amqtt.mqtt.connack import NOT_AUTHORIZED, ConnackPacket
from amqtt.mqtt.protocol.broker_handler import BrokerProtocolHandler
from amqtt.plugins.authentication import FileAuthPlugin
from amqtt.plugins.topic_checking import TopicAccessControlListPlugin

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Gateway"))
from mqtt_topics import REJECTED

NOTES = {Action.PUBLISH: "publish", Action.SUBSCRIBE: "subscribe"}


class EarlyLoginHandler(BrokerProtocolHandler):
    """Check the password before the broker touches any session with the same client ID."""

    @classmethod
    async def init_from_connect(cls, reader, writer, plugins_manager, loop=None, handler_config=None):
        handler, session = await super().init_from_connect(
            reader, writer, plugins_manager, loop=loop, handler_config=handler_config)
        results = await plugins_manager.map_plugin_auth(session=session)
        if not results or not all(results.values()):
            await ConnackPacket.build(0, NOT_AUTHORIZED).to_stream(writer)
            raise MQTTError("Login refused")  # The broker closes the connection.
        return handler, session


amqtt.broker.BrokerProtocolHandler = EarlyLoginHandler


async def report(plugin, kind, reason, session, topic=None):
    """Append one refusal to the log and tell the gateway. Passwords are never included."""
    item = dict(time_ns=time.time_ns(), kind=kind, reason=reason,
                username=(session.username or "")[:64], client_id=(session.client_id or "")[:64],
                address=session.remote_address, topic=topic[:128] if topic else None)
    with Path(plugin.config.rejection_log).open("a", encoding="utf-8") as log:
        log.write(json.dumps(item) + "\n")
    await plugin.context.broadcast_message(REJECTED, json.dumps(item).encode(), 1)


class OperatorLogin(FileAuthPlugin):
    async def authenticate(self, *, session):
        reason = None
        client_id, username = session.client_id or "", session.username
        owner = next((name for name in self._users
                      if client_id == name or client_id.startswith(name + "-")), username)
        if not username:
            reason = "Login without a username"
        elif not await super().authenticate(session=session):
            reason = "Wrong username or password"
        elif owner != username:
            reason = f"Client ID belongs to account '{owner}'"
        elif session.will_flag and session.will_topic not in self.config.publish_acl.get(username, []):
            reason = "Last-will topic is not permitted"
        if reason:
            await report(self, "login", reason, session, session.will_topic)
        return reason is None

    @dataclass
    class Config(FileAuthPlugin.Config):
        rejection_log: str = ""
        publish_acl: dict[str, list[str]] = field(default_factory=dict)


class OperatorTopics(TopicAccessControlListPlugin):
    async def topic_filtering(self, *, session=None, topic=None, action=None):
        allowed = await super().topic_filtering(session=session, topic=topic, action=action)
        if not allowed and action in NOTES:
            await report(self, NOTES[action],
                         f"Account '{session.username}' may not {NOTES[action]} here", session, topic)
        return allowed

    @dataclass
    class Config(TopicAccessControlListPlugin.Config):
        rejection_log: str = ""
