"""Limit KiCad 10 CLI startup to the stock libraries referenced by the PCB."""
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
from contextlib import contextmanager


def _stock_rows(table, pcb):
    # Only the standard, flat, native table is understood. Select by library
    # nickname, never by component value or reference.
    rows = table.splitlines()
    if ([s.strip() for s in rows[:2]] != ['(fp_lib_table', '(version 7)']
            or not rows or rows[-1].strip() != ')'):
        return None
    ids = re.findall(rb'\(footprint\s+"([^"\\]*)"', pcb)
    if not ids or len(ids) != len(re.findall(rb'\(footprint\s', pcb)):
        return None
    names = {item.split(b':', 1)[0].lower() for item in ids}
    selected = rows[:2]
    seen = set()
    for row in rows[2:-1]:
        match = re.fullmatch(
            r'\s*\(lib \(name "([\w.+-]+)"\) \(type "KiCad"\) '
            r'\(uri "\$\{KICAD10_FOOTPRINT_DIR\}/\1\.pretty"\) '
            r'\(options ""\) \(descr "[^"]*"\)\)', row, re.ASCII)
        if not match or match[1].lower() in seen:
            return None
        seen.add(match[1].lower())
        if match[1].lower().encode() in names:
            selected.append(row)
    if len(selected) == 2 or len(selected) == len(rows) - 1:
        return None
    return '\n'.join(selected + [')', ''])


def _project_libraries(table, pcb, stock, destination):
    """Mirror only byte-identical stock footprints named by this board.

    Leave a whole library in place for any missing, qualified differently,
    or nonstandard footprint. Source paths come from directory entries,
    never from concatenating a footprint name into a filesystem path.
    """
    refs = {}
    for item in re.findall(rb'\(footprint\s+"([^"\\]*)"', pcb):
        lib, _, name = item.decode('utf-8').partition(':')
        refs.setdefault(lib.lower(), set()).add(name)
    prefix = '${KICAD10_FOOTPRINT_DIR}/'
    for lib in re.findall(r'\(name "([^"]+)"\)', table):
        names = refs[lib.lower()]
        if not names or not all(re.fullmatch(r'[A-Za-z0-9_.,()+-]+', name) for name in names):
            continue
        folder = lib + '.pretty'
        source = stock / folder
        if not source.is_dir():
            continue
        files = [f for f in source.iterdir()
                 if f.suffix == '.kicad_mod' and f.stem in names]
        if len(files) != len(names):
            continue
        mirror = destination / folder
        mirror.mkdir()
        for f in files:
            shutil.copyfile(f, mirror / f.name)
        table = table.replace('"' + prefix + folder + '"', '"' + mirror.as_posix() + '"')
    return table


def _environment(cli, board, root):
    template = Path(cli).resolve().parents[1] / 'share/kicad/template/fp-lib-table'
    config = Path(os.environ['APPDATA']) / 'kicad/10.0'
    table = (config / 'fp-lib-table').read_text(encoding='utf-8')
    # Custom libraries, table cascades and custom config locations retain
    # their usual resolution. Only accept a single stock table by absolute URI.
    match = re.fullmatch(
        r'\(fp_lib_table\s+\(version 7\)\s+\(lib \(name "KiCad"\) '
        r'\(type "Table"\) \(uri "([^"]+)"\) \(options ""\) '
        r'\(descr "[^"]*"\)\)\s*\)\s*', table)
    if not match or Path(match[1]) != template:
        return None
    pcb = board.read_bytes()
    if b'(generator_version "10.0")' not in pcb[:512]:
        return None
    filtered = _stock_rows(template.read_text(encoding='utf-8'), pcb)
    if not filtered:
        return None
    destination = root / '10.0'
    destination.mkdir()
    for name in ('kicad_common.json', 'pcbnew.json', 'kicad.json',
                 'sym-lib-table', 'design-block-lib-table'):
        shutil.copyfile(config / name, destination / name)
    common = (destination / 'kicad_common.json').read_text(encoding='utf-8')
    if ('KICAD10_FOOTPRINT_DIR' not in os.environ and 'KICAD10_FOOTPRINT_DIR' not in common
            and not any(c in str(root) for c in '"$%')):
        filtered = _project_libraries(filtered, pcb, template.parent.parent / 'footprints', destination)
    (destination / 'fp-lib-table').write_text(filtered, encoding='utf-8')
    return dict(os.environ, KICAD_CONFIG_HOME=str(root))


@contextmanager
def drc_environment(cli, board):
    # A separate directory per process also prevents concurrent CLI saves
    # from racing on the user's preferences. No environment mutation in KiCad.
    if (sys.platform != 'win32' or 'KICAD_CONFIG_HOME' in os.environ
            or 'APPDATA' not in os.environ or not board.is_file()
            or (board.parent / 'fp-lib-table').exists()):
        yield {}
        return
    with tempfile.TemporaryDirectory(prefix='gloss-cli-') as home:
        try:
            env = _environment(cli, board, Path(home))
        except (OSError, ValueError, IndexError):
            env = None
        yield {'env': env} if env else {}
