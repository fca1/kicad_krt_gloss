"""Recognize stair-stepped bends and fit tangent circular arcs, in mm."""

from dataclasses import dataclass
import math

from .krt_api import Segment, arc_chords

# Fit accuracy is independent of electrical clearances. Leave enough straight
# copper at both ends to avoid manufacturing a near-zero segment at a terminal.
MAX_ERROR = .020
MIN_STUB = .025
MIN_STEPS = 4


@dataclass
class TrackArc:
    start: tuple
    mid: tuple
    end: tuple
    width: float
    layer: str
    net_id: int

    def chords(self):
        return [Segment(*a, *b, self.width, self.layer, self.net_id)
                for a, b in arc_chords(self.start, self.mid, self.end)]


@dataclass
class Bend:
    removed: tuple
    leads: tuple
    arc: TrackArc
    saved: float
    error: float


def _xy(p):
    return round(p.real, 6), round(p.imag, 6)


def _dot(a, b):
    return (a.conjugate() * b).real


def _cross(a, b):
    return (a.conjugate() * b).imag


def _deviation(points, center, radius):
    # Maximum distance to the circle occurs at an endpoint or at the foot
    # of the perpendicular on a chord. Checking vertices alone misses flats.
    outer = max(abs(p - center) for p in points) - radius
    inner = 0.
    for a, b in zip(points, points[1:]):
        if a != b:
            fraction = min(1., max(0., ((center - a) / (b - a)).real))
            inner = max(inner, radius - abs(a + fraction * (b - a) - center))
    return max(outer, inner)


def fit(points, segments):
    """Fit one turn including its two straight leads, preserving outer anchors."""
    if len(segments) < MIN_STEPS + 2:
        return None
    left, first, last, right = points[0], points[1], points[-2], points[-1]
    u, v = first - left, right - last
    if not u or not v:
        return None
    u, v = u / abs(u), v / abs(v)
    angle = math.atan2(_cross(u, v), _dot(u, v))
    if not math.radians(15) < abs(angle) < math.radians(150):
        return None
    # Both tangencies sit at R*tan(turn/2) from the virtual corner.
    corner = first + u * _cross(last - first, v) / _cross(u, v)
    factor = math.tan(abs(angle) / 2)
    lo = max(0., _dot(corner - first, u), _dot(last - corner, v)) / factor
    hi = (min(_dot(corner - left, u), _dot(right - corner, v)) - MIN_STUB) / factor
    template = segments[0]
    lo = max(lo, template.width / 2 + MIN_STUB)
    if hi <= lo:
        return None

    def geometry(radius):
        a, b = corner - u * radius * factor, corner + v * radius * factor
        center = a + 1j * math.copysign(radius, angle) * u
        return a, b, center

    def deviation(radius):
        a, b, center = geometry(radius)
        return _deviation([a, *points[1:-1], b], center, radius)

    from scipy.optimize import minimize_scalar
    result = minimize_scalar(deviation, bounds=(lo, hi), method="bounded",
                             options={"xatol": 1e-9})
    if not result.success or result.fun > MAX_ERROR - 2e-6:
        return None
    radius = float(result.x)
    a, b, center = geometry(radius)
    # Radial error bounds the two-way deviation only for one ordered sweep.
    # Reject reversals and loops even when every vertex lies on the circle.
    offsets = [(p - center) / (a - center) for p in points[1:-1]]
    fractions = [math.atan2(z.imag, z.real) / angle for z in offsets]
    if any(x > y + 1e-9 for x, y in zip([0., *fractions], [*fractions, 1.])):
        return None
    middle = center + (a - center) * complex(math.cos(angle / 2), math.sin(angle / 2))
    dimensions = template.width, template.layer, template.net_id
    arc = TrackArc(_xy(a), _xy(middle), _xy(b), *dimensions)
    leads = (Segment(*_xy(left), *arc.start, *dimensions),
             Segment(*arc.end, *_xy(right), *dimensions))
    old_length = sum(abs(p - q) for p, q in zip(points, points[1:]))
    saved = old_length - abs(left - a) - abs(b - right) - abs(angle) * radius
    if saved <= 3e-6:
        return None
    return Bend(tuple(segments), leads, arc, saved, float(result.fun))
