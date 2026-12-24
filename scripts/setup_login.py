"""Create or replace the account of the operator page. Restart the gateway afterwards."""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Gateway'))
from operator_login import ACCOUNT, save_account


def main():
    username = input('Username: ').strip()
    password = getpass.getpass('Password (not shown): ')
    if not username or not password:
        raise SystemExit('Enter a username and a password.')
    if password != getpass.getpass('Repeat the password: '):
        raise SystemExit('The passwords are different. Nothing was changed.')
    save_account(username, password)
    print(f'Saved in {ACCOUNT}. Restart the gateway to use it.')


if __name__ == '__main__':
    main()
