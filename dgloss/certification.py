"""Pass and final KRT certificates, independent of scheduling."""

import math
from .krt_api import check_net_connectivity, calculate_route_length
from .topology import terminal_partition as _terminal_partition
from .zone_windows import grade_options
from .topology import _connectivity_worse
from .route_geometry import _octolinear_points


class CandidateRejected(RuntimeError):
    """Only a measured copper failure permits subset recovery."""


class CopperClearanceChange(CandidateRejected):
    def __init__(self, net_id):
        super().__init__(f"G5 final copper clearance regression on net {net_id}")
        self.net_id = net_id


class ConnectivityRegression(CandidateRejected):
    """Report the affected terminals without attributing the fault to their net."""

    def __init__(self, pcb, net_id, before, after):
        self.net_id = net_id
        self.before = before
        name = getattr(getattr(pcb, "nets", {}).get(net_id), "name", None) or net_id
        pads = getattr(pcb, "pads_by_net", {}).get(net_id, ())
        lost = []
        if before.get("graph") and after.get("graph"):
            previous = {item: group for group in _terminal_partition(before)
                        for item in group}
            for group in _terminal_partition(after):
                if len(group) != 1:
                    continue
                item = next(iter(group))
                kind, index = item
                if kind == "pad" and len(previous.get(item, ())) > 1 and 0 <= index < len(pads):
                    pad = pads[index]
                    lost.append(f"{pad.component_ref}.{pad.pad_number}")
        if lost:
            reason = "pastille isolée" if len(lost) == 1 else "pastilles isolées"
            reason += " " + ", ".join(sorted(lost))
        elif (after.get("num_components") or 1) > (before.get("num_components") or 1):
            reason = f"{before.get('num_components') or 1} → {after['num_components']} groupes"
        elif len(after.get("disconnected_pads") or []) > len(before.get("disconnected_pads") or []):
            reason = "davantage de pastilles déconnectées"
        elif before.get("connected") and not after.get("connected"):
            reason = "connexion perdue"
        else:
            reason = "connexions entre bornes modifiées"
        super().__init__(f"G3.5 · {name} · {reason}")


class TopologyChange(CandidateRejected):
    def __init__(self, net_id):
        super().__init__(f"G5 topology changed on net {net_id}")
        self.net_id = net_id


def _g5_grade(pcb_data, net_id):
    zones = [zone for zone in (getattr(pcb_data, "zones", None) or [])
             if zone.net_id == net_id]
    result = check_net_connectivity(
        net_id,
        [segment for segment in pcb_data.segments if segment.net_id == net_id],
        [via for via in pcb_data.vias if via.net_id == net_id],
        pcb_data.pads_by_net.get(net_id, []), zones, pcb_data=pcb_data,
        return_graph=True, **grade_options(pcb_data, zones))
    if zones:
        # Keep the immutable grade and bitmap. KRT may transfer only its
        # incremental workspace to the next view after validating the rules.
        from .zone_models import krt
        release = getattr(krt, "release_fill_models", None)
        if release is not None:
            release(pcb_data)
    return result


def _validate_final(context, before_grades, before_length, changes, *, grade):
    """G3.5 safety gate retained by each internal G4 net call."""
    after_length = calculate_route_length(context.pcb_data.segments)
    if after_length > before_length + 1e-9:
        raise CandidateRejected("G3.5 final length increased")
    for net_id, before in before_grades.items():
        after = grade(context.pcb_data, net_id)
        if _connectivity_worse(before, after):
            raise ConnectivityRegression(context.pcb_data, net_id, before, after)
    final_segment_ids = {id(segment)
                         for segment in context.pcb_data.segments}
    for entry in changes.segments:
        segment = entry.get("new")
        if segment is None or id(segment) not in final_segment_ids:
            continue
        if entry.get("geometry_preserving"):
            continue
        dx = abs(segment.end_x - segment.start_x)
        dy = abs(segment.end_y - segment.start_y)
        length = math.hypot(dx, dy)
        if not _octolinear_points((segment.start_x, segment.start_y),
                                  (segment.end_x, segment.end_y)):
            raise CandidateRejected("G3.5 produced non-octolinear copper")
        if length < context.coord.grid_step - 1e-9:
            raise CandidateRejected("G3.5 produced a micro-segment")
    return after_length


def _certify_g5_copper(context, before_grades, changes, *, grade):
    """Recheck final changed copper with KRT; no geometry is generated here."""
    from .tip_support import lost_support
    lost = lost_support(context.pcb_data, changes)
    if lost is not None:
        raise TopologyChange(lost)
    for net_id, before in before_grades.items():
        after = grade(context.pcb_data, net_id)
        if _terminal_partition(before) != _terminal_partition(after):
            raise TopologyChange(net_id)

    final_segment_ids = {id(segment) for segment in context.pcb_data.segments}
    final_via_ids = {id(via) for via in context.pcb_data.vias}
    segment_ids = set()
    via_ids = set()
    preserved_segments = 0

    for entry in changes.segments:
        segment = entry.get("new")
        if (segment is None or id(segment) not in final_segment_ids or
                id(segment) in segment_ids):
            continue
        segment_ids.add(id(segment))
        if entry.get("geometry_preserving"):
            preserved_segments += 1
            continue
        if not context.clearance_adapter.segment_clears(segment):
            raise CopperClearanceChange(segment.net_id)

    via_attributes = ("size", "drill", "layers", "net_id", "free", "locked",
                      "tenting_attrs")
    for entry in changes.vias:
        old, via = entry.get("old"), entry.get("new")
        if via is None:
            # Missing destinations are allowed only for explicit atomic reductions.
            from .via_reduction import _protected
            if (entry.get("stage") != "3B" or old is None
                    or "new" in entry or id(old) in final_via_ids or _protected(old)
                    or old.via_type != "through" or old.net_id not in before_grades):
                raise CandidateRejected("G5 unverified via removal")
            continue
        if (old is None or id(via) not in final_via_ids or
                id(via) in via_ids):
            continue
        via_ids.add(id(via))
        if any(getattr(old, name, None) != getattr(via, name, None)
               for name in via_attributes):
            raise CandidateRejected(
                f"G5 moved-via attributes changed on net {via.net_id}")
        if not context.clearance_adapter.via_clears(via, ignored_via=via):
            raise CopperClearanceChange(via.net_id)

    return {
        "segments_certified": len(segment_ids) - preserved_segments,
        "segments_geometry_preserved": preserved_segments,
        "vias_certified": len(via_ids),
    }
