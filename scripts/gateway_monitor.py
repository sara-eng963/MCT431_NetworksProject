"""Read-only terminal view of the same live status used by the operator browser."""
import argparse
import ctypes
import json
import os
import sys
import time
from urllib.parse import urlsplit, urlunsplit

from websockets.sync.client import connect

from gateway_access import HEADERS


def format_status(status, rows=10):
    value=lambda key: str(status.get(key) if status.get(key) is not None else '-')
    config=status.get('config',{})
    lines=[
        'MCT431  |  GATEWAY LIVE RESULTS',
        'Same live data as the operator panel  |  Ctrl+C closes this view',
        '',
        f"Mode: {value('mode')}   State: {value('state')}   Stations: {'connected' if status.get('connected') else 'not connected'}",
        f"Batch: {status.get('batch_id') or '-'}   Outcome: {value('outcome')}",
        f"Production USB: {value('serial_port')}   Inspector: {value('inspector_host')}",
        '',
        f"Target: {config.get('target','-')}   Produced: {value('produced')}   Inspected: {value('inspected')}",
        f"Accepted: {value('accepted')}   Rejected: {value('rejected')}",
        f"Waiting: {value('waiting')}   In inspection: {value('inflight')}",
        '',
        'FAULT: '+str(status['fault']) if status.get('fault') else 'Fault: none',
        '',
        'Latest parts (newest first)',
        f"{'Part ID':<21} {'Job ID':<12} {'Status':<16} Verdict",
        '-'*66,
    ]
    for part in reversed(status.get('parts',[])[-rows:]):
        lines.append(f"{part['part_id']:<21} {str(part.get('job_id') or '-'):<12} "
                     f"{part['status']:<16} {part.get('verdict') or '-'}")
    if not status.get('parts'):lines.append('No parts yet. Use the operator panel to connect and start a batch.')
    return '\n'.join(lines)


def enable_terminal():
    if not sys.stdout.isatty():return False
    if os.name=='nt':
        kernel=ctypes.windll.kernel32
        handle=kernel.GetStdHandle(-11)
        mode=ctypes.c_uint()
        if not kernel.GetConsoleMode(handle,ctypes.byref(mode)):return False
        if not kernel.SetConsoleMode(handle,mode.value|4):return False
    return True


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base',default='http://127.0.0.1:8000')
    parser.add_argument('--once',action='store_true',help='Print one live snapshot and exit')
    args=parser.parse_args()
    address=urlsplit(args.base)
    if address.scheme not in ('http','https') or not address.netloc:
        parser.error('--base must be an HTTP or HTTPS gateway address')
    url=urlunsplit(('wss' if address.scheme=='https' else 'ws',address.netloc,'/ws/status','',''))
    screen=enable_terminal() and not args.once
    def display(text):
        print(('\x1b[H'+text+'\x1b[J') if screen else text,flush=True)
    if screen:print('\x1b[2J',end='')
    try:
        while True:
            try:
                with connect(url,open_timeout=5,additional_headers=HEADERS) as socket:
                    previous=None
                    while True:
                        status=json.loads(socket.recv(timeout=5))
                        text=format_status(status)
                        if text!=previous:display(text);previous=text
                        if args.once:return
            except (OSError,TimeoutError,ValueError) as exc:
                display('GATEWAY STATUS UNAVAILABLE\nLive results are not current.\n'
                        +str(exc)+'\nReconnecting in 2 seconds. Ctrl+C to close.')
                if args.once:raise SystemExit(1)
                time.sleep(2)
            except Exception as exc:
                # Includes a closed WebSocket when the gateway shuts down.
                display('GATEWAY CONNECTION LOST\nLive results are not current.\n'
                        +str(exc)+'\nReconnecting in 2 seconds. Ctrl+C to close.')
                if args.once:raise SystemExit(1)
                time.sleep(2)
    except KeyboardInterrupt:
        print('\nMonitor closed. The gateway keeps running.')


if __name__=='__main__':main()
