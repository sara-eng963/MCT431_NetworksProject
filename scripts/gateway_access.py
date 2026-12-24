"""Lets the scripts on this PC use the gateway without the operator's password.

Importing this file adds the script key to every urllib request of the calling script.
"""
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Gateway'))
from operator_login import ACCOUNT, COOKIE, KEY_HEADER

KEY = json.loads(ACCOUNT.read_text(encoding='utf-8'))['script_key'] if ACCOUNT.is_file() else ''
HEADERS = {KEY_HEADER: KEY}

opener = urllib.request.build_opener()
opener.addheaders = list(HEADERS.items())
urllib.request.install_opener(opener)


def browser_cookie(base):
    """For Playwright: context.add_cookies([browser_cookie(base)])"""
    return {'name': COOKIE, 'value': KEY, 'url': base}
