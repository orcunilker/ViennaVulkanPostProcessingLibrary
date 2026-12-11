"""Record the GPU work of the standalone benchmark with a Metal System Trace of Instruments (Xcode).

Usage: caffeinate -dims arch -arm64 python3 run.py <bench> <MoltenVK_icd.json>

Runs the release benchmark of the second series with GPU timestamps for the empty and the full chain at both sizes,
once each under the recording, with 500 calls without and 500 with timing as in the protocol of the series. The two
sizes follow each other in random order, and so do the two chains within a size. Every run writes its line to
runs.csv and its timed calls, reduced by record.py, to calls.csv. The traces stay in traces/ and the exported tables
in exports/, both only locally. The recording stops when the power log of macOS shows a switch to the battery since
the start, also a short one, or when the keyboard, the trackpad or the mouse was used since the start.
"""
from datetime import datetime
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import subprocess
import sys
import time

DATA = Path(__file__).resolve().parent
sys.path.insert(0, str(DATA))
import record  # noqa: E402

if len(sys.argv) != 3:
    raise SystemExit(__doc__)
BENCH, ICD = Path(sys.argv[1]).resolve(), sys.argv[2]
SIZES = [(1920, 1080), (3840, 2160)]
CONFIGS = ['empty', 'full']
RUN_COLUMNS = ['index', 'config', 'width', 'height', 'warmup', 'iterations', 'mean_ms', 'gpu_ms', 'calls',
               'incomplete']


def output(args):
    p = subprocess.run(args, text=True, capture_output=True)
    return (p.stdout + p.stderr).strip()


if platform.machine() != 'arm64' or output(['sysctl', '-n', 'sysctl.proc_translated']) != '0':
    raise SystemExit('Run with a native arm64 Python: arch -arm64 python3 ...')


# the switches to the battery since start in the power log of macOS, also those shorter than a run
def battery_since(start):
    return [line for line in output(['pmset', '-g', 'log']).splitlines()
            if 'Using Batt' in line and datetime.strptime(line[:25], '%Y-%m-%d %H:%M:%S %z') >= start]


# seconds since the last input on the keyboard, the trackpad or the mouse
def idle():
    line = next(l for l in output(['ioreg', '-c', 'IOHIDSystem', '-d', '4']).splitlines() if 'HIDIdleTime' in l)
    return int(line.split('=')[-1]) / 1e9


# the display state, the power source, the load and the busiest processes, as in the series
def state():
    return {'time': datetime.now().astimezone().isoformat(), 'power': output(['pmset', '-g', 'batt']).splitlines(),
            'display_asleep': 'Display Asleep: Yes' in output(['system_profiler', 'SPDisplaysDataType']),
            'screen_locked': '"CGSSessionScreenIsLocked"=Yes' in output(['ioreg', '-n', 'Root', '-d1']),
            'load': os.getloadavg(),
            'top': output(['top', '-l', '2', '-s', '1', '-n', '8', '-o', 'cpu', '-stats', 'command,cpu']).splitlines()[-9:]}


# order of the runs: the sizes in random order, the two chains within a size in random order
rng = random.Random(11122026)
sizes = SIZES[:]
rng.shuffle(sizes)
jobs = []
for w, h in sizes:
    configs = CONFIGS[:]
    rng.shuffle(configs)
    jobs += [(c, w, h) for c in configs]

for folder in ['exports', 'traces', 'logs']:
    (DATA / folder).mkdir(exist_ok=True)
if "'AC Power'" not in output(['pmset', '-g', 'batt']):
    raise SystemExit('Connect the power adapter: the series ran on AC power')
session = {'started': state(), 'bench_sha256': hashlib.sha256(BENCH.read_bytes()).hexdigest(),
           'xctrace': output(['xcrun', 'xctrace', 'version']), 'python': sys.executable,
           'order': [f'{c} {w}' for c, w, _ in jobs]}
(DATA / 'session.json').write_text(json.dumps(session, indent=2) + '\n')

with (DATA / 'runs.csv').open('x', newline='') as f, (DATA / 'calls.csv').open('x', newline='') as g:
    runs = csv.writer(f)
    runs.writerow(RUN_COLUMNS)
    calls = csv.DictWriter(g, fieldnames=['config', 'width'] + record.CALL_COLUMNS)
    calls.writeheader()
    start, t0 = datetime.now().astimezone(), time.monotonic()
    for index, (c, w, h) in enumerate(jobs, 1):
        name = f'{index}-{c}-{w}'
        trace, xml = DATA / 'traces' / f'{name}.trace', DATA / 'exports' / f'{name}.xml'
        line = record.traced_run(BENCH, ICD, c, w, h, trace, xml, DATA / 'logs' / f'{name}.log')
        rows, incomplete = record.calls(xml, c)
        for row in rows:
            calls.writerow({'config': c, 'width': w, **row})
        # keep the exported table compressed
        with xml.open('rb') as src, gzip.open(str(xml) + '.gz', 'wb') as dst:
            shutil.copyfileobj(src, dst)
        xml.unlink()
        runs.writerow([index] + line.split(',') + [len(rows), incomplete])
        print(f'{index}/{len(jobs)} {line}: {len(rows)} calls, {incomplete} incomplete', flush=True)
        # the recording ran on AC power and undisturbed: stop at a switch to the battery or an input since the start
        if battery_since(start) or idle() < time.monotonic() - t0:
            raise RuntimeError(f'Battery or input up to run {index}: {battery_since(start)}, idle {idle():.0f} s')
session['ended'] = state()
(DATA / 'session.json').write_text(json.dumps(session, indent=2) + '\n')
