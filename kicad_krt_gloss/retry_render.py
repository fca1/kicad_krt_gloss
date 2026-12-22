"""Reuse KiCad's own serialized copper during one native subset recovery."""
from collections import defaultdict
import re


def _split(data):
    """Only accept KiCad 10's contiguous, net-grouped native track section."""
    starts = list(re.finditer(rb'(?m)^\t\((\w+)', data))
    rows = [i for i, m in enumerate(starts) if m[1] in (b'segment', b'via', b'arc')]
    if not rows or rows[-1] - rows[0] + 1 != len(rows):
        return None
    begin = starts[rows[0]].start()
    end = (starts[rows[-1]+1].start() if rows[-1]+1 < len(starts)
           else data.rfind(b'\n)')+1)
    if end <= begin:
        return None
    blocks = {}
    previous = None
    for i in rows:
        a = starts[i].start()
        b = starts[i+1].start() if i < rows[-1] else end
        item = data[a:b]
        nets = re.findall(rb'(?m)^\t\t\(net "([^"\\]*)"\)\r?$', item)
        if len(nets) != 1 or not item.endswith((b'\n\t)\r\n', b'\n\t)\n')):
            return None
        name = nets[0].decode('utf-8')
        if name != previous:
            if name in blocks:
                return None
            previous = name
            blocks[name] = []
        blocks[name].append(item)
    return data[:begin], {n: b''.join(v) for n, v in blocks.items()}, data[end:]


def _keys(names, results, outcome):
    # Preserve order, direction, duplicates and via move chains. Do not rely
    # on the net code assigned by KiCad when reloading a detached board.
    keys = defaultdict(list)
    for s in outcome.input_strip_segments:
        if getattr(s, 'gloss_arc_fixed', False):
            return None
        keys[names[s.net_id]].append(('old', s.start_x, s.start_y, s.end_x,
                                      s.end_y, s.width, s.layer, getattr(s, 'uuid', None)))
    for row in results:
        for s in row.get('new_segments') or ():
            keys[names[s.net_id]].append(('new', s.start_x, s.start_y, s.end_x,
                                          s.end_y, s.width, s.layer))
        for a in row.get('new_arcs') or ():
            keys[names[a.net_id]].append(('arc', tuple(a.start), tuple(a.mid),
                                          tuple(a.end), a.width, a.layer))
    for row in outcome.changes['vias']:
        v, w = row['old'], row.get('new')
        if w and w.net_id != v.net_id:
            return None
        keys[names[v.net_id]].append(('via', row.get('stage'), v.x, v.y, v.size,
                                      v.drill, tuple(v.layers), getattr(v, 'uuid', None),
                                      (w.x, w.y, w.size, w.drill, tuple(w.layers)) if w else None))
    return {n: tuple(k) for n, k in keys.items()}


class NativeRetries:
    """Every variant comes from a verified preview of this same input.

    Unknown combinations go through the ordinary native writer. A complete
    CLI DRC still runs on each distinct candidate. Finally check the winning
    board against an independent native rendering before allowing live apply.
    """
    def __init__(self, names, results, outcome, render):
        self.names, self.results, self.outcome = names, results, outcome
        self.render = render
        self.enabled = len(set(names.values())) == len(names)
        self.source = None
        self.blocks = {}
        self.hits = 0

    def __call__(self, source, target):
        if not self.enabled:
            return self.render(source, target)
        keys = _keys(self.names, self.results, self.outcome)
        if keys is None:
            return self.render(source, target)
        if self.source is not None:
            if self.source != source.read_bytes():
                raise ValueError("Board changed during native recovery")
            if keys.keys() <= self.blocks.keys():
                parts = [values.get(keys.get(net, ())) for net, values in self.blocks.items()]
                if all(parts):
                    target.write_bytes(b''.join([self.head, *parts, self.tail]))
                    self.hits += 1
                    return
        self.render(source, target)
        split = _split(target.read_bytes())
        if not split or not keys.keys() <= split[1].keys():
            self.enabled = False
            return
        head, blocks, tail = split
        if self.source is None:
            self.source = source.read_bytes()
            self.head, self.tail = head, tail
            self.blocks = {net: {} for net in blocks}
        if head != self.head or tail != self.tail or list(blocks) != list(self.blocks):
            self.enabled = False
            return
        for net, data in blocks.items():
            if self.blocks[net].setdefault(keys.get(net, ()), data) != data:
                self.enabled = False
                return

    def verify(self, source, target):
        if self.hits and getattr(self.outcome, '_drc_board', None):
            self.render(source, target)
            if self.outcome._drc_board.pcb != target.read_bytes():
                raise ValueError("Native rendering differs from the certified retry")
