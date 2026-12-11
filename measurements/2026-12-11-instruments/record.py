"""Record one run of the standalone benchmark with a Metal System Trace of Instruments (Xcode) and reduce the trace.

A run launches the benchmark under `xcrun xctrace record --template 'Metal System Trace'`, exports the table
metal-gpu-intervals of the trace and reduces it to one line per timed call of apply(): the start and end of its
passes, relative to the end of the first timestamp pass. On the development computer, MoltenVK encodes such a call as
these Metal passes: a timestamp pass ("Record GPU Counter Sample BlitEncoder"), the first blit ("Unknown Use
BlitEncoder"), one compute pass per effect ("vkCmdDispatch ComputeEncoder"), the second blit as a render pass with a
vertex and a fragment interval ("vkCmdBlitImage RenderEncoder", because it converts the format) and a second
timestamp pass. The end of a timestamp pass stands for the Vulkan timestamp that the benchmark reads.
"""
import gzip
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

DEVELOPER_DIR = '/Applications/Xcode.app/Contents/Developer'
XPATH = '/trace-toc/run[@number="1"]/data/table[@schema="metal-gpu-intervals"]'
WARMUP, TIMED = 500, 500
# number of effect passes of each configuration
PASSES = {'empty': 0, 'full': 15}
STAMP, FIRST_BLIT = 'Record GPU Counter Sample BlitEncoder', 'Unknown Use BlitEncoder'
DISPATCH, SECOND_BLIT = 'vkCmdDispatch ComputeEncoder', 'vkCmdBlitImage RenderEncoder'
CALL_COLUMNS = ['cb', 'ts2', 'blit_start', 'blit_end', 'blit', 'effects', 'effect_sum', 'final_start', 'final_end',
                'final', 'final_after_ts2']


def environment(icd):
    env = dict(os.environ, VK_ICD_FILENAMES=icd, VK_DRIVER_FILES=icd, VVPP_GPU_TIMESTAMPS='1',
               DEVELOPER_DIR=DEVELOPER_DIR)
    for name in ['VK_INSTANCE_LAYERS', 'VK_LOADER_LAYERS_ENABLE', 'VK_LOADER_DEBUG', 'DYLD_INSERT_LIBRARIES']:
        env.pop(name, None)
    return env


# one run under the recording; writes the trace and the exported table and returns the CSV line of the benchmark
def traced_run(bench, icd, config, width, height, trace, export, log):
    env = environment(icd)
    stdout = log.with_suffix('.stdout')
    for path in [trace, export, stdout]:
        if path.exists():
            raise RuntimeError(f'{path} exists')
    # xctrace leaves its raw kernel trace in the temporary folder, 0.3 to 0.5 GB per run; the saved trace does not
    # need it, so it is removed after the export
    temporary = Path(os.environ.get('TMPDIR', '/tmp'))
    before = set(temporary.glob('instruments*.ktrace'))
    args = ['xcrun', 'xctrace', 'record', '--template', 'Metal System Trace', '--output', str(trace),
            '--time-limit', '180s', '--no-prompt', '--target-stdout', str(stdout)]
    for name in ['VK_ICD_FILENAMES', 'VK_DRIVER_FILES', 'VVPP_GPU_TIMESTAMPS']:
        args += ['--env', f'{name}={env[name]}']
    args += ['--launch', '--', str(bench), str(width), str(height), config, str(WARMUP), str(TIMED)]
    p = subprocess.run(args, env=env, text=True, capture_output=True, timeout=600)
    log.write_text(p.stdout + p.stderr)
    if p.returncode or not trace.exists():
        raise RuntimeError(f'{config} {width}: xctrace record exit {p.returncode}, see {log}')
    line = next(line for line in stdout.read_text().splitlines() if line.startswith(config + ','))
    with export.open('wb') as f:
        q = subprocess.run(['xcrun', 'xctrace', 'export', '--input', str(trace), '--xpath', XPATH], env=env,
                           stdout=f, stderr=subprocess.PIPE, timeout=900)
    if q.returncode:
        raise RuntimeError(f'{config} {width}: xctrace export exit {q.returncode}: {q.stderr.decode()}')
    for leftover in set(temporary.glob('instruments*.ktrace')) - before:
        leftover.unlink()
    return line


