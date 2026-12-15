# Track Gloss — executable work specification

This document translates the functional specification in
[`gloss_rules.md`](gloss_rules.md) into architecture, stages, and technical
responsibilities. `gloss_rules.md` remains authoritative: any discrepancy must
be corrected here rather than by weakening the specification.

## Implementation principles

- Treat KRT as a library and write as little code as possible.
- The received routing, KiCad rules, and KRT checks are authoritative.
- Do not change Rust, KRT algorithms, or upstream grid construction without
  explicit approval.
- Reuse KRT types, geometry, length calculation, connectivity, rules, and
  obstacle checks.
- Work at the actual KRT grid resolution, with no arbitrary micron search or
  independent resolution.
- Use the grid step for shortcut selection and bend scoring. Simplification,
  entry finishing and centering have their own acceptance rules.

## Entry points and recovery in 5.3.0

The plugin and CLI call `run_final_gloss()`, which delegates to `run_post_smooth_gloss()`. Neither forces a preliminary smoothing pass. The [KRT API](gloss_krt_python_api.md) also accepts pre-smoothed routing. Resolve exclusions on current copper. Keep out-of-scope objects as obstacles, exclude unsafe arc nets and hold supported arcs fixed during straight-track search.

G0 shares a context within an attempt. After local rejection, restore the reference state, rebuild the subset and certify it. Reference data belongs to the copper and rules that produced it. Optional centering runs near the end of search before validation.

### Branches and obstacles

G0 expands the selected segments into elementary branches using KRT topology. Traversal stops at pads, free ends and junctions. Width changes alone do not break a connection. The full net remains available for checks. Each replacement updates editable segment identities. KRT collinear merging requires proof of unchanged copper support and connectivity.

At a collinear T, the branch may slide on a geometrically unchanged rail. Without that rail all rewritten branches must be editable. The foreign obstacle view follows net and grid updates. Invalidate affected models after both edits and rollback.

## Stage breakdown

### G0 — integration

Start from the supplied copper and resolve scope and protections. Preserve the input if no change survives. No checked nets disables the dialog action. An empty net list at the engine API can select the entire board.

### G1 — visualization

Draw old paths dashed and new paths solid. Adapters provide this view, optional on the CLI via `--debug-layer`. A missing free User layer cannot block copper processing. The engine is independent of pcbnew.

### G2 — removed integration experiment

Temporary track widening only validated data exchange, obstacles, and return
to KiCad. Its algorithm and special clearance reconstruction were removed and
must not be used as a gloss foundation.

### G3 — ordinary-chain reduction

Reduce length net by net, with fixed vias, by walking simple chains. Any inner
segment may slide parallel to itself while both endpoints follow the supporting
lines of its adjacent segments. The rule is defined by relations among the three
segments and never distinguishes a horizontal, vertical, or diagonal direction.
The outer segments may be parallel, including opposite traversal directions;
the slide remains an available geometric transformation even when shortening
policy assigns it no gain.

The no-reversal conditions of all three segments bound the slide interval,
which is then sampled at the KRT grid step. Rotating or reflecting the geometry
must produce the corresponding transformed candidates, modulo grid
quantization. At the first obstacle confirmed by exact KRT checking, search
returns to the last interval and refines it. The selected candidate is compared
with the existing chain, checked by KRT, and connectivity-checked before
application. Geometry does not decide whether a slide is useful: shortening,
or a future transformation belongs to the calling policy.

The historical octolinear reconstruction between two fixed points (segments in
three successive directions) is a chamfer family, not the definition of segment
sliding.

### G3.1 — local mobile vias

Allow vias meeting the four mobility conditions and optimize their two
incident legs without changing their attributes.

### G3.2 — pad terminations

Optimize the terminal chain to the pad's fixed native point. KRT checks handle
same-net pad status directly; no manual carving around the pad is added.

### G3.3 — sliding T junctions and nodes

Identify a collinear rail, preserve it, and search its grid positions for the
best branch connection. The connection may meet the rail at 90 degrees. The
default `enable_noncollinear_t_rails` option also tries each segment of a T
without a collinear rail as the mobile branch and atomically removes any
parasitic 90-degree bend left at the old node.

### G3.4 — vias and complete chains

Reuse G3.1 while extending evaluation to both complete portions articulated by
the mobile via. The KRT Rust grid first rejects clearly blocked connections.
Survivors still undergo KRT exact geometry checking; the grid filter is never
sufficient certification.

### G3.5 — complete coordination

Run G3 followed by configuration-enabled G3.1 through G3.4 under one budget.
Then complete the lexicographic segment-count objective: rerun G3 in
"equal length, fewer segments" mode with KRT canonical connectors only, and use
KRT `merge_collinear_segments()` to merge strict alignments without moving
copper.

A common final certification checks connectivity of all nets, octilinear
geometry, and that no segment created by a geometric transformation is shorter
than the real grid step. A visible improvement can justify a sub-grid saving.
A geometry-preserving KRT re-emission is not treated as new copper. On failure,
restore the exact KRT result.

G3.5 aggregates `GlossStats`, keeps the KRT smooth gain separate from the
dgloss gain, and produces one cumulative debug view without duplicated copper.

### G4 — additional passes

`passes.run_multinet_passes` alternates net order within the selected scope. Stop on the shared deadline, pass limit, no transformation or marginal gain. Without geometric improvement, by default a gain at most 10% of the preceding positive gain stops repetition. This is a stopping criterion, not a physical distance.

### G5 and native checks

G5 verifies proposed copper, contacts, electrical partitions and via attributes. Sweeps include intermediate crossings. `recovery.py` keeps endpoint-connected changes together, including old and new via positions. Internal errors must not be mistaken for recoverable geometric rejection.

`final_drc.py` compares input and candidate through KiCad. `drc_groups.py` schedules trials using physical findings. `finish_subset.py` starts with the immutable proposal. Exact mode rejects trials that would force G5 to withdraw other nets. Each detached variant has a separate directory. Only external checks run concurrently. An accepted extension replaces the last certified state together with its own report. Optional finishing retains the previous result if its candidate fails.

## Modules and responsibilities

| Module | Responsibility |
|---|---|
| `pipeline.py` | G0 entry, G3.5 core, G5 certification, rollback |
| `branches.py` | One-time elementary-branch resolution from seeds |
| `context.py` | KRT grid-context reconstruction |
| `krt_clearance.py` | Thin adapter to KRT checks |
| `algorithm.py` | G3 ordinary chains |
| `via_mobile.py` | G3.1 and G3.4 |
| `pad_terminals.py` | G3.2 |
| `sliding_nodes.py` | G3.3 |
| `config.py` | dgloss-owned options |
| `stats.py` | Structured statistics and log lines |
| `passes.py` | G4 deterministic multinet repetition of G3.5 |
| `gloss.py` | Standalone KRT-compatible CLI selection and output |
| `kicad_krt_gloss/board_adapter.py` | `pcbnew` adapter between the live PCB and KRT types |
| `kicad_krt_gloss/gloss_visualization.py` | User layer and final before/after rendering |

## Validation and traceability

Each stage produces testable output and then a matching commit and tag.
Historical reports live in `docs/reports/`. Targeted tests cover
transformations, invariants, disabled options, the budget, and the absence of a
second smooth in the post-smooth entry point.
