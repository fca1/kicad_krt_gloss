# Track Gloss — user and integration guide

This guide explains how to use and observe Track Gloss. Requirements are in
[`gloss_rules.md`](gloss_rules.md); implementation is described in
[`gloss_work.md`](gloss_work.md).

## Component status

- Development branch: `codex/V3.4.4`
- Plugin version `5.9.3`
- Integrated stage: G5 + DRC KiCad 10
- Plugin scope: elementary branches seeded by selected straight tracks; other
  selected objects choose complete nets; an empty dialog selection means no
  checked nets and disabled actions
- Trigger: Gloss the current routing state, with no implicit KRT smooth
- Default plugin budget: 20 seconds
- Dedicated CLI: `gloss.py`

## Command-line use

The CLI follows KRT conventions for net names and patterns, `--nets`,
`--component`, `--group`, `--group-by`, `--group-scope`, and `--list-groups`.
Without a selection it processes all routed nets. CLI selections always mean
complete nets.
Never expose an EB option in the CLI: this choice belongs to the dialog.
The CLI runs Gloss and does not expose the
dialog's G4 threshold. `--stay-in-corridor` is available in public help.

```text
python gloss.py input.kicad_pcb output.kicad_pcb --nets "/Cpu/*"
python gloss.py input.kicad_pcb --component U1 --preview
python gloss.py input.kicad_pcb --json-out gloss-summary.json
```

Omitted parameters are resolved through KRT from the project's Default class,
per-net classes, and `.kicad_dru` rules. The standalone grid step remains KRT's
`0.1 mm` unless `--grid-step` is explicit. Output includes a human-readable
summary, `JSON_SUMMARY`, `JSON_SUMMARY_MIN`, and optionally a full JSON file.

## Plugin use

The standalone plugin applies Track Gloss to the current routing state; it
does not run `smooth_octolinear_chains()`. General and Gloss group these visible
options:

| Option | Effect |
|---|---|
| `Use elementary branches` | Selected segments designate their BEs; unchecked, they designate their complete nets |
| `KRT grid step (mm)` | Sets KRT resolution and the cost of a bend in path search |
| `Time budget` | 10–240 second optimization budget, in 10-second increments |
| `Center and spread tracks` | Center during each cycle and once at the end, off by default. Balanced gaps can require longer leads. |
| `Intra-component only` | When centering, require two pads on the same footprint. Clear to allow other nearby copper boundaries. |
| `Protect differential pairs` | Preserves detected pairs when checked, on by default |
| `Movable vias` | Allows movement of eligible mobile vias |
| `Stay in corridor` | Enforces the admissible corridor for Gloss |
| `G4 — Repeat Gloss until stable` | Enables additional G4 passes |
| `G4 convergence (%)` | Relative threshold from 0 to 40% (0 disables the small-gain cutoff) |

G3.2, G3.3 with its non-collinear variant, G3.4 and G5 are not public choices
and remain enabled. Corridor is exposed in Gloss and public CLI help.

General contains the net list and component filters. With EB enabled, Add unions imported KiCad branches,
Replace replaces remembered scope, and Clear unchecks all nets. Partial scope
shows `n EB`; whole-net scope is blank. Without remembered branches the net is
whole. Complete coverage becomes whole-net scope; stale references require
reimporting. Clicking previews remembered scope; checking defines action scope.
The action runs Gloss with the selected options.

A selected straight track is a seed. G0 finds its maximal elementary branch
and every stage remains within it. Several tracks may identify several branches
on several nets. When at least one straight track is selected, only those seeds
define BE scope. A selected pad, via, footprint, or zone without a straight
track retains complete-net behavior.

The dialog opens when zero or several nets are selected. With exactly one net,
processing starts immediately with the remembered settings; initial settings
use BEs. A read-only label shows the checked-net count, zero without a
selection. These are plugin-only choices: the CLI always selects complete nets.

The shared deadline (20 s by default) includes preparation, cycles,
intermediate centering, finishing and DRC. Only final centering and its checks
may continue past it. The threshold compares successive length savings only without geometric progress.
The last validated improvement is kept when the threshold stops the loop.

## Python library use

To reproduce plugin behavior:

