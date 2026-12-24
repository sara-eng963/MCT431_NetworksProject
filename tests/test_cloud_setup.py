"""The internet-broker setup check, against a private TLS broker on this computer."""
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import setup_cloud_broker as setup

PYTHON = ROOT / '.tools/mqtt-venv/Scripts/python.exe'
OPENSSL = shutil.which('openssl') or shutil.which('openssl', path=r'C:\Program Files\Git\mingw64\bin')
pytestmark = pytest.mark.skipif(not (PYTHON.is_file() and OPENSSL), reason='needs the MQTT environment and OpenSSL')
ACCOUNTS = {setup.GATEWAY: 'gateway-test', setup.BOARD: 'board-test'}
SERVER = '''
import asyncio, sys
from pathlib import Path
from amqtt.broker import Broker
from pwdlib import PasswordHash
folder, port, *accounts = sys.argv[1:]
folder = Path(folder)
hasher = PasswordHash.recommended()
(folder / 'users').write_text(''.join(f"{n}:{hasher.hash(p)}\\n" for n, p in (a.split('=') for a in accounts)))
async def main():
    await Broker({'listeners': {'default': {'type': 'tcp', 'bind': f'127.0.0.1:{port}', 'ssl': True,
                  'certfile': str(folder / 'cert.pem'), 'keyfile': str(folder / 'key.pem')}},
                  'plugins': {'amqtt.plugins.authentication.FileAuthPlugin':
                              {'password_file': str(folder / 'users')}}}).start()
    print('listening', flush=True)
    await asyncio.Event().wait()
asyncio.run(main())
'''


@pytest.fixture(scope='module')
def settings(tmp_path_factory):
    folder = tmp_path_factory.mktemp('tls')
    subprocess.run([OPENSSL, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '/CN=localhost',
                    '-addext', 'subjectAltName=DNS:localhost', '-keyout', folder / 'key.pem',
                    '-out', folder / 'cert.pem'], check=True, capture_output=True)
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen([PYTHON, '-c', SERVER, folder, str(port), *(f'{n}={p}' for n, p in ACCOUNTS.items())],
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    assert 'listening' in process.stdout.readline()
    yield dict(host='localhost', port=port, accounts=ACCOUNTS, ca=str(folder / 'cert.pem'))
    process.kill()
    process.wait()


def test_both_accounts_exchange_messages(settings):
    setup.test(settings)


def test_wrong_password_names_the_account(settings):
    with pytest.raises(ConnectionError, match="'esp32-b'"):
        setup.test({**settings, 'accounts': {**ACCOUNTS, setup.BOARD: 'wrong'}})


def test_unknown_certificate_is_refused(settings):
    with pytest.raises(ConnectionError, match='certificate'):
        setup.test({key: value for key, value in settings.items() if key != 'ca'})


def test_copied_addresses_are_cleaned():
    assert setup.clean_address(' mqtts://abc.emqxsl.com:8883/ ') == 'abc.emqxsl.com'
    with pytest.raises(ValueError):
        setup.clean_address('my deployment')
