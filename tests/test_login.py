"""Sign-in on the operator page: nothing works without it, and wrong passwords are refused and logged."""
import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from operator_login import COOKIE, KEY_HEADER, MAX_TRIES, PAUSE_S, OperatorLogin, save_account
from server import create_app
from system import ProductionSystem
from test_system import Inspector, Source

RIGHT = {'username': 'Test Operator', 'password': 'right-one'}


@pytest.fixture
def account(tmp_path):
    save_account(*RIGHT.values(), path=tmp_path / 'login.json')
    return json.loads((tmp_path / 'login.json').read_text())


@pytest.fixture
def now():
    return [1000.0]


@pytest.fixture
def client(tmp_path, account, now):
    system = ProductionSystem(tmp_path, Source, Inspector)
    with TestClient(create_app(system, login=OperatorLogin(account, clock=lambda: now[0]))) as client:
        client.system = system
        yield client
    system.close()


def live(client):
    with client.websocket_connect('/ws/status') as ws:
        return ws.receive_json()


def test_nothing_works_before_signing_in(client):
    assert client.get('/api/session').json() == {'signed_in': False, 'username': None, 'sounds': []}
    for path in ('/api/status', '/api/setup'):
        assert client.get(path).status_code == 401
    for path in ('/api/command-id', '/api/command', '/api/connect', '/api/mode', '/api/power', '/api/firmware'):
        assert client.post(path, json={}).status_code == 401
    with pytest.raises(WebSocketDisconnect) as closed:
        live(client)
    assert closed.value.code == 4401


def test_sign_in_and_out(client):
    reply = client.post('/api/session', json=RIGHT)
    assert reply.status_code == 200 and 'httponly' in reply.headers['set-cookie'].lower()
    assert client.get('/api/session').json()['username'] == 'Test Operator'
    assert client.get('/api/status').status_code == 200 and live(client)['state'] == 'Idle'
    old = client.cookies[COOKIE]
    client.delete('/api/session')
    client.cookies.set(COOKIE, old)
    assert client.get('/api/status').status_code == 401


def test_wrong_passwords_are_refused_logged_and_slowed_down(client, now):
    wrong = {**RIGHT, 'password': 'wrong-one'}
    for _ in range(MAX_TRIES):
        assert client.post('/api/session', json=wrong).status_code == 401
    assert client.post('/api/session', json={**RIGHT, 'username': 'Somebody'}).status_code == 401
    waiting = client.post('/api/session', json=RIGHT)
    assert waiting.status_code == 401 and 'Wait' in waiting.json()['detail']
    now[0] += PAUSE_S + 1
    assert client.post('/api/session', json=RIGHT).status_code == 200
    events = client.system.snapshot()['events']
    assert sum(item['event'] == 'sign_in_refused' for item in events) == MAX_TRIES + 2
    assert 'wrong-one' not in json.dumps(events)


def test_a_session_ends_after_a_while(client, now):
    client.post('/api/session', json=RIGHT)
    now[0] += 13 * 3600
    assert client.get('/api/status').status_code == 401


def test_scripts_use_their_key_and_the_file_has_no_password(client, account):
    assert client.get('/api/status', headers={KEY_HEADER: account['script_key']}).status_code == 200
    assert client.get('/api/status', headers={KEY_HEADER: 'guess'}).status_code == 401
    assert RIGHT['password'] not in json.dumps(account)
