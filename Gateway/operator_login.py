"""Sign-in for the operator page. The account file holds a salted hash, never the password itself."""
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

ACCOUNT = Path(__file__).resolve().parents[1] / '.tools/operator-login.json'
COOKIE = 'mct431_session'
KEY_HEADER = 'X-Script-Key'
SESSION_S = 12 * 3600
MAX_TRIES = 5      # wrong passwords in a row, then a pause
PAUSE_S = 30


class SignInRefused(ValueError):
    pass


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()


def save_account(username, password, path=ACCOUNT):
    """Replace the only account. Scripts on this PC use script_key instead of the password."""
    salt = secrets.token_hex(16)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'username': username, 'salt': salt, 'password_hash': digest(password, salt),
                                'script_key': secrets.token_urlsafe(32)}, indent=2), encoding='utf-8')


def same(first, second):
    return hmac.compare_digest(first.encode(), second.encode())


class OperatorLogin:
    def __init__(self, account, clock=time.monotonic):
        self.account = account
        self.clock = clock
        self.sessions = {}
        self.wrong = 0
        self.paused_until = 0

    @property
    def username(self):
        return self.account['username']

    def sign_in(self, username, password):
        now = self.clock()
        if now < self.paused_until:
            raise SignInRefused(f'Too many wrong tries. Wait {int(self.paused_until - now) + 1} seconds')
        right_password = same(digest(password, self.account['salt']), self.account['password_hash'])
        if not (same(username.strip().casefold(), self.username.casefold()) and right_password):
            self.wrong += 1
            if self.wrong >= MAX_TRIES:
                self.wrong, self.paused_until = 0, now + PAUSE_S
            raise SignInRefused('The username or password is not correct')
        self.wrong = 0
        self.sessions = {token: end for token, end in self.sessions.items() if end > now}
        token = secrets.token_urlsafe(32)
        self.sessions[token] = now + SESSION_S
        return token

    def sign_out(self, connection):
        self.sessions.pop(connection.cookies.get(COOKIE), None)

    def allows(self, connection):
        """Works for HTTP requests and WebSockets."""
        token = connection.cookies.get(COOKIE, '')
        if self.sessions.get(token, 0) > self.clock():
            return True
        key = self.account['script_key']
        return same(token, key) or same(connection.headers.get(KEY_HEADER, ''), key)