# the intervals of the process bench in an exported table; the export writes a value once with an id and refers to
# it later with ref
def intervals(export):
    opener = gzip.open if str(export).endswith('.gz') else open
    with opener(export, 'rb') as f:
        root = ET.parse(f).getroot()
    columns = [col.find('mnemonic').text for col in root.find('.//schema').findall('col')]
    values = {}

    def resolve(element):
        if 'ref' in element.attrib:
            return values[element.attrib['ref']]
        for child in element.iter():
            if 'id' in child.attrib:
                values[child.attrib['id']] = child
        return element

    rows = []
    for row in root.iter('row'):
        record = dict(zip(columns, [resolve(child) for child in row]))
        process = record.get('process')
        if process is None or not process.attrib.get('fmt', '').startswith('bench'):
            continue
        label = record['event-label'].attrib.get('fmt', '')
        rows.append({'cmdbuffer': record['cmdbuffer-id'].text, 'encoder': record['encoder-id'].text,
                     'channel': record['channel-name'].text, 'name': label.split(':')[-1].split('(')[0].strip(),
                     'start': int(record['start'].text), 'duration': int(record['duration'].text)})
    return rows


# one pass, i.e. one encoder, from its intervals: Instruments sometimes splits the work of a pass into several
# intervals, e.g. when the GPU runs work of another process in between; start and end are those of the first and the
# last interval, busy is the sum of their durations
def encoder(parts):
    return {'name': parts[0]['name'], 'start': min(p['start'] for p in parts),
            'end': max(p['start'] + p['duration'] for p in parts), 'busy': sum(p['duration'] for p in parts)}


# the timed calls of apply() in an exported table, in the order of execution: for every call the times of its passes
# relative to the end of the first timestamp pass, in ns; returns these calls and the number of calls that lack a pass
def calls(export, config):
    buffers = {}
    for r in intervals(export):
        if r['name'] != 'GL/CL':
            buffers.setdefault(r['cmdbuffer'], []).append(r)
    found = []
    for cb, rows in buffers.items():
        names = {r['name'] for r in rows}
        if FIRST_BLIT not in names and SECOND_BLIT not in names:
            continue  # not a call of apply(), e.g. the upload of the source pattern
        found.append((min(r['start'] for r in rows), cb, rows))
    found.sort(key=lambda f: f[0])
    timed = found[-TIMED:]
    if len(timed) < TIMED:
        raise RuntimeError(f'{export}: only {len(found)} calls of apply()')
    result, incomplete = [], 0
    for _, cb, rows in timed:
        encoders = {}
        for r in rows:
            encoders.setdefault(r['encoder'], []).append(r)
        passes = sorted((encoder(parts) for parts in encoders.values()), key=lambda p: p['start'])
        stamps = [p for p in passes if p['name'] == STAMP]
        blits = [p for p in passes if p['name'] == FIRST_BLIT]
        dispatches = [p for p in passes if p['name'] == DISPATCH]
        render = [parts for parts in encoders.values() if parts[0]['name'] == SECOND_BLIT]
        fragment = [p for p in render[0] if p['channel'] == 'Fragment'] if len(render) == 1 else []
        if (len(stamps) != 2 or len(blits) != 1 or len(dispatches) != PASSES[config] or not fragment
                or len(passes) != 4 + PASSES[config]):
            incomplete += 1
            continue
        t0, ts2 = stamps[0]['end'], stamps[1]['end']
        blit, final = blits[0], encoder(fragment)
        result.append({'cb': cb, 'ts2': ts2 - t0, 'blit_start': blit['start'] - t0, 'blit_end': blit['end'] - t0,
                       'blit': blit['busy'], 'effects': len(dispatches), 'effect_sum': sum(d['busy'] for d in dispatches),
                       'final_start': final['start'] - t0, 'final_end': final['end'] - t0, 'final': final['busy'],
                       'final_after_ts2': sum(max(0, p['start'] + p['duration'] - max(p['start'], ts2))
                                              for p in fragment)})
    return result, incomplete
