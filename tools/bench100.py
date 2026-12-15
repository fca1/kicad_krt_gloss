"""Campagne comparative sur copies, depuis la racine du dépôt (Windows)."""
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
from pathlib import Path
import collections
import hashlib
import io
import json
import os
import re
import shutil
import subprocess as sp
import sys
import tarfile
import time

BASE = Path('.build/c100')
SRC = Path.home() / 'Documents/kicad_track_gloss_stress/sources'
KICAD = 'D:/kicad/bin/python.exe'
ENGINES = dict(v530='0ce1431', v540='b58a7e3', lots5='a931f22')
CONTROL = [
    "set22/esp32s3_m2_som",
    "set22/crazyflie_fpga_deck",
    "set15/gb_cart256k",
    "set11/meshbot_v1",
    "set23/micro_dmm",
    "set12/tensorrail_mini",
    "set17/rfswitch01",
    "set1/megadesk",
    "set10/cgmatt__nano_eeprom_programmer",
    "set10/unsignedarduino__esp32_camera_pcb",
    "set15/bm_svf",
    "set19/spwm_sine_inverter",
    "set21/picofx_pump",
    "set23/a7s_backplane"
]
SUFFIXES = ('.kicad_pcb', '.kicad_pro', '.kicad_dru')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory():
    # L'indentation du segment sert à distinguer les arcs de piste des contours.
    for path in sorted(SRC.glob('*/*.kicad_pcb')):
        data = path.read_bytes()
        first = re.search(rb'(?m)^([ \t]*)\(segment\s', data)
        indent = first[1] if first else b'\t'
        tags = collections.Counter(re.findall(
            rb'(?m)^' + indent + rb'\((segment|arc|via|zone)\s', data))
        yield dict(name=path.relative_to(SRC).as_posix()[:-10],
                   seg=tags[b'segment'], via=tags[b'via'], arc=tags[b'arc'],
                   zone=tags[b'zone'], pad=len(re.findall(rb'\(pad\s+"', data)),
                   smd=len(re.findall(rb'\(pad\s+"[^"]*"\s+smd\b', data)),
                   cu=len(set(re.findall(rb'\(\d+\s+"?((?:F|B|In\d+)\.Cu)', data))),
                   sha={s: digest(path.with_suffix(s)) for s in SUFFIXES
                        if path.with_suffix(s).is_file()})


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def prepare():
    BASE.mkdir(parents=True)
    save(BASE / 'inventory.json', list(inventory()))
    for key, rev in ENGINES.items():
        dest = BASE / 'engines' / key
        archive = sp.check_output(['git', 'archive', '--format=tar', rev,
                                   'dgloss', 'kicad_krt_gloss'])
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            tar.extractall(dest, filter='data')
        shutil.copytree('KRT/py_router', dest / 'KRT/py_router',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        ext = Path('KRT/rust_router/grid_router.pyd')
        (dest / ext).parent.mkdir()
        shutil.copyfile(ext, dest / ext)


def select():
    rows = json.loads((BASE / 'inventory.json').read_text(encoding='utf-8'))
    pool = [r for r in rows if r['seg'] and r['pad'] and '.kicad_pro' in r['sha']]
    seen, counts = set(), collections.Counter()
    chosen = []

    def dimensions(r):
        return [r['name'].split('/')[0], r['cu'], bool(r['arc']),
                '.kicad_dru' in r['sha'], min(4, int(r['via'] * 10 / r['seg'])),
                min(4, int(r['smd'] * 5 / r['pad'])), min(4, r['zone'] // 4),
                min(4, r['seg'] // r['pad']), r['via'] == 0]

    def add(r):
        assert r['sha'][SUFFIXES[0]] not in seen
        seen.add(r['sha'][SUFFIXES[0]])
        counts.update(enumerate(dimensions(r)))
        chosen.append(r)

    # Couvrir les profils rares sans consulter les sorties des moteurs.
    def score(r):
        return sum(1 / (1 + counts[x]) for x in enumerate(dimensions(r)))

    for name in CONTROL:
        add(next(r for r in pool if r['name'] == name))
    low = 0
    for high, quota in [(200, 12), (500, 23), (900, 23), (1500, 18),
                        (2500, 14), (4000, 7), (6000, 3)]:
        for _ in range(quota - sum(low < r['seg'] <= high for r in chosen)):
            add(max((r for r in pool if low < r['seg'] <= high and
                     r['sha'][SUFFIXES[0]] not in seen), key=score))
        low = high
    assert len(chosen) == 100
    orders = list(permutations(ENGINES))
    for i, r in enumerate(sorted(chosen, key=lambda x: -x['seg'])):
        r.update(id=f'{i + 1:03}', control=r['name'] in CONTROL, order=orders[i % 6])
        folder = BASE / 'boards' / r['id']
        folder.mkdir(parents=True)
        for suffix, sha in r['sha'].items():
            path = SRC / (r['name'] + suffix)
            shutil.copyfile(path, folder / path.name)
            assert digest(folder / path.name) == sha
    save(BASE / 'selection.json', sorted(chosen, key=lambda x: x['id']))


def play(row):
    src = BASE / 'boards' / row['id'] / (Path(row['name']).name + SUFFIXES[0])
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
               RAYON_NUM_THREADS='1', PYTHONUTF8='1', PYTHONDONTWRITEBYTECODE='1')
    for key in row['order']:
        target = BASE / 'runs' / row['id'] / key
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        with target.with_suffix('.log').open('wb') as log:
            code = sp.run([KICAD, '-B', 'tools/benchmark_pareto.py', src, target,
                           '--root', BASE / 'engines' / key], env=env, stdout=log,
                          stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW).returncode
        print(time.strftime('%H:%M:%S'), row['id'], key, code,
              round(time.monotonic() - start, 1), flush=True)


if __name__ == '__main__':
    if 'init' in sys.argv:
        prepare()
        select()
    else:
        selection = json.loads((BASE / 'selection.json').read_text(encoding='utf-8'))
        with ThreadPoolExecutor(7) as workers:
            list(workers.map(play, selection))
