"""Standalone KiCad ActionPlugin orchestrating KRT followed by dgloss."""

from contextlib import redirect_stdout
from dataclasses import replace
from time import perf_counter
import io
import json
import os
import traceback
from pathlib import Path

if os.environ.get('KRG_IPC') == '1':
    pcbnew = None
else:
    import pcbnew
import wx

from . import preferences
from .version import __version__
from .kicad_bridge import KiCadBoardBridge
from .runtime import configure_krt_runtime, ensure_krt_dependencies
from .settings_dialog import DEFAULTS, GlossSettingsDialog


PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
KICAD = KiCadBoardBridge()


def _summary(nets, scope, stats, changed, rejected):
    """Report only the copper actually accepted by KiCad."""
    count = len(scope)
    label = nets[scope[0]].name if count == 1 else f"{count} nets"
    if changed:
        centered = changed.intersection(stats.get("centered_nets", ()))
        lines = [f"Gloss · {label} · Modifiés {len(changed)} · Centrés {len(centered)}"]
        length = stats["after_mm"] - stats["before_mm"]
        change = f"{length:+.4f} mm" if round(length, 4) else "Longueur inchangée"
        duration = stats.get("native_drc_ms", 0) / 1000
        lines.append(f"{change} · DRC validé en {duration:.1f} s".replace(".", ","))
    else:
        lines = [f"Gloss · {label} · Cuivre inchangé"]
    if "global_stop" in stats:
        reason = {"budget": "temps écoulé", "stable": "stable", "cycle": "oscillation",
                  "no_gain": "qualité non améliorée", "marginal_gain": "seuil atteint",
                  "disabled": "passe unique", "validation": "contrôle interrompu"}
        lines.append((f"Cycles validés {stats['global_cycles']} · {reason[stats['global_stop']]} "
                      f"· {stats['global_seconds']:.2f} s "
                      f"· centrage final {stats['center_seconds']:.2f} s").replace(".", ","))
        if stats.get("final_centered"):
            lines.append(f"Effet du centrage final {stats['center_delta_mm']:+.4f} mm".replace(".", ","))
        if "final_center_error" in stats:
            lines.append("Centrage final écarté après contrôle. " + stats["final_center_error"])
    for net, layers in stats.get("native_drc_partial_layers", {}).items():
        lines.append(f"{nets[net].name} modifié sur {', '.join(layers)} uniquement.")
    partial = changed.intersection(stats.get("partial_nets", ()))
    if partial:
        lines.append("Modifications partielles — " + ", ".join(sorted(nets[n].name for n in partial)))
    if rejected:
        lines.append("Écartés après contrôle — " + ", ".join(sorted(nets[n].name for n in rejected)))
    return lines