```python
from dgloss import GlossConfig, run_final_gloss

options = GlossConfig(
    enable_g3_1=True,
    enable_g3_2=True,
    enable_g3_3=True,
    enable_g3_4=True,
    budget_seconds=20.0,
    enable_noncollinear_t_rails=True,
    enable_multipasses=True,
    g4_min_gain_percent=10,
    center_tracks=False,
)
outcome = run_final_gloss(
    results, pcb_data, krt_config, options,
    seed_segments=selected_final_krt_segments,
)
```

For a caller already holding final KRT smooth output:

```python
from dgloss import run_post_smooth_gloss

outcome = run_post_smooth_gloss(
    results, pcb_data, krt_config, gloss_config=options,
    net_ids=selected_net_ids, krt_smooth_complete=True,
    seed_segments=selected_final_krt_segments,
)
```

`seed_segments` is optional. Without it, `net_ids` means complete nets. With
it, objects must be the `Segment` instances present in final `pcb_data`; their
identity strictly limits changes without copying copper.

Both entry points use the same search without implicit smoothing. The compatibility argument `krt_smooth_complete` does not suppress any search family. KRT protections, explicit exclusions and unsupported arcs remain obstacles. Recovery reconstructs each trial.

## Configuration

`GlossConfig` is independent of `GridRouteConfig`; KRT does not depend on its
options.

| Field | Default | Meaning |
|---|---:|---|
| `center_tracks` | `False` | Optional same-layer centering |
| `g4_min_gain_percent` | `10` | Relative convergence threshold |
| `enable_g3_1` | `True` | Enable G3.1 |
| `enable_g3_2` | `True` | Enable G3.2 |
| `enable_g3_3` | `True` | Enable G3.3 |
| `enable_g3_4` | `True` | Enable G3.4 |
| `budget_seconds` | `20.0` | Global post-smooth budget |
| `enable_noncollinear_t_rails` | `True` | Enable non-collinear G3.3 variant |
| `enable_multipasses` | `True` | Enable G4 convergence passes over G3.5 |

## Machine-readable result

`GlossOutcome` provides:

- `input_strip_segments` and `input_strip_vias`, to remove from KRT output;
- `changes`, structured old/new objects;
- `stats`, structured data for tests, reports, and CLI output.

The global summary includes processed and improved nets, before/after lengths,
segment and via changes, separate dgloss and KRT gains, elapsed time, budget
state, and connectivity regressions. `nets_excluded`, `excluded_net_ids`, and
`exclusion_reasons` describe G0 exclusions. `branch_scoped`,
`elementary_branches`, and the G0 log describe active BE scope.

Final segment reduction also exposes `equal_length_segment_reduction`,
`segments_merged`, `merge_joints`, `equal_length_algorithm_ms`, and
`merge_algorithm_ms`. G5 exposes `g5_valid`, `g5_segments_certified`,
`g5_segments_geometry_preserved`, `g5_vias_certified`, and `g5_algorithm_ms`.

The log prints one short line per stage and a global line:

```text
Track Gloss G3.5: 120 nets processed, 8 improved, -12.3400 mm, 8500.0 ms
```

## KiCad visualization

Visualization never affects algorithmic decisions and is entirely in the
plugin adapter; dgloss has no `pcbnew` dependency. It shows changed copper:
old tracks dashed, new tracks solid, and old/new positions of moved vias.

From G4 onward one layer shows the final delta. The plugin reuses a layer named
`TrackGloss Changes`; otherwise it selects the first free `User.N` layer. It
never takes a renamed or foreign-owned layer. `add_layer_user()` enables and
shows the selected layer. User layers are non-copper and are absent from Gerber
output unless explicitly added to a plot job.

The CLI creates no visualization by default. `--debug-layer auto` applies the
same selection rule; `--debug-layer User.N` requests a specific free layer from
User.1 to User.9. If none is available, only visualization is skipped.

## Feedback and rejection

The active KiCad profile stores settings in `kicad_krt_gloss.json`. A busy cursor covers preparation, single-net search, DRC, finishing and application. The multi-net progress window keeps Pause and Cancel interactive. Wait until the Gloss button returns.

A local rejection can trigger subset recovery. The combined result must preserve connectivity and pass full DRC without new or worsened findings. Otherwise no copper is applied. Inspect the board before saving if an error occurred during native application.
