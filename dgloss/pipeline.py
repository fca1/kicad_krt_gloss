"""Public KRT integration points for the final gloss."""

from .finish_engine import run_final_gloss, run_post_smooth_gloss
from .outcome_geometry import _route_signature
from .certification import _g5_grade
from . import certification
from .krt_api import merge_collinear_segments


def _grade(pcb_data, net_id):
    # Local and pass-level validation must use the same electrical model.
    from .board_views import board_views
    from .topology import reference_connectivity
    views = board_views(pcb_data)
    return reference_connectivity(pcb_data, net_id, views.segments(net_id),
                                  views.vias(net_id))


def _merge_collinear_in_scope(results, context, net_ids):
    """KRT proposes; exact support and electrical checks authorize publication."""
    from .krt_merge import merge_in_scope
    return merge_in_scope(results, context, net_ids, merge_collinear_segments)


def _validate_final(context, before_grades, before_length, changes):
    return certification._validate_final(context, before_grades, before_length,
                                       changes, grade=_grade)

def _certify_g5_copper(context, before_grades, changes):
    return certification._certify_g5_copper(context, before_grades, changes,
                                          grade=_g5_grade)


def _run_optimization_pass(results, context, selected, net_ids, deadline, *,
                           emit_log, skip_smoothed_canonical=False):
    from .optimization import PassOperations, run_optimization_pass
    from .algorithm import shorten_routes
    from .pad_terminals import optimize_pad_terminals
    from .sliding_nodes import slide_t_nodes
    from .via_mobile import move_mobile_vias, refine_mobile_vias
    operations = PassOperations(shorten_routes, move_mobile_vias,
        optimize_pad_terminals, slide_t_nodes, refine_mobile_vias,
        _merge_collinear_in_scope, _grade, _validate_final)
    return run_optimization_pass(results, context, selected, net_ids, deadline,
        operations=operations, emit_log=emit_log,
        skip_smoothed_canonical=skip_smoothed_canonical)
