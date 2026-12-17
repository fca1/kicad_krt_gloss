//! Exact segment and rounded pad geometry for an immutable KRT snapshot.

// MinGW auto-import of python3.dll generated direct REL32 calls into python311.dll.
// ASLR can place the interpreter beyond their signed 2 GiB range. Use the MSVC
// import library and its local thunks for the Windows extension.
#[cfg(all(target_os = "windows", not(target_env = "msvc")))]
compile_error!("Build gloss_core for Windows with --target x86_64-pc-windows-msvc and python3.lib");

use numpy::PyReadonlyArray1;
use pyo3::{exceptions::PyValueError, prelude::*};
use std::collections::HashMap;
type Pt = (f64, f64);
type Line = (f64, f64, f64, f64);
type Rules = HashMap<i64, f64>;
fn orient(a: Pt, b: Pt, p: Pt) -> f64 {
    (b.0 - a.0) * (p.1 - a.1) - (b.1 - a.1) * (p.0 - a.0)
}
fn point(p: Pt, a: Pt, b: Pt) -> f64 {
    let (x, y) = (b.0 - a.0, b.1 - a.1);
    let l = x * x + y * y;
    let t = if l > 0. {
        (((p.0 - a.0) * x + (p.1 - a.1) * y) / l).clamp(0., 1.)
    } else {
        0.
    };
    (p.0 - (a.0 + t * x)).hypot(p.1 - (a.1 + t * y))
}
fn axis(a: Pt, b: Pt, c: Pt, d: Pt) -> f64 {
    if orient(a, b, c) * orient(a, b, d) < 0. && orient(c, d, a) * orient(c, d, b) < 0. {
        return 0.;
    }
    point(a, c, d)
        .min(point(b, c, d))
        .min(point(c, a, b))
        .min(point(d, a, b))
}
struct Pad {
    center: Pt,
    inner: Pt,
    rot: Pt,
    corners: [Pt; 4],
}
impl Pad {
    fn distance(&self, a: Pt, b: Pt) -> f64 {
        let (c, s) = self.rot;
        for (x, y) in [a, b] {
            let (u, v) = (x - self.center.0, y - self.center.1);
            if (u * c + v * s).abs() <= self.inner.0 && (-u * s + v * c).abs() <= self.inner.1 {
                return 0.;
            }
        }
        (0..4)
            .map(|i| axis(a, b, self.corners[i], self.corners[(i + 1) % 4]))
            .fold(f64::INFINITY, f64::min)
    }
}
struct Obstacle {
    net: i64,
    bounds: Line,
    rule: f64,
    radius: f64,
    shape: Shape,
}
enum Shape {
    Track(Pt, Pt),
    Pad(Pad),
}
// Sorted intervals, with a second level of bounding boxes for groups of 32.
// No quantization of copper coordinates or clearance thresholds.
#[pyclass(frozen)]
struct Index {
    items: Vec<Obstacle>,
    blocks: Vec<Line>,
    max_rule: f64,
    pads: bool,
}
impl Index {
    fn distance(&self, net: i64, line: Line, eff: f64, half: f64) -> f64 {
        let (x, y, u, v) = line;
        let (a, b) = ((x, y), (u, v));
        let reach = self.max_rule.max(eff) + half;
        let (left, right, low, high) = (
            x.min(u) - reach,
            x.max(u) + reach,
            y.min(v) - reach,
            y.max(v) + reach,
        );
        let mut best = f64::INFINITY;
        for (items, &(l, r, lo, hi)) in self.items.chunks(32).zip(&self.blocks) {
            if l > right {
                break;
            }
            if r < left || hi < low || lo > high {
                continue;
            }
            for item in items {
                if item.net == net {
                    continue;
                }
                let (l, r, lo, hi) = item.bounds;
                let rule = eff.max(item.rule);
                let delta = if self.pads { rule + half } else { reach };
                if l > x.max(u) + delta
                    || r < x.min(u) - delta
                    || lo > y.max(v) + delta
                    || hi < y.min(v) - delta
                {
                    continue;
                }
                let d = match &item.shape {
                    Shape::Track(c, d) => axis(a, b, *c, *d) - item.radius,
                    Shape::Pad(p) => (p.distance(a, b) - item.radius).max(0.),
                };
                best = best.min(d - (rule - eff));
            }
        }
        if !self.pads && best.is_infinite() {
            1e9
        } else {
            best
        }
    }
}
#[pymethods]
impl Index {
    #[new]
    fn new(
        ids: PyReadonlyArray1<'_, i64>,
        cols: Vec<PyReadonlyArray1<'_, f64>>,
        rules: Rules,
        tracks: Rules,
        pads: bool,
    ) -> PyResult<Self> {
        let ids = ids.as_array();
        let values: Vec<_> = cols.iter().map(|v| v.as_array()).collect();
        if values.len() != if pads { 10 } else { 5 } || values.iter().any(|v| v.len() != ids.len())
        {
            return Err(PyValueError::new_err("inconsistent KRT columns"));
        }
        let mut items = Vec::with_capacity(ids.len());
        let mut max_rule = rules
            .values()
            .chain(tracks.values())
            .copied()
            .fold(0., f64::max);
        for (i, &net) in ids.iter().enumerate() {
            let get = |j: usize| values[j][i];
            if values.iter().any(|v| !v[i].is_finite()) {
                return Err(PyValueError::new_err("nonfinite geometry"));
            }
            let (x, y, u, v, r) = (get(0), get(1), get(2), get(3), get(4));
            let mut rule = rules.get(&net).copied().unwrap_or(0.);
            let (bounds, shape) = if pads {
                let (c, s, ex, ey) = (get(5), get(6), get(7), get(8));
                rule = rule.max(get(9));
                let (ix, iy) = (u - r, v - r);
                let corners = [(-ix, -iy), (ix, -iy), (ix, iy), (-ix, iy)]
                    .map(|(h, k)| (x + h * c - k * s, y + h * s + k * c));
                (
                    (x - ex, x + ex, y - ey, y + ey),
                    Shape::Pad(Pad {
                        center: (x, y),
                        rot: (c, s),
                        inner: (ix, iy),
                        corners,
                    }),
                )
            } else {
                rule = rule.max(tracks.get(&net).copied().unwrap_or(0.));
                (
                    (x.min(u) - r, x.max(u) + r, y.min(v) - r, y.max(v) + r),
                    Shape::Track((x, y), (u, v)),
                )
            };
            max_rule = max_rule.max(rule);
            items.push(Obstacle {
                net,
                bounds,
                rule,
                radius: r,
                shape,
            });
        }
        items.sort_unstable_by(|a, b| a.bounds.0.total_cmp(&b.bounds.0));
        let blocks = items
            .chunks(32)
            .map(|chunk| {
                chunk.iter().fold(chunk[0].bounds, |(l, r, lo, hi), o| {
                    let (a, b, c, d) = o.bounds;
                    (l.min(a), r.max(b), lo.min(c), hi.max(d))
                })
            })
            .collect();
        Ok(Self {
            items,
            blocks,
            max_rule,
            pads,
        })
    }
    fn prepared_pad_distance(&self, net: i64, line: Line, eff: f64, half: f64) -> f64 {
        self.distance(net, line, eff, half)
    }
    fn _exact_foreign_segment_distance(&self, net: i64, line: Line, eff: f64, half: f64) -> f64 {
        self.distance(net, line, eff, half)
    }
    // None delegates near-threshold comparisons to KRT's original NumPy path.
    fn early_segment(
        &self,
        copper: &Index,
        net: i64,
        lines: Vec<(Line, f64)>,
        eff: f64,
        eps: f64,
    ) -> Vec<Option<bool>> {
        lines
            .into_iter()
            .map(|(line, half)| {
                let required = eff + half - eps;
                for index in [self, copper] {
                    let dist = index.distance(net, line, eff, half);
                    if (dist - required).abs() <= 1e-10 || dist.is_nan() {
                        return None;
                    }
                    if dist < required {
                        return Some(false);
                    }
                }
                Some(true)
            })
            .collect()
    }
}

mod contacts;
#[pymodule]
fn gloss_core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<Index>()?;
    m.add_function(wrap_pyfunction!(contacts::_touches_other_same_net, m)?)?;
    Ok(())
}
