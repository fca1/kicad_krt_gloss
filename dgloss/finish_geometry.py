"""Analytic octilinear paths. Coordinates are integer KiCad nanometres."""

import math

NM = 1_000_000


def descending_lattice(lower, upper, spacing):
    """Sample integer support positions from the optimum, including both bounds."""
    stride = max(1, math.floor(spacing))
    yield from range(upper, lower, -stride)
    if upper >= lower:
        yield lower


def native(point):
    return tuple(round(x * NM) for x in point)


def grows_octilinear(before, after):
    """Compare native lengths A + B sqrt(2) without rounding or a tolerance.

    Each input lists pairs of endpoints in integer KiCad units. Non-octilinear
    segments have no such proof and must not qualify for the width exception.
    """
    result = _octilinear_growth(before, after)
    return True if result is None else result


def _octilinear_growth(before, after):
    straight = diagonal = 0
    for sign, edges in ((-1, before), (1, after)):
        for a, b in edges:
            dx, dy = (abs(u - v) for u, v in zip(a, b))
            if dx == dy and dx:
                diagonal += sign * dx
            elif (dx == 0) != (dy == 0):
                straight += sign * (dx + dy)
            else:
                return None
    if straight >= 0 and diagonal >= 0:
        return bool(straight or diagonal)
    if straight <= 0 and diagonal <= 0:
        return False
    return (straight**2 > 2 * diagonal**2) == (straight > 0)


def path_grows(before, after):
    """Compare native runs exactly, falling back to Euclidean length off-axis."""
    result = _octilinear_growth(zip(before, before[1:]), zip(after, after[1:]))
    return length(after) > length(before) if result is None else result


def simplify(points):
    out = []
    for p in points:
        if out and p == out[-1]:
            continue
        if len(out) >= 2:
            a, b = out[-2:]
            u, v = (b[0] - a[0], b[1] - a[1]), (p[0] - b[0], p[1] - b[1])
            if u[0] * v[1] == u[1] * v[0] and u[0] * v[0] + u[1] * v[1] > 0:
                out.pop()
        out.append(p)
    return tuple(out)


def shortest_forms(a, b):
    """Extreme and balanced representatives of the octilinear shortest paths."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = min(abs(dx), abs(dy))
    diag = ((d if dx > 0 else -d), (d if dy > 0 else -d))
    axis = (dx - diag[0], dy - diag[1])
    paths = set()
    for u, v in ((axis, diag), (diag, axis)):
        bend = (a[0] + u[0], a[1] + u[1])
        paths.add(simplify((a, bend, b)))
        # Split the repeated direction equally; integer multiples preserve 45°.
        half = tuple((1 if x >= 0 else -1) * (abs(x) // 2) for x in u)
        middle = a[0] + half[0], a[1] + half[1]
        paths.add(simplify((a, middle, (middle[0] + v[0], middle[1] + v[1]), b)))
    return sorted(p for p in paths if len(p) >= 2)


def length(path):
    return math.fsum(math.dist(a, b) for a, b in zip(path, path[1:]))


def quality(path, axes):
    """Count incompatible SMD entries, reversals, sharp turns, then bends."""
    directions = []
    for a, b in zip(path, path[1:]):
        x, y = b[0] - a[0], b[1] - a[1]
        if x or y:
            directions.append((x, y))
    if not directions:
        return (2, 0, 0, 0, 0)
    misses = sum(
        round(axis[0] * v[1] - axis[1] * v[0]) != 0
        for axis, v in zip(axes, (directions[0], directions[-1]))
        if axis
    )
    dots = [x * u + y * v for (x, y), (u, v) in zip(directions, directions[1:])]
    return (
        misses,
        sum(d < 0 for d in dots),
        sum(d <= 0 for d in dots),
        len(directions) - 1,
        round(length(path)),
    )
