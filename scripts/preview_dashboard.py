"""Show the dashboard with simulated stations, for design work without the boards.

These stations are not real: nothing from this preview may be used as evidence.
"""
import concurrent.futures
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Gateway'))
import uvicorn

from inspection_client import Asleep
from operator_login import ACCOUNT, OperatorLogin
import operator_login
import server
from server import create_app
from system import ProductionSystem


class SimulatedA:
    def __init__(self, port, folder, on_part):
        self.last_id = self.batch = 0
        self.failure = None
        self.gateway = SimpleNamespace(running=True)
        self.on_part, self.making = on_part, False
        threading.Thread(target=self.work, daemon=True).start()

    def command(self, op, *args, cmd_id=None):
        self.last_id = cmd_id
        if op == 'configure':
            self.settings, self.made, self.batch = args, 0, cmd_id + 1000
        self.making = op in ('start', 'resume')

    def work(self):
        while self.gateway.running:
            if not self.making:
                time.sleep(.02)
                continue
            values = [value for value in self.settings if type(value) is int]
            target, cycle_ms = values[0], values[1]
            time.sleep(cycle_ms / 1000)
            if self.making:
                self.made += 1
                self.making = self.made < target
                try:
                    self.on_part(1, self.batch, self.batch + self.made, self.made, self.made == target)
                except RuntimeError:
                    self.making = False

    def close(self):
        self.gateway.running = False


class SimulatedB:
    encrypted = True
    asleep_until = 0

    def __init__(self, host, port, folder, allocate):
        if time.monotonic() < SimulatedB.asleep_until:
            raise ConnectionError('ESP32 B does not answer')
        self.last_id, self.running, self.failure = 0, True, None
        self.cancel = threading.Event()
        self.settings, self.used, self.rule = None, time.monotonic(), (100, 5, 0)
        threading.Thread(target=self.watch, daemon=True).start()

    def watch(self):
        while self.running and not self.failure:
            time.sleep(.1)
            idle, failed, busy = self.settings or (0, False, False)
            quiet = time.monotonic() - self.used
            if failed or (idle and not busy and quiet >= idle):
                seconds = 15 if failed else 30
                SimulatedB.asleep_until = time.monotonic() + seconds / 3
                self.failure = Asleep(2 if failed else 1, seconds)

    def submit(self, op, *args, identifier=None):
        future = concurrent.futures.Future()
        self.used = time.monotonic()
        if op == 'run':
            future.set_result({'version': 'simulated', 'slot': 0, 'returned': False})
            return future
        self.last_id = identifier
        if op == 'configure':
            self.rule = args[1:]      # The first one is the batch.
        if op == 'inspect':
            ms, n, k = self.rule
            verdict = 2 if (args[0] + k) % n == 0 else 1
            threading.Timer(ms / 1000, lambda: self.failure or future.set_result(
                {'identifier': identifier, 'part_id': args[0], 'verdict': verdict})).start()
        else:
            future.set_result({'identifier': identifier, 'part_id': 0, 'verdict': 0})
        return future

    def close(self):
        self.running = False


def main():
    # Its own cookie, so the preview does not sign the operator out of the real page.
    server.COOKIE = operator_login.COOKIE = 'mct431_preview'
    system = ProductionSystem(Path(tempfile.mkdtemp(prefix='mct431-preview-')), SimulatedA, SimulatedB)
    system.connect('simulated', 'simulated')
    (system.folder / 'setup.json').write_text('{"serial_port": "simulated", "host": "simulated"}')
    login = OperatorLogin(json.loads(ACCOUNT.read_text(encoding='utf-8')))
    print('Preview with simulated stations: http://127.0.0.1:8010', flush=True)
    uvicorn.run(create_app(system, login=login, setup_file=system.folder / 'setup.json'), host='127.0.0.1', port=8010, log_level='warning')


if __name__ == '__main__':
    main()
