# KiCad KRGloss

KiCad KRGloss improves the geometry of one or more already routed tracks, most
often after autorouting or manual routing. It is built on KiCad Routing Tools
by DrAndyHaas, which provides obstacle, clearance and connectivity checks.

![KiCad PCB Editor: the TrackGloss Changes overlay on User.1 shows the former dotted detour and the final shortened track.](docs/assets/kicad-user1-reductions.png)

This KiCad capture uses a medium board and runs Gloss only on the small
`D10~` track set. In the **Appearance** panel, the active copper layers and
**TrackGloss Changes** on `User.1` are visible together: the solid red routing
is the result, while the dotted overlay preserves the former path for review.

## KiCad 10 installation and use

**KiCad KRT Gloss 5.9.3** targets PCB Editor 10.0.x with KRT 0.24.19.
This patch includes the missing KRT module required to open the net selection
dialog on all platforms. It retains the 5.9.2 routing engine (candidate E).
In the original benchmark on `test_rules2`, across ten boards
in two modes, cumulative runtime fell by 7.85% from 5.9.1. Fifteen runs were
faster. DRC and connectivity matched in all 20 runs. Copper differed on
Pocat Comms and Ember HE in general mode. In intra-component mode on Pocat Comms,
three existing clearance violations remained that 5.9.0 cleared.
Review the DRC before saving. Check the installed version in the action title.
Windows and Linux x86-64 packages include the optional Rust geometry
accelerator. It loads automatically and falls back to Python if unavailable.
KRT and the final KiCad checks remain required. Windows tests use KiCad 10.0.8. This release uses the native ActionPlugin.
The local installation uses the historical `kicad_krt_gloss_v33` directory
and matching private import names. Keep the staged package and its imports
together. Avoid duplicate installations. Save open work and restart PCB
Editor after an update. Check the version in the action or dialog title.

With a single net selected, the toolbar runs Gloss immediately using saved
preferences. To edit settings first, open Gloss with no selection. During
calculation the busy cursor and button indicate the current phase. The dialog
runs edits through KiCad’s native action for Undo. An unchanged or rejected
run keeps the last comparison on the User layer.

**Center and spread tracks** balances one or more tracks. With **Intra-component only**
checked, two facing SMD or plated through-hole pads on the same footprint
and copper layer bound the channel. Uncheck it to allow nearby copper on
other nets to define the boundaries.
It shares the space remaining after widths and required clearances across
all gaps. Balancing the gaps may require longer leads. Recovery rechecks independent changes after local
rejections. All retained combinations must pass connectivity and full KiCad
DRC against the original board, including zone refill. The plugin does not
save the PCB automatically.

Final SMD alignment can add length and bends when it improves the visible
entry without degrading other entries. Gloss then joins collinear segments
and checks eligible staircases for tangent arcs. Existing arcs stay separate.

[Guide français](docs/V5.9.md) · [General rules](dgloss/doc_en/gloss_rules.md) ·
[5.3 validation and timings](docs/reports/V530_2026_12_14.md)

**Add / Replace** imports the selected routing into the dialog. **Clear** empties
the list. With **Use elementary branches** enabled, the dialog remembers the
branch containing each imported track. Checking a net without a remembered
branch selects its complete routing. The Log and About tabs, scope filter,
before/after overlay and selection highlighting remain available.

The engine fits octilinear paths between anchors and ranks them by reversals, sharp
turns, SMD entry alignment, bend count, clearance near adjacent pads and length. It tests straight and
diagonal combinations derived from endpoints and pad dimensions. If a whole
span is obstructed, it can examine subspans between existing bends. The search
uses a bounded family and may miss legal improvements.

**Movable vias** permits eligible two-layer joints to move. With the corridor
off, this test version can also remove a simple via feeding a plated
through-hole pad on the same net. The pad must be the actual endpoint.
Via pairs are preserved.
**Stay in corridor** requires a continuous-motion certificate.
**Repeat Gloss until stable** compares certified layouts. It checks sharp turns,
then changes in bends, jogs, short segments, vias and pad entries, then spacing
in comparable channels. Only when geometry ties does a small length saving
trigger the relative stopping threshold (1–40%, default 10%).
At 0%, small gains alone do not stop the search. The time limit still applies.
Grid step still bounds the shortest new segment. Intermediate centering, finishing
and KiCad DRC share one deadline. DRC uses temporary copies, project settings,
custom rules and zone refill. Only final centering and its checks may continue
after the deadline. KiCad then applies the accepted copper once.
The short log shows the outcome and DRC time. Diagnostic timings are separate.

For file-based use, `python gloss.py input.kicad_pcb output.kicad_pcb` writes
the certified result. `--preview` runs the geometric engine without publishing
a board. Use the plugin for unsaved routing in the editor.

[Historical V2 acceptance results](docs/reports/V2_KICAD10.md).

## Author and licence

**Frantz** is the author, project owner and maintainer. The project was
developed with assistance from **ChatGPT/Codex (OpenAI)**.

**DrAndyHaas** is the author and primary code provenance of
[KiCad Routing Tools (KRT)](https://github.com/drandyhaas/KiCadRoutingTools).
The Gloss sources retain their [MIT License](LICENSE). The IPC distribution
also includes KiCad protocol definitions under GPL-3.0-or-later and protobuf
definitions under their BSD license; see `IPC_PROTOCOL_NOTICE.txt` and the
included license texts. Detailed provenance is recorded in
[AUTHORS.md](docs/AUTHORS.md) and [NOTICE](NOTICE).
