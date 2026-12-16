"""Standalone Gloss settings."""

import os
from types import SimpleNamespace
import wx
import wx.adv

from .preferences import GRID, BUDGET, CONVERGENCE
from .version import __version__


_DIALOG_IMAGES = os.path.join(os.path.dirname(__file__), "img_dlg")


GENERAL_DEFAULTS = {
    "selection_uses_elementary_branches": True,
    "grid_step": 0.1,
    "budget_seconds": 20.0,
}

GLOSS_DEFAULTS = {
    "protect_diff_pairs": True,
    "center_tracks": False,
    "intra_component_only": True,
    "move_vias": True,
    "stay_in_corridor": False,
    "repeat_until_stable": True,
    "g4_min_gain_percent": 10,
}

DEFAULTS = GENERAL_DEFAULTS | GLOSS_DEFAULTS


class GlossSettingsDialog(wx.Dialog):
    def __init__(self, parent, values, selected_count, *, on_gloss=None,
                 pcb_data=None, scope_nets=(),
                 preselected_scope_nets=(), initial_tab=None,
                 initial_log="", on_import_scope=None,
                 on_net_selection_changed=None):
        super().__init__(
            parent, title=f"KiCad KRT Gloss V{__version__}",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.STAY_ON_TOP)
        values = dict(values or {})
        if "move_vias" not in values and "enable_g3_1" in values:
            values["move_vias"] = values["enable_g3_1"]
        values = dict(DEFAULTS, **values)
        self._owns_busy_cursor = False
        self._on_gloss_callback = on_gloss
        self.gloss_running = False
        self._on_import_scope_callback = on_import_scope
        self._selected_count = selected_count
        self._on_net_selection_changed = on_net_selection_changed
        wx.ToolTip.SetDelay(250)
        wx.ToolTip.SetAutoPop(15000)
        wx.ToolTip.SetReshow(50)
        self.notebook = wx.Notebook(self)
        panel = wx.ScrolledWindow(self.notebook)
        panel.SetScrollRate(0, self.FromDIP(12))
        self._general_panel = panel
        content = wx.BoxSizer(wx.VERTICAL)
        self.controls = {}

        general_columns = wx.BoxSizer(wx.HORIZONTAL)
        self._general_columns = general_columns
        left_column = wx.BoxSizer(wx.VERTICAL)
        self._general_left_column = left_column
        right_column = wx.BoxSizer(wx.VERTICAL)
        self._general_right_column = right_column
        right_box = wx.StaticBox(panel, label="Select branch")
        selection = wx.StaticBoxSizer(right_box, wx.VERTICAL)
        selected_net = wx.StaticText(
            panel, label="Selected Nets: 0")
        self.selected_net_label = selected_net
        selected_font = selected_net.GetFont()
        selected_font.SetPointSize(selected_font.GetPointSize() + 4)
        selected_font.SetWeight(wx.FONTWEIGHT_BOLD)
        selected_net.SetFont(selected_font)
        selection.Add(selected_net, 0, wx.ALIGN_CENTER | wx.ALL, 8)

        key = "selection_uses_elementary_branches"
        control = wx.CheckBox(panel, label="Use elementary branches")
        control.SetValue(bool(values[key]))
        branch_help = (
            "When enabled, each selected track segment designates its complete "
            "elementary branch, bounded by pads, free ends or T/X junctions. "
            "When disabled, the complete nets containing the selected segments "
            "are processed.")
        control.SetToolTip(branch_help)
        self.controls[key] = control
        illustration_path = os.path.join(
            _DIALOG_IMAGES, "selection_scope_illustration.png")
        if os.path.exists(illustration_path):
            image = wx.Image(illustration_path, wx.BITMAP_TYPE_PNG)
            illustration = wx.StaticBitmap(panel, bitmap=wx.Bitmap(image))
            illustration.SetToolTip(branch_help)
            selection.Add(illustration, 0, wx.ALIGN_CENTER | wx.ALL, 8)
        selection.Add(control, 0, wx.ALIGN_CENTER | wx.ALL, 8)

        calculation_box = wx.StaticBox(panel, label="Calculation Settings / Execution Limit")
        calculation = wx.StaticBoxSizer(calculation_box, wx.VERTICAL)
        row = wx.BoxSizer(wx.HORIZONTAL)
        grid_label = wx.StaticText(panel, label="KRT grid step (mm):")
        row.Add(grid_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.grid_step = wx.SpinCtrlDouble(
            panel, **GRID, initial=float(values["grid_step"]),
            inc=0.01, size=(100, -1))
        self.grid_step.SetDigits(3)
        grid_help = (
            "Set the KRT search-grid resolution in millimetres. The step guides "
            "shortcut selection and bend scoring. Generated "
            "micro-segments shorter than one grid step are rejected. A smaller "
            "step can find finer improvements but may take longer.")
        grid_label.SetToolTip(grid_help)
        self.grid_step.SetToolTip(grid_help)
        row.Add(self.grid_step, 0)
        calculation.Add(row, 0, wx.ALL, 8)


        budget_row = wx.BoxSizer(wx.HORIZONTAL)
        budget_label = wx.StaticText(panel, label="Time budget:")
        budget_row.Add(budget_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.budget_seconds = wx.SpinCtrlDouble(
            panel, **BUDGET,
            initial=float(values["budget_seconds"]), inc=10.0,
            size=(90, -1))
        self.budget_seconds.SetDigits(0)
        budget_help = (
            "Shared time limit for Gloss cycles, intermediate centering, DRC and finishing. "
            "Only final centering and its mandatory checks can take significant time "
            "beyond this limit.")
        budget_label.SetToolTip(budget_help)
        self.budget_seconds.SetToolTip(budget_help)
        budget_row.Add(self.budget_seconds, 0)
        budget_unit = wx.StaticText(panel, label="s")
        budget_unit.SetToolTip(budget_help)
        budget_row.Add(budget_unit, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        calculation.Add(budget_row, 0, wx.ALL, 8)
        scope_selection = self._create_scope_selection(
            panel, pcb_data, scope_nets, preselected_scope_nets)
        left_column.Add(scope_selection, 1, wx.EXPAND | wx.BOTTOM, 8)
        right_column.Add(selection, 0, wx.EXPAND | wx.BOTTOM, 8)
        right_column.Add(calculation, 0, wx.EXPAND)
        general_columns.Add(left_column, 1, wx.EXPAND | wx.ALL, 8)
        general_columns.Add(right_column, 0, wx.EXPAND | wx.TOP | wx.RIGHT | wx.BOTTOM, 8)
        content.Add(general_columns, 1, wx.EXPAND)
        panel.SetSizer(content)
        self.notebook.AddPage(panel, "General")

        self._create_gloss_tab(values)

        log_panel = wx.Panel(self.notebook)
        log_content = wx.BoxSizer(wx.VERTICAL)
        self.log_text = wx.TextCtrl(
            log_panel, value=initial_log,
            style=(wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 |
                   wx.HSCROLL | wx.VSCROLL | wx.ALWAYS_SHOW_SB),
            size=(650, 340))
        self.log_text.SetFont(wx.Font(
            10, wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL,
            wx.FONTWEIGHT_NORMAL))
        log_content.Add(self.log_text, 1, wx.EXPAND | wx.ALL, 5)
        log_buttons = wx.BoxSizer(wx.HORIZONTAL)
        log_buttons.AddStretchSpacer()
        copy_log = wx.Button(log_panel, label="Copy Log")
        copy_log.SetToolTip("Copy all Track Gloss log output to the clipboard.")
        copy_log.Bind(wx.EVT_BUTTON, self._on_copy_log)
        clear_log = wx.Button(log_panel, label="Clear Log")
        clear_log.SetToolTip("Clear all Track Gloss log output.")
        clear_log.Bind(wx.EVT_BUTTON, self._on_clear_log)
        log_buttons.Add(copy_log, 0, wx.RIGHT, 5)
        log_buttons.Add(clear_log, 0)
        log_content.Add(log_buttons, 0, wx.EXPAND | wx.RIGHT | wx.BOTTOM, 5)
        log_panel.SetSizer(log_content)
        self.notebook.AddPage(log_panel, "Log")

        about = wx.Panel(self.notebook)
        about_content = wx.BoxSizer(wx.VERTICAL)
        about_content.AddSpacer(16)
        icon_path = os.path.join(os.path.dirname(__file__), "icon_64.png")
        if os.path.exists(icon_path):
            image = wx.Image(icon_path, wx.BITMAP_TYPE_PNG)
            bitmap = wx.StaticBitmap(about, bitmap=wx.Bitmap(image))
            about_content.Add(bitmap, 0, wx.ALIGN_CENTER | wx.ALL, 8)

        title = wx.StaticText(about, label="KiCad KRT Gloss")
        title.SetFont(title.GetFont().Bold())
        about_content.Add(title, 0, wx.ALIGN_CENTER | wx.ALL, 5)

        info = wx.FlexGridSizer(cols=2, hgap=12, vgap=6)
        rows = (
            ("KRG version:", __version__, None),
            ("KRT version:", self._krt_version(), None),
            ("Author:", "Frantz",
             "https://github.com/fca1/kicad_krt_gloss"),
            ("Assisted by:", "ChatGPT/Codex (OpenAI)", None),
            (None, None, None),
            ("KRT author:", "DrAndyHaas",
            "https://github.com/drandyhaas/KiCadRoutingTools"),
        )
        for label, value, url in rows:
            if label is None:
                info.AddSpacer(10)
                info.AddSpacer(10)
                continue
            name = wx.StaticText(about, label=label)
            name.SetFont(name.GetFont().Bold())
            info.Add(name, 0, wx.ALIGN_RIGHT)
            value_row = wx.BoxSizer(wx.HORIZONTAL)
            value_row.Add(wx.StaticText(about, label=value), 0,
                          wx.ALIGN_CENTER_VERTICAL)
            if url:
                value_row.Add(wx.adv.HyperlinkCtrl(
                    about, label="GitHub Repository", url=url), 0,
                    wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 12)
            info.Add(value_row, 0, wx.ALIGN_LEFT)
        about_content.Add(info, 0, wx.ALIGN_CENTER | wx.ALL, 12)
        license_text = wx.StaticText(about, label="Open source — MIT License")
        license_text.SetForegroundColour(wx.Colour(128, 128, 128))
        about_content.Add(license_text, 0, wx.ALIGN_CENTER | wx.ALL, 8)
        about_content.AddStretchSpacer()
        about.SetSizer(about_content)
        self.notebook.AddPage(about, "About")

        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.notebook, 1, wx.EXPAND)
        buttons = wx.BoxSizer(wx.HORIZONTAL)
        self.gloss_button = wx.Button(self, label="Gloss")
        self.gloss_button.SetToolTip("Run Track Gloss with these settings.")
        self.gloss_button.Bind(wx.EVT_BUTTON, self._on_gloss)
        close_button = wx.Button(self, label="Close")
        close_button.SetToolTip("Close this dialog.")
        close_button.Bind(wx.EVT_BUTTON, lambda _event: self.Close())
        buttons.Add(self.gloss_button, 1, wx.RIGHT, 5)
        buttons.Add(close_button, 1)
        outer.Add(buttons, 0, wx.EXPAND | wx.ALL, 10)
        self.SetSizer(outer)
        self._configure_dialog_size()
        self._general_panel.Bind(wx.EVT_SIZE, self._on_general_size)
        self.scope_net_panel.set_selection_changed_callback(self._sync_net_selection)
        self.scope_net_panel.net_list.Bind(
            wx.EVT_LISTBOX, self._on_scope_net_row_selected)
        self.scope_net_panel.net_list.Bind(
            wx.EVT_CHECKLISTBOX, self._on_scope_net_checked)
        self._sync_net_selection()
        if initial_tab:
            for index in range(self.notebook.GetPageCount()):
                if self.notebook.GetPageText(index) == initial_tab:
                    self.notebook.SetSelection(index)
                    break
        self.Bind(wx.EVT_SHOW, self._on_initial_show)

    def _configure_dialog_size(self):
        """Separate opening size from the minimum usable two-column layout."""
        self._selection_actions.SetOrientation(wx.HORIZONTAL)
        self._wide_general_min = (self._general_left_column.CalcMin().width +
                                  self._general_right_column.CalcMin().width + self.FromDIP(32))
        minimum_width = max(self._wide_general_min, self._gloss_min_width)
        self.notebook.SetMinSize((minimum_width, self.FromDIP(460)))
        minimum = self.GetSizer().CalcMin()
        minimum = self.ClientToWindowSize(minimum)
        self.SetMinSize(minimum)
        opening = wx.Size(minimum.width + self.FromDIP(24),
                          max(minimum.height, self.FromDIP(700)))
        self.SetSize(opening)
        self.Layout()
        self._on_general_size()

    def _on_general_size(self, event=None):
        if getattr(self, '_laying_out_general', False):
            if event is not None:
                event.Skip()
            return
        self._laying_out_general = True
        try:
            panel = self._general_panel
            # Preserve the original left netlist / right settings arrangement.
            self._general_columns.SetOrientation(wx.HORIZONTAL)
            self._selection_actions.SetOrientation(wx.HORIZONTAL)
            panel.Layout()
            panel.FitInside()
        finally:
            self._laying_out_general = False
        if event is not None:
            event.Skip()

    def _create_gloss_tab(self, values):
        """Build the page containing options used only by the Gloss action."""
        panel = wx.ScrolledWindow(self.notebook, style=wx.VSCROLL)
        panel.SetScrollRate(0, self.FromDIP(12))
        content = wx.BoxSizer(wx.VERTICAL)
        operations_box = wx.StaticBox(panel, label="Gloss Operations")
        operations = wx.StaticBoxSizer(operations_box, wx.VERTICAL)
        visible_options = (
            ("stay_in_corridor", "Stay in corridor",
             "Keep Gloss movements within the admissible corridor of the "
             "existing route, preserving clearance and connectivity.", "corridor"),
            ("move_vias", "Movable vias",
             "Move an eligible unlocked via connected to exactly two unlocked "
             "track segments on different copper layers. Both local and complete "
             "track-chain searches obey this option. The via diameter, drill, type, "
             "net and layer span remain unchanged. The move is accepted only "
             "when it saves more than one grid step and passes KRT clearance "
             "and connectivity checks.", "via"),
        )
        for key, label, tooltip, illustration in visible_options:
            control = wx.CheckBox(operations_box, label=label)
            control.SetValue(bool(values[key]))
            control.SetToolTip(tooltip)
            self.controls[key] = control
            row = wx.BoxSizer(wx.HORIZONTAL)
            row.Add(control, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
            row.Add(self._create_gloss_illustration(
                operations_box, illustration, tooltip), 0,
                wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
            operations.Add(row, 0, wx.EXPAND | wx.BOTTOM, 8)
        protect = wx.CheckBox(operations_box, label="Protect differential pairs")
        protect.SetValue(values["protect_diff_pairs"])
        tip = ("Skip nets marked diff-pair by KRT, even when selected. "
               "Uncheck to optimize each selected track independently. "
               "Applies to the whole board too. Other protections remain active.")
        protect.SetToolTip(tip)
        self.controls["protect_diff_pairs"] = protect
        preview = wx.StaticBitmap(operations_box, bitmap=self._pair_bitmap(panel, protect.GetValue()))
        preview.SetToolTip(tip)
        protect.Bind(wx.EVT_CHECKBOX, lambda event:
                     preview.SetBitmap(self._pair_bitmap(panel, event.IsChecked())))
        pair_row = wx.BoxSizer(wx.HORIZONTAL)
        pair_row.Add(protect, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        pair_row.Add(preview, 0, wx.LEFT | wx.RIGHT, 8)
        operations.Add(pair_row, 0, wx.EXPAND | wx.BOTTOM, 8)
        repeat = wx.CheckBox(operations_box, label="G4 — Repeat Gloss until stable")
        repeat.SetValue(bool(values["repeat_until_stable"]))
        repeat.SetToolTip(
            "Repeat complete Gloss cycles, including intermediate centering when enabled. "
            "Stop on convergence, repeated geometry or the shared time limit.")
        self.controls["repeat_until_stable"] = repeat
        operations.Add(repeat, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        row = wx.BoxSizer(wx.HORIZONTAL)
        row.Add(wx.StaticText(operations_box, label="G4 convergence (%):"), 0,
                wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.g4_min_gain_percent = wx.SpinCtrl(
            operations_box, **CONVERGENCE, initial=int(values["g4_min_gain_percent"]),
            size=(70, -1))
        self.g4_min_gain_percent.SetToolTip(
            "0 disables the early stop. At 1 to 40%, small length savings stop the search "
            "only when routing quality no longer improves. The threshold is relative to the previous saving.")
        row.Add(self.g4_min_gain_percent, 0)
        operations.Add(row, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)
        if self._selected_count == 1:
            repeat.Disable()
        self.g4_min_gain_percent.Enable(repeat.IsEnabled() and repeat.GetValue())
        repeat.Bind(wx.EVT_CHECKBOX, lambda event:
                    self.g4_min_gain_percent.Enable(repeat.IsEnabled() and repeat.GetValue()))
        content.Add(operations, 0, wx.EXPAND | wx.ALL, 8)
        post = wx.StaticBoxSizer(wx.VERTICAL, panel, "Spacing")
        row = wx.BoxSizer(wx.HORIZONTAL)
        center = wx.CheckBox(post.GetStaticBox(), label="Center and spread tracks")
        center.SetValue(bool(values["center_tracks"]))
        tip = ("Share the space left after each required clearance across one or more tracks. "
               "Widths, order and endpoints stay fixed. Better spacing can require longer tracks.")
        center.SetToolTip(tip)
        self.controls["center_tracks"] = center
        intra = wx.CheckBox(post.GetStaticBox(), label="Intra-component only")
        intra.SetValue(bool(values["intra_component_only"]))
        intra.SetToolTip(
            "Checked: center only between two SMD or plated through-hole pads "
            "of the same footprint. Unchecked: also use tracks, vias and pads "
            "of different components as spacing boundaries.")
        self.controls["intra_component_only"] = intra
        # Keep the choice when temporarily switching off all centering.
        intra.Enable(center.GetValue())
        center.Bind(wx.EVT_CHECKBOX, lambda event: intra.Enable(center.GetValue()))
        choices = wx.BoxSizer(wx.VERTICAL)
        choices.Add(center, 0, wx.BOTTOM, self.FromDIP(6))
        choices.Add(intra, 0, wx.LEFT, self.FromDIP(18))
        row.Add(choices, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        row.Add(self._spacing_preview(post.GetStaticBox(), tip), 0, wx.RIGHT, 8)
        post.Add(row, 0, wx.EXPAND | wx.BOTTOM, 6)
        content.Add(post, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
        content.AddStretchSpacer()
        panel.SetSizer(content)
        panel.FitInside()
        self._gloss_min_width = content.CalcMin().width + self.FromDIP(26)
        self.notebook.AddPage(panel, "Gloss")

    @staticmethod
    def _pair_bitmap(parent, protected):
        """Only the highlighted track is selected. Its endpoints stay fixed."""
        size = parent.FromDIP(wx.Size(292, 72))
        bitmap = wx.Bitmap(size.width, size.height)
        dc = wx.MemoryDC(bitmap)
        dc.SetBackground(wx.Brush("#202B38"))
        dc.Clear()
        dc.SetUserScale(size.width / 292, size.height / 72)
        dc.SetFont(wx.Font(wx.FontInfo(9).Bold()))
        dc.SetTextForeground("#F2F6FB")
        for x, label in ((10, "Before"), (168, "Protected" if protected else "Optimized")):
            dc.DrawText(label, x, 3)
            for y, color in ((41, "#CC4144"), (59, "#60D9E5")):
                start, end = (x, y), (x + 112, y)
                points = [start, (x + 24, y), (x + 40, y - 16),
                          (x + 72, y - 16), (x + 88, y), end]
                if x == 168 and not protected and y == 59:
                    points = [start, end]
                dc.SetPen(wx.Pen(color, 4))
                dc.DrawLines(points)
                dc.SetBrush(wx.Brush(color))
                dc.SetPen(wx.TRANSPARENT_PEN)
                for point in (start, end):
                    dc.DrawCircle(*point, 4)
        dc.SetPen(wx.Pen("#F2F6FB", 2))
        dc.DrawLines([(134, 43), (155, 43), (148, 36)])
        dc.DrawLine(155, 43, 148, 50)
        dc.SelectObject(wx.NullBitmap)
        return bitmap

    @staticmethod
    def _spacing_preview(parent, tooltip):
        """Draw at the display scale, using the same clearance for each gap."""
        size = parent.FromDIP(wx.Size(292, 92))
        bitmap = wx.Bitmap(size.width, size.height)
        dc = wx.MemoryDC(bitmap)
        dc.SetBackground(wx.Brush("#202B38"))
        dc.Clear()
        dc.SetUserScale(size.width / 328, size.height / 102)
        dc.SetFont(wx.Font(wx.FontInfo(9).Bold()))
        dc.SetTextForeground("#F2F6FB")
        for x, label, rows in ((8, "Before", ((99,), (42, 63))),
                               (184, "After", ((68,), (49, 87)))):
            dc.DrawLabel(label, wx.Rect(x, 0, 136, 22), wx.ALIGN_CENTER)
            for y, centers in zip((25, 65), rows):
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.SetBrush(wx.Brush("#CC4144"))
                for edge in (x, x + 120):
                    dc.DrawRoundedRectangle(edge, y, 16, 30, 2)
                for pos in centers:
                    dc.DrawRectangle(x + pos - 3, y - 2, 6, 34)
                dc.SetPen(wx.Pen("#60D9E5", 1))
                for a, b in zip((13,) + centers, centers + (123,)):
                    left, right, h = x + a + 5, x + b - 5, y + 15
                    dc.DrawLine(left, h, right, h)
                    for end, sign in ((left, 1), (right, -1)):
                        for dy in (-3, 3):
                            dc.DrawLine(end, h, end + sign * 3, h + dy)
        dc.SetPen(wx.Pen("#F2F6FB", 2))
        dc.DrawLines([(154, 60), (173, 60), (166, 53)])
        dc.DrawLine(173, 60, 166, 67)
        dc.SelectObject(wx.NullBitmap)
        diagram = wx.StaticBitmap(parent, bitmap=bitmap)
        diagram.SetToolTip(tooltip)
        return diagram

    @staticmethod
    def _create_gloss_illustration(parent, kind, tooltip):
        """Load the packaged illustration; no geometry is drawn at runtime."""
        image_path = os.path.join(_DIALOG_IMAGES, f"{kind}_illustration.png")
        image = wx.Image(image_path, wx.BITMAP_TYPE_PNG)
        diagram = wx.StaticBitmap(parent, bitmap=wx.Bitmap(image))
        diagram.SetToolTip(tooltip)
        return diagram

    def _create_scope_selection(self, panel, pcb_data, scope_nets,
                                    preselected_nets):
        """Build the Gloss net checklist on the General page."""
        net_box = wx.StaticBox(panel, label="Net Selection")
        net_sizer = wx.StaticBoxSizer(net_box, wx.VERTICAL)
        from dgloss.krt_api import NetSelectionPanel
        if pcb_data is None:
            pcb_data = SimpleNamespace(nets={}, pads_by_net={}, footprints={})
        self.scope_net_panel = NetSelectionPanel(
            panel, pcb_data,
            instructions=(("Branch highlighting is unavailable in IPC mode.\n"
                           if os.environ.get('KRG_IPC') == '1' else
                           "Click a net to highlight it in KiCad.\n") +
                          "Check nets for Gloss."),
            show_hide_checkbox=False,
            show_hide_differential=False,
            show_component_filter=True,
            show_component_dropdown=True,
            min_pads_for_dropdown=3,
        )
        self.scope_net_panel.all_nets = list(scope_nets)
        self.scope_net_panel.refresh(sync_from_visible=False)
        self.scope_net_panel.set_selected_nets(preselected_nets)
        net_sizer.Add(self.scope_net_panel, 1, wx.EXPAND)

        selection_actions = wx.BoxSizer(wx.HORIZONTAL)
        self._selection_actions = selection_actions
        add_selection = wx.Button(panel, label="Add", style=wx.BU_EXACTFIT)
        add_selection.SetToolTip(
            "Check the nets of currently selected KiCad tracks, keeping "
            "the nets already checked here.")
        add_selection.Bind(wx.EVT_BUTTON,
                           lambda _event: self._on_import_scope(True))
        replace_selection = wx.Button(panel, label="Replace", style=wx.BU_EXACTFIT)
        replace_selection.SetToolTip(
            "Check only the nets of currently selected KiCad tracks.")
        replace_selection.Bind(
            wx.EVT_BUTTON,
            lambda _event: self._on_import_scope(False))
        clear_selection = wx.Button(panel, label="Clear", style=wx.BU_EXACTFIT)
        clear_selection.SetToolTip("Uncheck every net for Gloss.")
        clear_selection.Bind(wx.EVT_BUTTON, self._on_clear_scope_selection)
        selection_actions.Add(add_selection, 1, wx.RIGHT, 5)
        selection_actions.Add(replace_selection, 1, wx.RIGHT, 5)
        selection_actions.Add(clear_selection, 1)
        net_sizer.Add(selection_actions, 0, wx.EXPAND | wx.TOP, 5)
        self.scope_status = wx.StaticText(panel, label="Ready.")
        net_sizer.Add(self.scope_status, 0, wx.TOP, 5)
        wx.CallAfter(self._clear_scope_highlight)
        return net_sizer


    def _on_clear_log(self, _event):
        self.log_text.Clear()

    def _sync_net_selection(self):
        names = self.scope_net_panel.get_selected_nets()
        self.selected_net_label.SetLabel(f"Selected Nets: {len(names)}")
        self.gloss_button.Enable(bool(names) and not self.gloss_running)
        self.controls["repeat_until_stable"].Enable(len(names) > 1)
        self.g4_min_gain_percent.Enable(len(names) > 1 and self.controls["repeat_until_stable"].GetValue())
        if self._on_net_selection_changed is not None:
            self._on_net_selection_changed(names)

    def _on_scope_net_row_selected(self, event):
        """Preview the clicked net without changing the checked action scope."""
        net_list = self.scope_net_panel.net_list
        names = [net_list.GetString(index)
                 for index in net_list.GetSelections()]
        if names and self._on_net_selection_changed is not None:
            self._on_net_selection_changed(names)
        event.Skip()

    def _on_scope_net_checked(self, event):
        """Apply the checklist scope after wx has updated the check state."""
        wx.CallAfter(self._sync_net_selection)
        event.Skip()

    def _on_import_scope(self, add):
        """Merge or replace checked nets from the KiCad selection."""
        if self._on_import_scope_callback is None:
            return
        imported = set(self._on_import_scope_callback() or ())
        if add:
            imported.update(self.scope_net_panel.get_selected_nets())
        self.scope_net_panel.set_selected_nets(imported)
        self._clear_scope_highlight()
        selected = self.scope_net_panel.get_selected_nets()
        verb = "Added" if add else "Replaced"
        self.scope_status.SetLabel(
            f"{verb} from KiCad selection: {len(selected)} net(s) checked.")

    def _on_clear_scope_selection(self, _event):
        """Clear the net checklist without affecting KiCad."""
        self.scope_net_panel.set_selected_nets(())
        self._clear_scope_highlight()
        self.scope_status.SetLabel("Net selection cleared.")

    def _clear_scope_highlight(self):
        """Do not show every initial checklist row as a blue selection."""
        net_list = self.scope_net_panel.net_list
        for index in net_list.GetSelections():
            net_list.Deselect(index)

    def _on_initial_show(self, event):
        if event.IsShown():
            self.Unbind(wx.EVT_SHOW, handler=self._on_initial_show)
            wx.CallAfter(self._center_net_list_scroll)
        event.Skip()

    def _center_net_list_scroll(self):
        """Start halfway through the scrollable range without checking a net."""
        if not self:
            return
        net_list = self.scope_net_panel.net_list
        count = net_list.GetCount()
        if count:
            visible = max(1, net_list.GetCountPerPage())
            net_list.SetFirstItem(max(0, (count - visible) // 2))


    def _on_copy_log(self, _event):
        if not wx.TheClipboard.Open():
            wx.MessageBox("The clipboard is unavailable.", "Copy Log",
                          wx.OK | wx.ICON_WARNING)
            return
        try:
            wx.TheClipboard.SetData(wx.TextDataObject(self.log_text.GetValue()))
            wx.TheClipboard.Flush()
        finally:
            wx.TheClipboard.Close()

    def _show_action_tab(self, name):
        for index in range(self.notebook.GetPageCount()):
            if self.notebook.GetPageText(index) == name:
                self.notebook.SetSelection(index)
                self.notebook.Update()
                break

    def set_gloss_phase(self, label):
        """Own one cursor level only outside the interactive progress loop."""
        if label and not self._owns_busy_cursor:
            wx.BeginBusyCursor()
            self._owns_busy_cursor = True
        elif not label and self._owns_busy_cursor:
            wx.EndBusyCursor()
            self._owns_busy_cursor = False
        self.gloss_button.SetLabel(label or "Gloss")
        # Flush paint only. Yielding all events would allow a second run or
        # a close callback to enter while the board transaction is in flight.
        self.gloss_button.Refresh()
        self.gloss_button.Update()

    def _on_gloss(self, _event):
        if self.gloss_running:
            return
        self._show_action_tab("Gloss")
        names = self.scope_net_panel.get_selected_nets()
        if not names:
            return
        if self._on_gloss_callback is None:
            self.EndModal(wx.ID_OK)
            return
        self.gloss_running = True
        self.gloss_button.Disable()
        try:
            self.set_gloss_phase("Préparation…")
            self._on_gloss_callback(self.values(), names, self.append_log)
            self._show_action_tab("Log")
        finally:
            self.set_gloss_phase(None)
            self.gloss_running = False
            self.gloss_button.Enable(bool(self.scope_net_panel.get_selected_nets()))


    def append_log(self, text):
        self.log_text.AppendText(str(text))
        self.log_text.ShowPosition(self.log_text.GetLastPosition())

    def log_value(self):
        return self.log_text.GetValue()

    @staticmethod
    def _krt_version():
        plugin_dir = os.path.dirname(os.path.abspath(__file__))
        candidates = (
            os.path.join(plugin_dir, "KRT", "VERSION"),
            os.path.join(os.path.dirname(plugin_dir), "KRT", "VERSION"),
        )
        for version_file in candidates:
            try:
                with open(version_file, encoding="utf-8") as source:
                    return source.read().strip()
            except OSError:
                pass
        return "Unknown"

    def values(self):
        return {key: control.GetValue()
                for key, control in self.controls.items()} | {
                    "grid_step": self.grid_step.GetValue(),
                    "budget_seconds": self.budget_seconds.GetValue(),
                    "g4_min_gain_percent": self.g4_min_gain_percent.GetValue(),
                }
