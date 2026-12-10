# KiCad KRGloss

KiCad KRGloss reduces and simplifies one or more already routed tracks, most
often after autorouting or manual routing. It is built on KiCad Routing Tools
by DrAndyHaas, which provides obstacle, clearance and connectivity checks.

![KiCad PCB Editor: the TrackGloss Changes overlay on User.1 shows the former dotted detour and the final shortened track.](docs/assets/kicad-user1-reductions.png)

This KiCad capture uses a medium board and runs Gloss only on the small
`D10~` track set. In the **Appearance** panel, the active copper layers and
**TrackGloss Changes** on `User.1` are visible together: the solid red routing
is the result, while the dotted overlay preserves the former path for review.

## KiCad 10 installation and use

The V2 branch targets PCB Editor 10.0.x and KRT 0.24.2. The Windows acceptance
run uses KiCad 10.0.8. The plugin runs inside PCB Editor through its native
ActionPlugin interface. Copy the contents of the staged `plugins` directory
into a new `kicad_krt_gloss_v2` directory under the KiCad 10 user scripting
plugins directory. Reload action plugins and select **KiCad KRT Gloss V2**.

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

**Movable vias** permits eligible two-layer joints to move.
**Stay in corridor** requires a continuous-motion certificate.
**Repeat Gloss until stable** uses the configured pass count within the shared
search budget. Grid step still bounds the shortest new segment. KiCad's final
DRC runs on temporary copies with the project settings, custom rules and zone
refill. Validation and application time are additional to the search budget.
The log reports the engine and DRC times separately.

For file-based use, `python gloss.py input.kicad_pcb output.kicad_pcb` writes
the certified result. `--preview` runs the geometric engine without publishing
a board. Use the plugin for unsaved routing in the editor.

[KiCad 10 acceptance results and before/after comparison](docs/reports/V2_KICAD10.md).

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