class KiCadKrtGlossPlugin(pcbnew.ActionPlugin if pcbnew is not None else object):
    _settings = dict(DEFAULTS)
    _last_log = ""
    _settings_dialog = None

    _preferences_path = None

    def _remember_settings(self, values):
        self.__class__._settings = dict(values)
        if self._preferences_path is not None:
            try:
                preferences.save(self._preferences_path, values, DEFAULTS)
            except OSError as exc:
                wx.LogWarning(f"Gloss settings saved for this session only. {exc}")

    def defaults(self):
        if pcbnew is not None:
            profile = KICAD.profile_path()
            if profile:
                self._preferences_path = Path(profile) / "kicad_krt_gloss.json"
                self.__class__._settings = preferences.load(self._preferences_path, DEFAULTS)
        self.name = f"KiCad KRT Gloss V{__version__}"
        self.category = "Routing"
        self.description = f"V{__version__} - Pareto track simplification and SMD finishing"
        self.show_toolbar_button = True
        self.icon_file_name = os.path.join(PLUGIN_DIR, "icon_24.png")
        dark = os.path.join(PLUGIN_DIR, "icon_24_dark.png")
        if os.path.exists(dark):
            self.dark_icon_file_name = dark

    def _dispatch_gloss(self, callback, append_log):
        """Re-enter KiCad synchronously so its before/after snapshots bracket the edit."""
        if pcbnew is None or getattr(self, "_inside_toolbar", False):
            return callback(KICAD.active_board())

        def commands(menu):
            for item in menu.GetMenuItems():
                child = item.GetSubMenu()
                if child is not None:
                    yield from commands(child)
                elif item.GetItemLabelText() == self.name and item.IsEnabled():
                    yield item.GetId()

        # Use the registered command, never a hard-coded ID or a direct Run().
        matches = []
        for frame in wx.GetTopLevelWindows():
            bar = getattr(frame, "GetMenuBar", lambda: None)()
            if bar:
                for index in range(bar.GetMenuCount()):
                    matches.extend((frame, key) for key in commands(bar.GetMenu(index)))
        if len(matches) != 1 or getattr(self, "_pending_gloss", None) is not None:
            append_log("Commande KiCad Gloss introuvable ou ambiguë. Cuivre inchangé.\n")
            return False
        frame, key = matches[0]
        result = []
        self._pending_gloss = lambda active: result.append(callback(active))
        try:
            frame.ProcessCommand(key)
        finally:
            self._pending_gloss = None
        if not result:
            append_log("KiCad n’a pas exécuté la commande Gloss. Vérifier la carte.\n")
            return False
        return result[0]

    def Run(self):
        board = KICAD.active_board()
        if board is None:
            wx.MessageBox("No PCB board is open.", "KiCad KRT Gloss",
                          wx.OK | wx.ICON_WARNING)
            return
        pending = getattr(self, "_pending_gloss", None)
        if pending is not None:
            self._pending_gloss = None
            pending(board)
            return
        net_ids = KICAD.selected_net_ids(board)
        active_dialog = getattr(self, "_settings_dialog", None)
        if active_dialog is not None:
            try:
                visible = active_dialog.IsShown()
            except RuntimeError:  # wx already destroyed the window
                visible = False
            if visible:
                active_dialog.Raise()
                if net_ids and not active_dialog.gloss_running:
                    self._inside_toolbar = True
                    try:
                        active_dialog.run_native_selection(board, net_ids)
                    finally:
                        self._inside_toolbar = False
                return
            self._settings_dialog = None
        parent = wx.GetTopLevelWindows()[0] if wx.GetTopLevelWindows() else None
        values = dict(self.__class__._settings)
        if len(net_ids) != 1:
            prepared = self._prepare_selection(board, parent)
            if prepared is None:
                return
            scope_nets = self._modifiable_net_rows(board, prepared[0])
            preselected_names = {
                prepared[0].nets[net_id].name for net_id in net_ids
                if net_id in prepared[0].nets}

            def run_from_dialog(new_values, selected_names, append_log):
                return self._dispatch_gloss(
                    lambda active: apply_checked(active, new_values, selected_names, append_log),
                    append_log)

            def apply_checked(active, new_values, selected_names, append_log):
                if active is not board and getattr(active, "this", None) != getattr(board, "this", board):
                    append_log("Carte modifiée. Rouvrir Gloss.\n")
                    return False
                started_at = perf_counter()
                self._remember_settings(new_values)
                ready, checked_ids = self._prepare_checked_nets(
                    board, dialog, selected_names)
                if ready is None:
                    return False
                return self._run_gloss(
                    board, dialog, new_values, checked_ids, append_log=append_log,
                    prepared=ready, started_at=started_at, show_progress=False)


            def import_scope_selection():
                return KICAD.selected_net_names(board)

            highlight_names = KICAD.net_highlighter(board)

            # Keep this window top-level; the explicit editor close binding
            # below closes it with the PCB. This does not suppress KiCad's
            # unconditional dirty marking after RunActionPlugin returns.
            dialog = GlossSettingsDialog(
                None, values, len(net_ids), on_gloss=run_from_dialog,
                pcb_data=prepared[0],
                scope_nets=scope_nets,
                preselected_scope_nets=preselected_names,
                initial_log=self.__class__._last_log,
                on_import_scope=import_scope_selection,
                on_net_selection_changed=highlight_names)

            def close_dialog_with_parent(event):
                """Do not leave a modeless plugin window after the PCB editor."""
                if self._settings_dialog is dialog:
                    dialog.Close()
                event.Skip()

            def on_dialog_close(event):
                self._remember_settings(dialog.values())
                self.__class__._last_log = dialog.log_value()
                self._settings_dialog = None
                highlight_names(())
                if parent is not None:
                    parent.Unbind(wx.EVT_CLOSE, handler=close_dialog_with_parent)
                event.Skip()

            dialog.Bind(wx.EVT_CLOSE, on_dialog_close)
            if parent is not None:
                parent.Bind(wx.EVT_CLOSE, close_dialog_with_parent)
            self._settings_dialog = dialog
            dialog.Show()
            return

        self._run_gloss(board, parent, values, net_ids, show_progress=False)

    def _prepare_checked_nets(self, board, parent, names):
        """Resolve both dialog actions against the same fresh, explicit scope."""
        if not names:
            return None, []
        prepared = self._prepare_selection(board, parent)
        if prepared is None:
            return None, []
        data, seeds = prepared
        chosen = {code for name, code in self._modifiable_net_rows(board, data)
                  if name in names}
        if not chosen:
            return None, []
        # Native tracks designate branches only on their own checked nets.
        # A checked net without native seeds designates its complete copper.
        seeds = [seed for seed in seeds if seed.net_id in chosen]
        seeded = {seed.net_id for seed in seeds}
        seeds.extend(segment for segment in data.segments
                     if segment.net_id in chosen - seeded
                     and not getattr(segment, "graphic", False))
        return (data, seeds), sorted(chosen)

    @staticmethod
    def _modifiable_net_rows(board, pcb_data):
        """Keep pairs selectable when the option changes in the open dialog."""
        from dgloss.context import resolve_gloss_scope

        active, _excluded, _reasons = resolve_gloss_scope(
            pcb_data, protect_diff_pairs=False,
            excluded_net_ids=getattr(pcb_data, "gloss_unsafe_arc_nets",
                                     KICAD.native_arc_net_ids(board)))
        return [(pcb_data.nets[net_id].name, net_id) for net_id in active
                if net_id in pcb_data.nets and pcb_data.nets[net_id].name]

    @staticmethod
    def _prepare_selection(board, parent):
        """Prepare PCB data and selection seeds once for the dialog run."""
        configure_krt_runtime()
        if not ensure_krt_dependencies(parent):
            return None
        wx.BeginBusyCursor()
        try:
            pcb_data = KICAD.build_pcb_data(board)
            seed_segments = KICAD.selected_seed_segments(board, pcb_data)
            return pcb_data, seed_segments
        except Exception:
            wx.MessageBox(
                "Track Gloss could not inspect the current selection.\n\n" +
                traceback.format_exc(),
                "KiCad KRT Gloss — Error", wx.OK | wx.ICON_ERROR)
            return None
        finally:
            wx.EndBusyCursor()

    def _run_gloss(self, board, parent, values, net_ids, *, append_log=None,
                   prepared=None, started_at=None, show_progress=False):
        """Run once and retain the same concise statistics shown by KRT."""
        if started_at is None:
            started_at = perf_counter()
        deadline = started_at + values["budget_seconds"]
        captured = io.StringIO()
        busy_cursor_started = False
        dialog_phase = getattr(parent, "set_gloss_phase", None)

        def phase(label):
            nonlocal busy_cursor_started
            if dialog_phase is not None:
                dialog_phase(label)
            elif label and not busy_cursor_started:
                wx.BeginBusyCursor()
                busy_cursor_started = True
            elif not label and busy_cursor_started:
                wx.EndBusyCursor()
                busy_cursor_started = False

        summary = []

        try:
            # Keep the legacy keyword for callers of the benchmarking tools.
            phase("Calcul en cours…")
            from .kicad_bridge import copper_identities
            with redirect_stdout(captured), copper_identities():
                print("\n=== Track Gloss run ===")
                print("Options: " + json.dumps(dict(DEFAULTS, **values),
                                               sort_keys=True, ensure_ascii=False))
                configure_krt_runtime()
                if not ensure_krt_dependencies(parent):
                    summary.append("Gloss annulé. Dépendances indisponibles.")
                    return False
                from dgloss import GlossConfig, run_final_gloss

                if prepared is None:
                    pcb_data = KICAD.build_pcb_data(board)
                    seed_segments = KICAD.selected_seed_segments(board, pcb_data)
                else:
                    pcb_data, seed_segments = prepared
                use_branches = bool(
                    values["selection_uses_elementary_branches"])
                if not use_branches:
                    seed_segments = []
                if seed_segments:
                    net_ids = sorted({segment.net_id
                                      for segment in seed_segments})
                    print(f"Track Gloss BE: {len(seed_segments)} segment "
                          f"seed(s) on {len(net_ids)} net(s)")
                logged_net_ids = sorted(net_ids or {
                    segment.net_id for segment in pcb_data.segments if segment.net_id})
                net_labels = ", ".join(repr(pcb_data.nets[n].name)
                                       for n in logged_net_ids if n in pcb_data.nets)
                print("Net labels: " + net_labels)
                config = KICAD.build_krt_config(
                    board, pcb_data, values["grid_step"], net_ids=net_ids)
                gloss_config = GlossConfig(
                    protect_diff_pairs=values.get("protect_diff_pairs", True),
                    center_tracks=values.get("center_tracks", False),
                    intra_component_only=values.get("intra_component_only", True),
                    repeat_until_stable=values.get("repeat_until_stable", True),
                    g4_min_gain_percent=int(values.get("g4_min_gain_percent", 10)),
                    stay_in_corridor=values.get("stay_in_corridor", False),
                    move_vias=values.get("move_vias",
                                         values.get("enable_g3_1", True)),
                    budget_seconds=values["budget_seconds"],
                )
                run_kwargs = {
                    "net_ids": net_ids,
                    "excluded_net_ids": getattr(pcb_data, "gloss_unsafe_arc_nets",
                                                KICAD.native_arc_net_ids(board)),
                    "seed_segments": seed_segments,
                }
                from copy import copy
                if (seed_segments and not gloss_config.stay_in_corridor
                        and gloss_config.budget_seconds > 0):
                    from dgloss.arc_search import reserve_selected_bends
                    reserve_selected_bends(
                        pcb_data, deadline=deadline,
                        protect_diff_pairs=gloss_config.protect_diff_pairs, **run_kwargs)
                gloss_config = replace(gloss_config, budget_seconds=max(
                    0., deadline - perf_counter()))
                # This synchronous operation never writes design rules. KRT
                # otherwise rereads the same project stamp for every zone.
                # Work on a private view, and reject any drift before apply.
                from .kicad_bridge import rule_snapshot
                pcb_data, verify_rules = rule_snapshot(pcb_data)
                pcb_data = copy(pcb_data)
                pcb_data._gloss_fill_history = {}
                initial_data = copy(pcb_data)
                results = []
                outcome = run_final_gloss(
                    results, pcb_data, config, gloss_config, wall_deadline=deadline, **run_kwargs)
                if (not outcome.stats.get("g5_valid", False)
                        and not outcome.stats.get("native_timeout")):
                    reason = outcome.stats.get("error", "G5")
                    summary.append(f"Gloss refusé, cuivre inchangé. {reason}")
                    self._unchanged(append_log, summary[-1], rejected=True)
                    return False
                from .convergence import complete
                try:
                    results, outcome = complete(
                        KICAD, board, initial_data, config, gloss_config,
                        results, outcome, run_kwargs, started_at, deadline, phase)
                except ValueError as exc:
                    summary.append(f"Gloss refusé, cuivre inchangé. {exc}")
                    self._unchanged(append_log, summary[-1], rejected=True)
                    return False
                print("Convergence", outcome.stats["global_history"], outcome.stats["global_stop"])
                stats = outcome.stats
                changed = KICAD.changed_nets(results, outcome)
                rejected = set(stats.get("g5_rejected_nets", ()))
                rejected.update(stats.get("native_drc_rejected_nets", ()))
                if not changed:
                    self._unchanged(append_log, "Cuivre inchangé.")
                else:
                    phase("Application du cuivre…")
                    verify_rules()
                    KICAD.apply_outcome(board, results, outcome)
                    KICAD.refresh()
                summary[:0] = _summary(initial_data.nets, logged_net_ids, stats,
                                       changed, rejected)
                if not changed:
                    return not rejected
            return True
        except Exception:
            phase(None)
            detail = traceback.format_exc()
            captured.write(detail)
            summary.append("Erreur Gloss. " + detail.strip().splitlines()[-1])
            wx.MessageBox(
                "Track Gloss failed; the board was left unchanged whenever "
                "native apply had not started.\n\n" + detail,
                "KiCad KRT Gloss — Error", wx.OK | wx.ICON_ERROR)
            return False
        finally:
            phase(None)
            self.__class__._last_debug = captured.getvalue()
            text = "\n".join(summary) + "\n"
            self.__class__._last_log = text
            if append_log is not None:
                append_log(text)

    @staticmethod
    def _unchanged(append_log, message, *, rejected=False):
        # The comparison belongs to the last applied copper edit. A rejected
        # or stable run must leave its drawing objects and UUIDs untouched.
        print(message)
        # A normal no-op on a single net must never require a click to continue.
        # Explicit electrical failures still need a warning outside the dialog.
        if rejected and append_log is None:
            wx.MessageBox(message, "KiCad KRT Gloss", wx.OK | wx.ICON_WARNING)
