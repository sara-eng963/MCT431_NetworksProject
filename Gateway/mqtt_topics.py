"""MQTT topics, accounts and which account may use each operator topic."""
from pathlib import Path

PROFILE=Path(__file__).resolve().parents[1]/'.tools/mqtt-benchmark/connection.json'

ROOT='mct431/operator'
IDENTIFIER=f'{ROOT}/command-id'
COMMAND=f'{ROOT}/command'
REPLY=f'{ROOT}/reply'
STATUS=f'{ROOT}/status'
ONLINE=f'{ROOT}/gateway'
REJECTED=f'{ROOT}/rejected'

OPERATOR='operator'
VIEWER='viewer'
SERVICE='production-gateway'

READ=[REPLY,STATUS,ONLINE]
SUBSCRIBE={OPERATOR:READ,VIEWER:READ,SERVICE:[IDENTIFIER,COMMAND,REJECTED]}
PUBLISH={OPERATOR:[IDENTIFIER,COMMAND],VIEWER:[],SERVICE:READ}

# Benchmark records to ESP32 B and its replies, indexed by QoS.
BOARD='esp32-b'
GATEWAY='benchmark-gateway'
REQUESTS=[f'mct431/bench/q{qos}/request' for qos in (0,1)]
REPLIES=[f'mct431/bench/q{qos}/reply' for qos in (0,1)]
