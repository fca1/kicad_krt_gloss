use super::*;
// KRT pos_key is the authoritative rounding rule, including ties.
#[pyfunction]
pub fn _touches_other_same_net(
    line: Line,
    width: f64,
    others: Vec<Line>,
    vias: Vec<(f64, f64, f64)>,
    allowed: Vec<Pt>,
    key: &Bound<'_, PyAny>,
) -> PyResult<Option<bool>> {
    let (x, y, u, v) = line;
    let (a, b) = ((x, y), (u, v));
    let (dx, dy) = (u - x, v - y);
    let len = dx.hypot(dy);
    let norm = |p: Pt| key.call1(p)?.extract::<Pt>();
    for (cx, cy, dx2, dy2) in others {
        let (c, d) = ((cx, cy), (dx2, dy2));
        if len > 1e-9 {
            let (ux, uy) = (dx / len, dy / len);
            let offset = |(i, j): Pt| ((i - x) * uy - (j - y) * ux).abs();
            let deviation = offset(c).max(offset(d));
            if (deviation - 1e-7).abs() < 1e-12 {
                return Ok(None);
            }
            if deviation <= 1e-7 {
                let along = |(i, j): Pt| (i - x) * ux + (j - y) * uy;
                let (l, r) = (along(c), along(d));
                let overlap = len.min(l.max(r)) - 0f64.max(l.min(r));
                if (overlap - 1e-7).abs() < 1e-12 {
                    return Ok(None);
                }
                if overlap > 1e-7 {
                    return Ok(Some(true));
                }
            }
        }
        if (orient(a, c, d) > 0.) != (orient(b, c, d) > 0.)
            && (orient(a, b, c) > 0.) != (orient(a, b, d) > 0.)
        {
            let old = [norm(c)?, norm(d)?];
            let mut shared = false;
            for p in [norm(a)?, norm(b)?] {
                if old.contains(&p) {
                    if !allowed.contains(&p) {
                        return Ok(Some(true));
                    }
                    shared = true;
                }
            }
            if !shared {
                return Ok(Some(true));
            }
        }
    }
    for (i, j, size) in vias {
        let radius = (size + width) / 2.;
        let dist = if dx * dx + dy * dy < 1e-10 {
            (i - x).hypot(j - y)
        } else {
            point((i, j), a, b)
        };
        if (dist - radius).abs() <= 1e-12 {
            return Ok(None);
        }
        if dist <= radius && !allowed.contains(&norm((i, j))?) {
            return Ok(Some(true));
        }
    }
    Ok(Some(false))
}
