"""Translate a two-layer dogleg along parallel supports.

Project the board's via centres onto the long support. Evaluate each event
at the support and at the two minimum legal diagonal offsets. Reconstruct
the opposite support from the last corner and the minimum terminal leg.
All intersections use the same local frame, also for diagonal supports.
"""

from dataclasses import replace
from math import dist, hypot, sqrt, ceil
from .execution import perf_counter
from .profiles import bends, smooth, profiles, octile
from .krt_api import calculate_route_length as length
from .route_geometry import _octolinear_points


def rails(context, via, left, right, deadline):
    from .alternatives import Edit

    p, r = left.points, right.points
    c, d = left.tracks, right.tracks
    step = context.coord.grid_step
    for i in range(2, len(p)):
        if c[i - 1].width != c[0].width or any(s.width != c[0].width for s in c[:i]):
            break
        a = p[i]
        dx, dy = (v - u for u, v in zip(a, p[i - 1]))
        D = hypot(dx, dy)
        if D < step:
            continue
        ux, uy = dx / D, dy / D

        def local(t):
            x, y = t[0] - a[0], t[1] - a[1]
            return x * ux + y * uy, y * ux - x * uy

        def native(x, y):
            return round(a[0] + x * ux - y * uy, 6), round(a[1] + x * uy + y * ux, 6)

        # Quantize the minimum step upwards along its actual direction.
        diag = (
            ceil(step * 1e6 / hypot(ux + uy, uy - ux) * max(abs(ux + uy), abs(uy - ux)))
            / 1e6
            / max(abs(ux + uy), abs(uy - ux))
        )
        events = sorted(
            {local((v.x, v.y))[0] for v in context.pcb_data.vias if v is not via}
        )
        for j in range(3, len(r)):
            if d[j - 1].width != d[0].width:
                break
            b = r[j]
            x, y = local(b)
            if x <= step:
                continue
            u, v = local(r[j - 1])
            z, h = local(r[j - 2])
            if (
                abs(v - h) > 1e-8
                or u <= z
                or x <= u
                or abs(abs(y - v) - (x - u)) > 1.0e-8
            ):
                continue
            old = c[:i] + d[:j]
            limit = length(old)
            if limit - octile(a, b) <= 1e-6:
                continue
            initial = bends(p[: i + 2]) + bends(r[: j + 2])
            sign = 1 if y > v else -1
            for offset in (0, diag, -diag):
                for level in {v, y - sign * diag}:
                    last = x - abs(level - y)
                    if last <= 0:
                        continue
                    lateral = abs(level - offset)
                    cost = (
                        last
                        + (sqrt(2) - 1) * (abs(offset) + lateral)
                        + sqrt(2) * abs(level - y)
                    )
                    if cost >= limit - 1e-6:
                        continue
                    for shift in events:
                        if perf_counter() >= deadline:
                            return
                        if shift < step + abs(offset) or shift + lateral > last - step:
                            continue
                        pos = native(shift, offset)
                        U = (
                            (pos, native(shift - abs(offset), 0), a)
                            if offset
                            else (pos, a)
                        )
                        V = (
                            pos,
                            native(shift + lateral, level),
                            native(last, level),
                            b,
                        )
                        before = U + p[i + 1 : i + 2]
                        after = V + r[j + 1 : j + 2]
                        drop = initial - bends(before) - bends(after)
                        if drop < 0 or not smooth(before) or not smooth(after):
                            continue
                        if not all(
                            _octolinear_points(f, t)
                            for P in (U, V)
                            for f, t in zip(P, P[1:])
                        ):
                            continue
                        for first in profiles(U, c[:i], step):
                            for second in profiles(V, d[:j], step):
                                yield Edit(
                                    old,
                                    first + second,
                                    drop,
                                    (a, b),
                                    via,
                                    replace(via, x=pos[0], y=pos[1], uuid=""),
                                )


def slides(context, via, straight, elbow, deadline):
    """Slide along a straight run, keeping one elbow on the other layer.

    Event coordinates are orthogonal projections of via centres onto the
    support, plus the endpoint of the admissible minimum-step interval.
    Stop at a change of width, direction, or any branch boundary.
    """
    from .alternatives import Edit
    from .profiles import connectors, direction

    step = context.coord.grid_step
    p, q = straight.points, elbow.points
    c, d = straight.tracks, elbow.tracks

    def extent(points, segments, corners):
        n = 0
        for i, s in enumerate(segments):
            if s.width != segments[0].width:
                break
            if i and direction(points[i - 1], points[i]) != direction(
                points[i], points[i + 1]
            ):
                corners -= 1
            if corners < 0:
                break
            n += 1
        return n

    i, j = extent(p, c, 0), extent(q, d, 1)
    if i == 0 or j < 2 or bends(q[: j + 1]) != 1:
        return
    a, b = p[i], q[j]
    old = c[:i] + d[:j]
    limit = length(old)
    if limit - octile(a, b) < 1e-6:
        return
    span = dist(a, p[0])
    if span < step:
        return
    ux, uy = ((t - f) / span for t, f in zip(p[0], a))
    events = {
        (v.x - a[0]) * ux + (v.y - a[1]) * uy
        for v in context.pcb_data.vias
        if v is not via
    }
    events.add(step)
    before = bends(p[: i + 2]) + bends(q[: j + 2])
    for event in sorted(events):
        if perf_counter() >= deadline:
            return
        if not step - 1e-9 <= event < span:
            continue
        pos = round(a[0] + event * ux, 6), round(a[1] + event * uy, 6)
        if pos == (via.x, via.y) or not _octolinear_points(a, pos):
            continue
        if dist(pos, a) + octile(pos, b) >= limit - 1e-6:
            continue
        u = (pos,) + p[i : i + 2]
        for line in connectors(pos, b, d[0]):
            v = line + q[j + 1 : j + 2]
            drop = before - bends(u) - bends(v)
            if drop < 0 or not smooth(u) or not smooth(v):
                continue
            for x in profiles((pos, a), c[:i], step):
                for y in profiles(line, d[:j], step):
                    yield Edit(
                        old,
                        x + y,
                        drop,
                        (a, b),
                        via,
                        replace(via, x=pos[0], y=pos[1], uuid=""),
                    )
