"""Install KRT's rule channels consistently for both Gloss entry points."""

from dgloss.krt_api import install_layer_clearances, install_track_clearances


def via_below_board_minimum(config, via):
    """Keep non-compliant through vias at their original DRC witness."""
    rules = getattr(getattr(config, "rules", None), "board_min", None)
    if not rules or getattr(via, "via_type", "through") != "through":
        return False
    from .finish_geometry import NM
    diameter, drill = round(via.size * NM), round(via.drill * NM)

    def minimum(name):
        return round((rules.get(name) or 0.) * NM)

    return (diameter < minimum("min_via_diameter")
            or drill < minimum("min_through_hole_diameter")
            or diameter - drill < 2 * minimum("min_via_annular_width"))


def install_gloss_rules(config, pcb_data, net_ids, *, source_path=None,
                        rules=None):
    """Keep KRT's legacy geometry channels and its resolver on the same board.

    The layer installer also attaches the file-backed DesignRules table.
    For the GUI, replace that table with live settings, retaining its fab
    floors. Never let loading the legacy channels overwrite the live table.
    """
    path = source_path or getattr(pcb_data, "source_path", "") or ""
    install_layer_clearances(config, None, path, pcb_data)
    install_track_clearances(config, None, path, pcb_data,
                             routed_net_ids=net_ids)
    if rules is not None:
        rules.fab_floor = dict(getattr(config.rules, "fab_floor", None) or {})
        config.rules = rules
    return config.rules
