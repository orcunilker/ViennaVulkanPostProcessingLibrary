"""Evaluate the Instruments recording of the empty and the full chain.

Usage, from the repository root: python3 measurements/instruments-2026-12-11/analyze.py

Reads runs.csv and calls.csv of run.py and writes results/RESULTS.md and results/summary.json. For each run, i.e. each
chain and size, it gives the mean and the standard deviation over the 500 timed calls: the interval between the two
timestamps, the first blit, an effect pass, the second blit, how much of the second blit lies after the second
timestamp, and the whole call from the first timestamp to the end of the second blit. Durations of passes are the time
the GPU spent on them, positions are relative to the end of the first timestamp pass, which is the first Vulkan
timestamp. The recording has one run per chain and size, so the results are descriptive.
"""
import csv
import json
from pathlib import Path
import statistics

DATA = Path(__file__).resolve().parent
SIZES = [1920, 3840]
CONFIGS = ['empty', 'full']

runs = {(r['config'], int(r['width'])): r for r in csv.DictReader((DATA / 'runs.csv').open())}
calls = {}
for row in csv.DictReader((DATA / 'calls.csv').open()):
    calls.setdefault((row['config'], int(row['width'])), []).append({k: float(v) for k, v in row.items()
                                                                       if k not in ('config', 'width', 'cb')})

# the values of one call in ms, and the share of the second blit after the second timestamp
VALUES = {
    'interval': lambda r: r['ts2'] / 1e6,
    'first blit': lambda r: r['blit'] / 1e6,
    'effect pass': lambda r: r['effect_sum'] / r['effects'] / 1e6 if r['effects'] else None,
    'second blit': lambda r: r['final'] / 1e6,
    'start of second blit to TS2': lambda r: (r['ts2'] - r['final_start']) / 1e6,
    'share of second blit after TS2': lambda r: 100 * r['final_after_ts2'] / r['final'],
    'whole call': lambda r: r['final_end'] / 1e6,
}

summary = {}
for w in SIZES:
    for c in CONFIGS:
        rows, run = calls[c, w], runs[c, w]
        result = {'calls': len(rows), 'incomplete': int(run['incomplete']), 'bench_gpu_ms': float(run['gpu_ms'])}
        for name, f in VALUES.items():
            values = [f(r) for r in rows]
            if values[0] is not None:
                result[name] = {'mean': statistics.fmean(values), 'sd': statistics.stdev(values)}
        # the interval in the trace against the GPU time that the benchmark read itself in the same run
        result['interval minus bench_gpu_ms'] = result['interval']['mean'] - result['bench_gpu_ms']
        summary[f'{c} {w}'] = result

lines = ['# Instruments recording of the empty and the full chain', '',
         'One run per chain and size, mean and standard deviation over its timed calls, times in ms. Interval: between '
         'the two timestamps (end of the timestamp passes of MoltenVK). Whole call: from the first timestamp to the '
         'end of the second blit. The durations of the first blit, an effect pass and the second blit (fragment '
         'stage) are the time the GPU spent on them.', '']
for w in SIZES:
    lines += [f'## {w} x {w * 9 // 16}', '', '| | ' + ' | '.join(CONFIGS) + ' |', '|---|' + '---:|' * len(CONFIGS)]
    lines.append('| timed calls in the trace (incomplete) | ' + ' | '.join(
        f"{summary[f'{c} {w}']['calls']} ({summary[f'{c} {w}']['incomplete']})" for c in CONFIGS) + ' |')
    lines.append('| GPU time read by the benchmark | ' + ' | '.join(
        f"{summary[f'{c} {w}']['bench_gpu_ms']:.4f}" for c in CONFIGS) + ' |')
    for name in VALUES:
        cells = []
        for c in CONFIGS:
            v = summary[f'{c} {w}'].get(name)
            cells.append('' if v is None else f"{v['mean']:.4f} ± {v['sd']:.4f}" if 'share' not in name
                         else f"{v['mean']:.1f} % ± {v['sd']:.1f}")
        lines.append(f'| {name} | ' + ' | '.join(cells) + ' |')
    empty, full = summary[f'empty {w}'], summary[f'full {w}']
    difference = full['second blit']['mean'] - empty['second blit']['mean']
    lines += ['', f"- Second blit after the full chain minus in the empty chain: {difference:+.4f} ms "
                  f"({100 * difference / empty['second blit']['mean']:+.1f} %).",
              f"- First blit of the empty chain in effect passes of the full chain: "
              f"{empty['first blit']['mean'] / full['effect pass']['mean']:.2f}.",
              f"- Interval in the trace minus GPU time of the benchmark: "
              f"{empty['interval minus bench_gpu_ms'] * 1000:+.2f} µs (empty), "
              f"{full['interval minus bench_gpu_ms'] * 1000:+.2f} µs (full).", '']

(DATA / 'results').mkdir(exist_ok=True)
(DATA / 'results' / 'RESULTS.md').write_text('\n'.join(lines))
(DATA / 'results' / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
print('\n'.join(lines))
