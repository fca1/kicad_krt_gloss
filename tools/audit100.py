"""Relire toutes les versions avec les mêmes métriques, hors chronométrage."""
from itertools import combinations
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import time

from bench100 import BASE, ENGINES, KICAD, digest, save

OUT = BASE / 'analysis'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def native(path, project):
    """Recharge une copie avec le projet, sans utiliser les caches du moteur."""
    import hashlib
    import pcbnew

    with tempfile.TemporaryDirectory(dir=BASE) as folder:
        local = Path(folder) / project.name
        for side in project.parent.iterdir():
            if side.suffix in ('.kicad_pro', '.kicad_dru'):
                shutil.copyfile(side, local.parent / side.name)
        shutil.copyfile(path, local)
        board = pcbnew.LoadBoard(str(local.resolve()))
        board.BuildConnectivity()
        if list(board.Zones()) and pcbnew.ZONE_FILLER(board).Fill(board.Zones()) is False:
            raise RuntimeError(f'Remplissage refusé pour {path}')
        board.BuildConnectivity()
        graph = board.GetConnectivity()
        ids = {}
        for pad in board.GetPads():
            if not pad.GetNetCode():
                continue
            uid = pad.m_Uuid.AsString()
            if uid in ids:
                continue
            group = tuple(sorted({uid} | {x.m_Uuid.AsString() for x in
                          graph.GetConnectedItems(pad) if x.GetClass() == 'PAD'}))
            for member in group:
                ids[member] = group
        groups = sorted(set(ids.values()))
        tracks = list(board.GetTracks())
        return dict(pads=len(ids), groups=len(groups), missing=graph.GetUnconnectedCount(False),
                    connected=hashlib.sha256(json.dumps(groups).encode()).hexdigest(),
                    vias=sum(t.GetClass() == 'PCB_VIA' for t in tracks),
                    arcs=sum(t.GetClass() == 'PCB_ARC' for t in tracks),
                    objects=sum(t.GetClass() in ('PCB_TRACK', 'PCB_ARC') for t in tracks),
                    mm=round(sum(t.GetLength() for t in tracks if t.GetClass()
                                 in ('PCB_TRACK', 'PCB_ARC')) / 1e6, 6))


def audit(row, folders):
    sys.path.insert(0, str(Path.cwd()))
    # Charger le module seul pour éviter l'enregistrement de l'ActionPlugin.
    import importlib.util
    spec = importlib.util.spec_from_file_location('runtime', 'kicad_krt_gloss/runtime.py')
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    runtime.configure_krt_runtime()
    import wx
    from benchmark_pareto import copper_signature
    from gloss_quality import compare, compare_routes, features, measure

    app = wx.App(False)
    wx.Log.SetActiveTarget(wx.LogStderr())
    project = next((BASE / 'boards' / row['id']).glob('*.kicad_pcb'))
    paths = {}
    trials = {}
    for key, folder in folders.items():
        result = load(folder / 'result.json')
        if result['sha256'] != row['sha']:
            raise ValueError(f'Empreintes divergentes {folder}')
        trial = trials[key] = {k: v for k, v in result.items() if k not in (
            'routes', 'geometry', 'joint', 'caches', 'audit', 'sha256', 'board')}
        trial['comparisons'] = len(result.get('audit', []))
        src = folder / 'source.kicad_pcb'
        if src.exists():
            paths.setdefault('source', src)
            trial['input_copper'] = copper_signature(src)
        if result['accepted']:
            out = folder / 'candidate.kicad_pcb'
            if (digest(out) != result['geometry']['output']['sha256']
                    or digest(src) != result['geometry']['source']['sha256']
                    or copper_signature(out) != result['copper_sha256']):
                raise ValueError(f'Sortie modifiée {folder}')
            paths[key] = out

    metrics, geom, routes, pairs = {}, {}, {}, {}
    for k, path in paths.items():
        copper = copper_signature(path)
        reading = native(path, project)
        geom[k] = m, angles = measure(path)
        routes[k] = f, _ = features(path)
        metrics[k] = dict(**reading, copper=copper, file=m['sha256'], bends=m['bends'],
                          sharp=m['sharp'], entries=len(angles),
                          axial=sum(a == 0 for a in angles.values()), **f)
        if k != 'source':
            t = trials[k]
            if t['input_copper'] != metrics['source']['copper']:
                raise ValueError(f"Cuivre initial différent {row['id']} {k}")
            if t['via_out'] != reading['vias'] or abs(t['native_length_mm']-reading['mm']) > .00001:
                raise ValueError(f"Relecture divergente {row['id']} {k}")
            t['pads_ok'] = all(metrics['source'][x] == reading[x] for x in
                               ['connected', 'pads', 'groups', 'missing'])
    for a, b in combinations(metrics, 2):
        change = compare_routes(routes[a], routes[b])
        pads = compare(geom[a], geom[b])
        pairs[a + '_' + b] = dict(**{k: pads[k] for k in (
            'comparable', 'improved', 'axial_gained', 'degraded', 'lost', 'added', 'angles')},
            **change['changes'], details=change['details'])
    save(OUT / (row['id'] + '.json'), dict(**row, trials=trials, metrics=metrics, pairs=pairs))


def collect(rows, watch):
    OUT.mkdir(exist_ok=True)
    pending = rows.copy()
    while pending:
        for row in pending.copy():
            n = row['id']
            if (OUT / (n + '.json')).exists():
                pending.remove(row)
                continue
            if not all((BASE / 'runs' / n / k / 'result.json').exists() for k in ENGINES):
                continue
            with (OUT / (n + '.log')).open('wb') as log:
                code = sp.run([KICAD, '-B', __file__, 'read', n], stdout=log,
                              stderr=sp.STDOUT, creationflags=sp.CREATE_NO_WINDOW).returncode
            print(n, code, flush=True)
            pending.remove(row)
        if not watch or not pending:
            break
        time.sleep(8)


if __name__ == '__main__':
    rows = load(BASE / 'selection.json')
    if sys.argv[1] == 'read':
        n = sys.argv[2]
        row = next(r for r in rows if r['id'] == n)
        audit(row, {k: BASE / 'runs' / n / k for k in ENGINES})
        os._exit(0)
    else:
        collect(rows, 'watch' in sys.argv)
