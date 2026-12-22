# Track Gloss — reference specification

This document defines the functional rules and invariants. For an accessible
explanation of Gloss, see [`gloss_explain.md`](gloss_explain.md).

## Purpose

Track Gloss is a final treatment of an existing route. It improves route
geometry without autorouting and without changing the design beyond this final
treatment.

Geometry is the objective. Shorter routing can result from removing detours.
Keep mandatory electrical and geometric checks. Compare certified cycles by
sharp turns, then net improvements in bends, jogs, sub-grid segments, vias
and visible pad entries, then balance at comparable anchors. Use length to
break ties. During initial simplification, an improved SMD entry may use up to half the short pad dimension
per correction without adding bends. Centering may extend the leads.

After the cycles, final SMD alignment may exceed that limit and add bends
if it improves the visible entry on the affected chain and preserves all
other measurable entries. After final centering, join compatible collinear
tracks and check staircases for tangent arcs. Never merge arcs together.

An unreachable shorter destination in the corridor
does not prove that an intermediate reduction is impossible. Joints must be
examined as well as individual segment directions. Via, pad or junction changes
may expose another local reduction; affected nets are revisited before final
certification, independently of whether G4 is enabled.

## Definition

- A seed is a KRT segment explicitly designated as the starting point of a
  transformation.
- An elementary branch is the maximal unbranched path containing its seed. It
  ends at a pad, free end, or T/X junction. It continues through a width or
  layer change and through a via that is not itself a branch point.
- **MO3 — Fixed and protected elements.** A fixed, locked, or protected element
  keeps its position, geometry, and attributes. It may serve as an anchor or
  obstacle, but no gloss stage may move, replace, or modify it. Mobility is
  allowed only when a rule explicitly provides for it and all its conditions
  are met.

### Admissible corridor

An admissible corridor is the set of positions an electrical element can reach
from its initial geometry through a continuous deformation that respects
clearances, copper thickness, connectivity, fixed anchors, and the modifiable
scope at every instant.

**The element must neither cross an obstacle nor jump over it from one side to
the other**, even when both the initial and final geometries are valid. This
prohibition applies throughout the movement: a track, movable via, or movable
junction must respect it together with its incident segments.

Going around an obstacle is admissible only if an entirely permitted continuous
deformation exists. Checking the destination alone therefore does not establish
corridor compliance. The corridor is neither a fixed-width band around the track
nor a region defined by the grid: its boundaries follow from obstacles and
applicable constraints, for which KRT remains authoritative.

When a certificate tests only one particular deformation, failure means that
this deformation is not certified; it does not prove that no other admissible
deformation exists.

![A continuous admissible movement goes around obstacles; a direct route through them is rejected.](../../docs/assets/admissible-corridor.png)

## Rules carried over from 5.8.0 to 5.9.2

With movable vias enabled and corridor mode off, a single simple via may
be removed if a plated through pad on the same net terminates the chain
and takes over the layer transition. Preserve via pairs, protected items,
extra contacts and zone owners. Keep the replacement atomic. Require a
gain above one grid step or fewer segments at equal length. Low-value
retries may stop once a certified result exists. All checks still apply.

## General validation rules — 5.3.0

- Derive candidates from copper geometry, anchors, applicable clearances and native precision. Avoid connector-specific distances and preferred directions.
- Reduction, equal-length simplification, approved pad entry finishing and optional centering have separate goals. Improved spacing can justify extra length. Preserve widths, fixed anchors and via contacts.
- **Center and spread tracks** with **Intra-component only** requires two facing SMD or plated through-hole pads of the same footprint on the track layer. For N tracks crossing a common section, share spare clearance over N + 1 gaps. Tracks and vias cannot serve as outer boundaries in this mode. General centering also considers nearby copper on other nets. Apply the same rule when scoring results. Account for widths and required clearance. Equal rules give equal gaps for one track. Validate bundles together. Opposite-side SMD pads are not projected. The current algorithm shifts the middle of three connected segments and does not itself relocate an endpoint via.
- Check the entire via sweep, including intermediate crossings and slotted drills. Clear endpoints alone are insufficient.
- Preserve pad, via and zone connectivity, including copper outside the editable scope. Never create a DRC defect or worsen an existing one. Compare physical findings against the input. Equal totals alone prove nothing.
- Recover individual nets, layers or connected edits where possible. Keep moving vias with their incident tracks. Recheck the combined result with G5 and full KiCad DRC including zone refill. Separate certificates cannot authorize their union.
- Cycles, intermediate centering, finishing and checks share one deadline. Only final centering and its checks may exceed it. Time limits never relax validation. Cancellation or absence of a certified candidate before native application leaves copper unchanged. An internal error cannot authorize publication.

## Exclusion

Before any transformation, the following nets are excluded in full from the
modifiable scope:

1. length- or timing-constrained groups;
2. detected differential pairs when **Protect differential pairs** is enabled;
3. impedance-constrained nets;
4. nets containing locked copper, whether track or via;
5. nets with arcs that cannot be represented safely. Supported arcs remain anchors during straight-track search.

These exclusions remain obstacles for other nets. Explicit selection does not
override their protection.

## Scope

- The gloss processes complete nets or designated elementary branches.
- Outside the scope, the remainder of the net is preserved and participates in
  the same topology and obstacle checks as copper from other nets.
- A connection is considered from fixed pad to fixed pad and remains continuous
  through its vias.
- Only copper belonging to the connection under examination may be changed;
  every other copper item remains an obstacle.
- A width change alone does not terminate or split a connection.
- A track receives no implicit protection from its apparent purpose.

## Fixed points and topology

### Pads

The native pad landing point, usually its center, is fixed. A track may not
arbitrarily choose another point on the pad edge. The final pad connection
remains octilinear.

### Vias

A fixed via is an articulation crossed by the connection, not a termination. A
via may be mobile only when all four conditions below hold:

1. exactly two segments of the same net are incident to it;
2. those segments belong to two different copper layers;
3. both sides belong entirely to the modifiable scope;
4. no native constraint fixes its position.

When a via is mobile, its diameter, drill, type, net, and layer span remain
unchanged. Its initial position remains a valid fallback solution.

![Moving a via is useful only when it shortens the two track legs leading to it.](../../docs/assets/mobile-via-reduces-length.png)

### T junctions and nodes

In a T made of two collinear segments forming a rail and one branch, the branch
connection may move along the rail without moving the rail itself. The branch
may be perpendicular to the rail: this 90-degree angle is allowed and may be
the minimum-length solution. It must not be confused with a parasitic
90-degree bend at the other end of the branch.

An optional variant may handle a T without a collinear pair: each of the three
segments is considered in turn as the branch, with the other two as possible
rails. After the move, any parasitic 90-degree bend left at the old node is
simplified according to the general gloss rules. When this variant is disabled,
a node without a collinear pair remains fixed. Fixed pads and vias take
precedence over junction mobility.
