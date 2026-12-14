"""Standalone KiCad ActionPlugin orchestrating KRT followed by dgloss."""

from contextlib import redirect_stdout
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

    def Run(self):
        board = KICAD.active_board()
        if board is None:
            wx.MessageBox("No PCB board is open.", "KiCad KRT Gloss",
                          wx.OK | wx.ICON_WARNING)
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
                    active_dialog.run_native_selection(board, net_ids)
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
                self._remember_settings(new_values)
                ready, checked_ids = self._prepare_checked_nets(
                    board, dialog, selected_names)
                if ready is None:
                    return False
                return self._run_gloss(
                    board, dialog, new_values, checked_ids, append_log=append_log,
                    prepared=ready, show_progress=len(checked_ids) > 1)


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
        """Return only nets the shared Gloss scope considers mutable."""
        from dgloss.context import resolve_gloss_scope

        active, _excluded, _reasons = resolve_gloss_scope(
            pcb_data, excluded_net_ids=getattr(pcb_data, "gloss_unsafe_arc_nets",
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
                   prepared=None, show_progress=True):
        """Run once and retain the same concise statistics shown by KRT."""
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
            if not show_progress:
                phase("Calcul en cours…")
            else:
                phase("Préparation…")
            with redirect_stdout(captured):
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
                    center_tracks=values.get("center_tracks", False),
                    repeat_until_stable=values.get("repeat_until_stable", True),
                    g4_max_passes=int(values.get("g4_max_passes", 1)),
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
                reservation_seconds = 0.0
                if (seed_segments and not gloss_config.stay_in_corridor
                        and gloss_config.budget_seconds > 0):
                    from dgloss.arc_search import reserve_selected_bends
                    from time import perf_counter
                    from dataclasses import replace
                    started = perf_counter()
                    reserve_selected_bends(
                        pcb_data, deadline=started + gloss_config.budget_seconds, **run_kwargs)
                    reservation_seconds = perf_counter() - started
                    gloss_config = replace(gloss_config, budget_seconds=max(
                        0., gloss_config.budget_seconds - reservation_seconds))
                initial_data = copy(pcb_data)
                if show_progress:
                    from dgloss.execution import GlossSession
                    from .progress_dialog import GlossProgressDialog

                    session = GlossSession(
                        pcb_data, config, gloss_config, **run_kwargs)
                    progress = GlossProgressDialog(parent, session)
                    try:
                        # Pause and Cancel must keep a normal pointer.
                        phase(None)
                        session.start()
                        progress.ShowModal()
                    finally:
                        if not session.done.is_set():
                            session.control.cancel()
                        progress.Destroy()
                        phase("Finalisation…")
                    completed = session.result()
                    if completed is None:
                        summary.append("Gloss annulé. Cuivre inchangé.")
                        return False
                    results, outcome = completed
                else:
                    results = []
                    outcome = run_final_gloss(
                        results, pcb_data, config, gloss_config, **run_kwargs)
                if not outcome.stats.get("g5_valid", False):
                    reason = outcome.stats.get("error", "G5")
                    summary.append(f"Gloss refusé, cuivre inchangé. {reason}")
                    self._unchanged(board, append_log, summary[-1], rejected=True)
                    return False
                if KICAD.has_copper_delta(results, outcome):
                    try:
                        phase("Validation DRC en cours…")
                        KICAD.check_board(board, initial_data, config, results, outcome)
                    except ValueError as exc:
                        summary.append(f"Gloss refusé, cuivre inchangé. {exc}")
                        self._unchanged(board, append_log, summary[-1], rejected=True)
                        return False
                    print(f"KiCad 10 DRC: {outcome.stats['native_drc_ms']:.0f} ms")
                try:
                    phase("Finition et contrôles…")
                    from .guarded_smd import finish
                    results, outcome = finish(board, initial_data, config, gloss_config,
                                              results, outcome, **run_kwargs)
                except Exception:
                    # Only the optional, detached pass failed. V1 already passed
                    # the native gate and still owns the original result lists.
                    summary.append("Finition SMD interrompue. Résultat déjà validé conservé.")
                    print(traceback.format_exc())
                stats = outcome.stats
                changed = KICAD.changed_nets(results, outcome)
                rejected = set(stats.get("g5_rejected_nets", ()))
                rejected.update(stats.get("native_drc_rejected_nets", ()))
                if not changed:
                    self._unchanged(board, append_log, "Cuivre inchangé.")
                else:
                    phase("Application du cuivre…")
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
    def _unchanged(board, append_log, message, *, rejected=False):
        try:
            KICAD.clear_overlay(board)
        except Exception as exc:
            print(f"Impossible d’effacer le dessin du dernier passage. {exc}")
        print(message)
        # A normal no-op on a single net must never require a click to continue.
        # Explicit electrical failures still need a warning outside the dialog.
        if rejected and append_log is None:
            wx.MessageBox(message, "KiCad KRT Gloss", wx.OK | wx.ICON_WARNING)
