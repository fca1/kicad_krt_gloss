# Gloss

## Improve routing geometry

A routed track joins fixed points such as pads, vias, and junctions. It must
remain connected and respect required clearance from nearby copper.

| Action | Goal | Possible effect on length |
|---|---|---|
| Gloss | Improve routing geometry existing routing | Can reduce detours or extend a lead for better placement |

Gloss does not freely redraw a connection. It works on existing routed copper
and only in an allowed scope. Fixed items and protected areas are anchors or
obstacles and are never moved. Every change preserves connectivity, widths,
layers, required clearances, allowed routing directions, and obstacle avoidance.

## The admissible corridor

The admissible corridor is the set of positions an item can reach through a
continuous safe movement. Free start and end positions are not sufficient:
every intermediate position must also be valid. A track, via, or junction cannot
jump to the other side of an obstacle.

![A safe continuous route avoids obstacles, unlike the crossed-out direct route.](../../docs/assets/admissible-corridor.png)

## Gloss

Gloss evaluates bends, jogs, pad entries and spacing. It treats rotated and
mirrored routes alike. A shorter route alone cannot justify a worse geometric
assessment. See the [decision rules](gloss_rules.md).

![A detour is replaced by a direct connection.](../../docs/assets/gloss-before-after.png)

Gloss can remove local detours, merge aligned segments, shorten a track
approach, or locally move a via or junction when that mobility is allowed. A
gain too small to distinguish from the grid is rejected.

## Result

**Center and spread tracks** may lengthen a track to balance space on its own layer. A front track between front pads can be centered. Front SMD pads cannot guide a back track that appears between them. Anchors still apply.

Gloss tries to retain independent edits if KiCad rejects part of the proposal. The log distinguishes modified, partial and excluded nets. Unchanged copper does not imply a globally optimal route.

The busy cursor indicates synchronous work. Checks can continue after the multi-net progress window closes. Wait for the Gloss button to return. See the [user guide](gloss_dsheet.md).
