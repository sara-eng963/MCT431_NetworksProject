"""Benchmarking mode: hand the stations to the benchmark harness and collect its results."""
import json
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/benchmark_run.py'
PROTOCOLS = ('usb-serial', 'tcp', 'udp', 'mqtt-q0', 'mqtt-q1', 'modbus-tcp')
MESSAGES = 500
NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


class ModeRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Literal['production', 'benchmark']


class BenchmarkRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    protocol: Literal['usb-serial', 'tcp', 'udp', 'mqtt-q0', 'mqtt-q1', 'modbus-tcp', 'all']
    payload_bytes: Literal[16, 64, 128] = 64
    rate: Literal[10, 50] = 50
    faults: StrictBool = False
    serial_port: str = Field(default='', max_length=32)
    host: str = Field(default='', max_length=253)


class BenchmarkMode:
    """Each trial runs in its own process, so the web page and MQTT do not disturb its timing."""
    def __init__(self, system, command=(sys.executable, '-B', str(SCRIPT))):
        self.system = system
        self.command = list(command)
        self.lock = threading.RLock()
        self.results = deque(maxlen=60)
        self.current = None
        self.process = None
        self.thread = None
        self.stopping = False

    @property
    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def switch(self, mode):
        with self.system.operation:
            if mode == self.system.mode:
                return
            if self.active:
                raise ValueError('Stop the benchmark first')
            self.system.change_mode(mode)

    def start(self, request):
        with self.system.operation, self.lock:
            if self.system.mode != 'benchmark':
                raise ValueError('Switch to Benchmarking mode first')
            if self.active:
                raise ValueError('A benchmark is already running')
            protocols = PROTOCOLS if request.protocol == 'all' else (request.protocol,)
            if 'usb-serial' in protocols and not request.serial_port:
                raise ValueError('Enter the USB serial port of ESP32 A')
            if set(protocols) & {'tcp', 'udp', 'modbus-tcp'} and not request.host:
                raise ValueError('Enter the IP address of ESP32 B')
            self.stopping = False
            self.thread = threading.Thread(target=self.work, args=(protocols, request), daemon=True)
            self.thread.start()

    def stop(self):
        with self.lock:
            if not self.active:
                raise ValueError('No benchmark is running')
            self.stopping = True
            if self.process:
                self.process.kill()

    def work(self, protocols, request):
        for number, protocol in enumerate(protocols, 1):
            if self.stopping:
                break
            row = {'protocol': protocol, 'payload_bytes': request.payload_bytes, 'rate': request.rate,
                   'faults': request.faults}
            with self.lock:
                self.current = {**row, 'number': number, 'total': len(protocols), 'sent': 0, 'replies': 0,
                                'messages': MESSAGES}
            self.system.event('benchmark_started', **row)
            try:
                if protocol != 'usb-serial' and request.host:
                    self.system.wake_for_test(request.host)
                outcome = self.trial(row, request)
            except Exception as error:
                outcome = {'error': str(error)}
            if self.stopping:
                outcome = {'error': 'Stopped by the operator'}
            kind = 'completed' if 'error' not in outcome else 'stopped' if self.stopping else 'failed'
            with self.lock:
                self.results.append({**row, 'time_ms': time.time_ns() // 1_000_000, 'status': kind, **outcome})
            shown = {'reason': outcome['error']} if 'error' in outcome else outcome
            self.system.event('benchmark_' + kind, **row, **shown)
        with self.lock:
            self.current = None

    def trial(self, row, request):
        mode = 'fault' if row['faults'] else 'normal'
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{row['protocol']}-{row['payload_bytes']:03d}B-{row['rate']}pps-{mode}"
        output = self.system.folder / 'benchmark' / name
        arguments = [f"--protocol={row['protocol']}", f"--size={row['payload_bytes']}", f"--rate={row['rate']}",
                     f'--mode={mode}', f'--host={request.host}', f'--serial={request.serial_port}',
                     f'--output={output.resolve()}']
        with self.lock:
            if self.stopping:
                return {}
            self.process = subprocess.Popen(self.command + arguments, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            text=True, encoding='utf-8', errors='replace', creationflags=NO_WINDOW)
        outcome = None
        last = ''
        with self.process as process:
            for line in process.stdout:
                try:
                    message = json.loads(line)
                except ValueError:
                    last = line.strip() or last
                    continue
                if 'result' in message:
                    outcome = {**message['result'], 'folder': name}
                elif 'error' in message:
                    outcome = {'error': message['error']}
                else:
                    with self.lock:
                        self.current.update(message)
        with self.lock:
            self.process = None
        return outcome or {'error': last or 'The benchmark ended without a result'}

    def snapshot(self):
        with self.lock:
            return {'running': self.active, 'current': dict(self.current) if self.current else None,
                    'results': list(self.results)}

    def close(self):
        try:
            self.stop()
        except ValueError:
            return
        self.thread.join(timeout=5)
