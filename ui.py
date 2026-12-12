"""Visual layout and styles for the ShutterTrail desktop workspace."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from matching_options import CITY_TIMEZONES, SPEED_PRESETS


BACKGROUND = "#f3f1e9"
SURFACE = "#fffef9"
FIELD = "#f7f6ef"
INK = "#293d35"
MUTED = "#626d60"
GREEN = "#295b49"
PALE_GREEN = "#e5eddf"
LINE = "#dedfd3"
OCHRE = "#845936"
PALE_OCHRE = "#f1e7d8"
BLUE = "#496b7a"
PALE_BLUE = "#e6eef0"
FONT = "Microsoft YaHei UI"


def configure_theme(root: tk.Tk) -> None:
    root.configure(bg=BACKGROUND)
    root.option_add("*Font", (FONT, 10))
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background=SURFACE)
    style.configure("TLabel", background=SURFACE, foreground=INK, font=(FONT, 10))
    style.configure("TButton", font=(FONT, 10), padding=(12, 8), background="#eeeee5",
                    foreground=INK, borderwidth=0, focusthickness=1, focuscolor=GREEN,
                    relief="flat")
    style.map("TButton", background=[("disabled", FIELD), ("pressed", "#d9e1d3"), ("active", "#e3e7dc")],
              foreground=[("disabled", "#9b9f94")])
    style.configure("Primary.TButton", background=GREEN, foreground="white", padding=(18, 11),
                    font=(FONT, 10, "bold"),focuscolor=SURFACE)
    style.map("Primary.TButton", background=[("disabled", "#cbd5c7"), ("pressed", "#173d30"), ("active", "#214b3c")],
              foreground=[("disabled", "white")])
    style.configure("Secondary.TButton", background=PALE_GREEN, foreground=GREEN,
                    padding=(18, 11), font=(FONT, 10, "bold"))
    style.map("Secondary.TButton", background=[("disabled", FIELD), ("pressed", "#cbdac4"), ("active", "#d6e2ce")],
              foreground=[("disabled", "#9b9f94")])
    for name,accent,tint,hover in (("BirdTask",OCHRE,PALE_OCHRE,"#e9d9c3"),
                                    ("JourneyTask",BLUE,PALE_BLUE,"#d5e2e7")):
        style.configure(name+".TButton",background=tint,foreground=accent,focuscolor=accent,
                        padding=(18,11),font=(FONT,10,"bold"))
        style.map(name+".TButton",background=[("disabled",FIELD),("active",hover)],
                  foreground=[("disabled","#9b9f94")])
    style.configure("Header.TButton",background=INK,foreground=SURFACE,focuscolor=SURFACE,
                    padding=(10,6),font=(FONT,9))
    style.map("Header.TButton",background=[("disabled",INK),("active",GREEN)],
              foreground=[("disabled","#9aa89a")])
    style.configure("Small.TButton", padding=(9, 5), font=(FONT, 9))
    style.configure("TEntry", padding=(8, 7), fieldbackground=FIELD, foreground=INK,
                    bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, insertcolor=GREEN)
    style.map("TEntry", bordercolor=[("focus", "#8da480")],
              fieldbackground=[("disabled", BACKGROUND),("readonly",FIELD)])
    style.configure("TCombobox", padding=(8, 7), fieldbackground=FIELD, foreground=INK,
                    background=FIELD, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                    arrowcolor=GREEN, arrowsize=12)
    style.map("TCombobox", fieldbackground=[("disabled", BACKGROUND), ("readonly", FIELD)],
              foreground=[("disabled", "#9b9f94"), ("readonly", INK)],
              bordercolor=[("focus", "#8da480")], background=[("active", PALE_GREEN)])
    root.option_add("*TCombobox*Listbox.font", (FONT, 10))
    root.option_add("*TCombobox*Listbox.background", SURFACE)
    root.option_add("*TCombobox*Listbox.selectBackground", PALE_GREEN)
    root.option_add("*TCombobox*Listbox.selectForeground", GREEN)
    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=INK,
                    rowheight=36, borderwidth=0, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                    font=(FONT, 9))
    style.map("Treeview", background=[("selected", PALE_GREEN)],
              foreground=[("selected", "#20422f")])
    style.configure("Photos.Treeview",rowheight=62,font=(FONT,9))
    style.configure("Chip.TButton",background=PALE_GREEN,foreground=GREEN,padding=(7,4),font=(FONT,9))
    style.configure("Treeview.Heading", background=FIELD, foreground=MUTED,
                    font=(FONT, 9, "bold"), padding=(10, 10), borderwidth=0)
    style.map("Treeview.Heading", background=[("active", PALE_GREEN)])
    style.configure("TNotebook", background=SURFACE, borderwidth=0, tabmargins=(0, 0, 0, 4))
    style.layout("Workspace.TNotebook.Tab", [])
    style.configure("Workspace.TNotebook", bordercolor=SURFACE, lightcolor=SURFACE, darkcolor=SURFACE)
    style.configure("TNotebook.Tab", background=SURFACE, foreground=MUTED,
                    padding=(16, 10), font=(FONT, 10), borderwidth=0)
    style.map("TNotebook.Tab", background=[("selected", PALE_GREEN)],
              foreground=[("selected", GREEN)])
    style.configure("Horizontal.TProgressbar", background=GREEN, troughcolor=LINE,
                    borderwidth=0, lightcolor=GREEN, darkcolor=GREEN, thickness=4)
    style.configure("Vertical.TScrollbar", background=LINE, troughcolor=SURFACE,
                    borderwidth=0, arrowsize=12)
    style.configure("Horizontal.TScrollbar", background=LINE, troughcolor=SURFACE,
                    borderwidth=0, arrowsize=12)
    style.layout("Filter.TRadiobutton", [("Radiobutton.padding", {"sticky": "nswe", "children": [
        ("Radiobutton.label", {"sticky": "nswe"})]})])
    style.configure("Filter.TRadiobutton", background=SURFACE, foreground=MUTED,
                    padding=(11, 6), font=(FONT, 9))
    style.map("Filter.TRadiobutton", background=[("selected", PALE_GREEN)],
              foreground=[("selected", GREEN)])


def label(parent: tk.Misc, text: str = "", *, muted: bool = False, size: int = 10,
          bold: bool = False, **kwargs) -> tk.Label:
    return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=MUTED if muted else INK,
                    font=(FONT, size, "bold" if bold else "normal"), **kwargs)


class WorkspaceUI:
    def __init__(self, root: tk.Misc, variables: dict, commands: dict, embedded=False) -> None:
        configure_theme(root)
        self.inputs: list = []
        self.count_vars = [tk.StringVar(value="—") for _ in range(4)]
        self.track_hint = tk.StringVar()
        self.result_hint = tk.StringVar(value="准备好照片和轨迹后，点击预览匹配。")
        self.detail_var = tk.StringVar(value="选中一张照片，查看对应轨迹点的时间、坐标和海拔。")
        self.time_hint = tk.StringVar(value="坐标使用十进制度")

        header = tk.Frame(root, bg=BACKGROUND)
        header.pack(fill="x", padx=28, pady=(23, 19))
        mark = tk.Canvas(header, width=44, height=48, bg=BACKGROUND, highlightthickness=0)
        mark.pack(side="left", padx=(0, 13))
        mark.create_oval(5, 0, 39, 34, fill=GREEN, outline="")
        mark.create_polygon(9, 26, 35, 26, 22, 45, fill=GREEN, outline="")
        mark.create_oval(15, 10, 29, 24, fill=BACKGROUND, outline="")
        title = tk.Frame(header, bg=BACKGROUND)
        title.pack(side="left")
        label(title, "ShutterTrail", size=22, bold=True).pack(anchor="w")
        label(title, "让照片带上旅程的位置", muted=True, size=10).pack(anchor="w", pady=(2, 0))
        badge = tk.Frame(header, bg=PALE_GREEN, padx=16, pady=9)
        badge.pack(side="right", anchor="center")
        label(badge, "原片保留  ·  写入新副本", size=10).pack()
        ttk.Button(header, text="鸟种识别 →", style="Secondary.TButton",
                   command=commands["birds"]).pack(side="right", padx=14)
        if embedded:
            header.pack_forget()

        footer = tk.Frame(root, bg=SURFACE, highlightbackground=LINE, highlightthickness=1)
        footer.pack(side="bottom", fill="x")
        progress_track = tk.Frame(footer, bg=LINE, height=4)
        progress_track.pack(fill="x")
        progress_track.pack_propagate(False)
        self.progress_bar = ttk.Progressbar(progress_track, mode="determinate")
        self.progress_bar.pack(fill="both", expand=True)
        footer_row = tk.Frame(footer, bg=SURFACE, padx=26, pady=14)
        footer_row.pack(fill="x")
        actions = tk.Frame(footer_row, bg=SURFACE)
        actions.pack(side="right", padx=(16, 0))
        self.preview_button = ttk.Button(actions, text="预览匹配", style="Secondary.TButton",
                                         command=commands["preview"])
        self.preview_button.pack(side="left", padx=(0, 9))
        self.process_button = ttk.Button(actions, text="生成定位副本", style="Primary.TButton",
                                         command=commands["process"], state="disabled")
        self.process_button.pack(side="left")
        self.output_button = ttk.Button(actions, text="打开输出", command=commands["open_output"])
        self.output_button.pack(side="left", padx=(9, 0))
        self.next_button = ttk.Button(actions,text="下一步：鸟种整理 →",style="Primary.TButton",
                                      command=commands.get("next",commands["birds"]))
        self.combined = False
        self.status_label = label(footer_row, textvariable=variables["status"], anchor="w",
                                  justify="left", wraplength=610, size=9)
        self.status_label.pack(side="left", fill="x", expand=True)
        self.status_label.bind("<Configure>",lambda event: self.status_label.configure(wraplength=max(120,event.width)))

        body = tk.Frame(root, bg=BACKGROUND)
        body.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        sidebar_shell = tk.Frame(body, bg=BACKGROUND, width=320)
        sidebar_shell.pack(side="left", fill="y", padx=(0, 20))
        sidebar_shell.pack_propagate(False)
        sidebar_canvas = tk.Canvas(sidebar_shell, bg=BACKGROUND, highlightthickness=0)
        sidebar_canvas.pack(side="left", fill="both", expand=True)
        sidebar_scroll = ttk.Scrollbar(sidebar_shell, command=sidebar_canvas.yview)
        sidebar_scroll.pack(side="right", fill="y", padx=(4, 0))
        sidebar_canvas.configure(yscrollcommand=sidebar_scroll.set)
        sidebar = tk.Frame(sidebar_canvas, bg=BACKGROUND)
        sidebar_window = sidebar_canvas.create_window((0, 0), window=sidebar, anchor="nw")
        sidebar.bind("<Configure>", lambda _event: sidebar_canvas.configure(scrollregion=sidebar_canvas.bbox("all")))
        sidebar_canvas.bind("<Configure>", lambda event: sidebar_canvas.itemconfigure(sidebar_window, width=event.width))

        def scroll_sidebar(event) -> None:
            widget = root.winfo_containing(event.x_root, event.y_root)
            while widget is not None:
                if widget == sidebar_shell:
                    sidebar_canvas.yview_scroll(-int(event.delta / 120), "units")
                    break
                widget = widget.master

        root.bind_all("<MouseWheel>", scroll_sidebar, add=True)
        files = self._section(sidebar, "01", "照片与输出")
        if not embedded:
            self._path_row(files, "照片文件夹", variables["photos"], commands["photos"])
        self._path_row(files, "输出文件夹", variables["output"], commands["output"])
        label(files, "支持 JPG / JPEG / ARW，包含子文件夹", muted=True, size=9).pack(anchor="w", pady=(4, 0))

        tracks = self._section(sidebar, "02", "定位轨迹")
        track_actions = tk.Frame(tracks, bg=SURFACE)
        track_actions.pack(fill="x", pady=(0, 9))
        self._input_button(track_actions, "添加 GPX…", commands["add_tracks"], side="left")
        self.remove_button = self._input_button(track_actions, "移除", commands["remove_tracks"], side="right")
        list_frame = tk.Frame(tracks, bg=FIELD, highlightbackground=LINE, highlightthickness=1)
        list_frame.pack(fill="x")
        self.track_list = tk.Listbox(list_frame, height=4, bg=FIELD, fg=INK, bd=0,
                                     highlightthickness=0, selectbackground=PALE_GREEN,
                                     selectforeground=GREEN, selectmode="extended", exportselection=False,
                                     font=(FONT, 9), activestyle="none")
        self.track_list.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        scroll = ttk.Scrollbar(list_frame, command=self.track_list.yview)
        scroll.pack(side="right", fill="y")
        self.track_list.configure(yscrollcommand=scroll.set)
        self.inputs.append(self.track_list)
        label(tracks, textvariable=self.track_hint, muted=True, size=9, anchor="w").pack(fill="x", pady=(8, 0))

        settings = self._section(sidebar, "03", "匹配设置")
        label(settings, "照片时区 · 城市", muted=True, size=9).pack(anchor="w", pady=(0, 4))
        self.city_combo = ttk.Combobox(settings, textvariable=variables["timezone"],
                                       values=tuple(CITY_TIMEZONES), state="readonly", height=12,
                                       width=22)
        self.city_combo.pack(fill="x", pady=(0, 9))
        self.inputs.append(self.city_combo)
        label(settings,"出行方式",muted=True,size=9).pack(anchor="w",pady=(0,4))
        self.speed_combo = ttk.Combobox(settings,textvariable=variables["speed"],values=tuple(SPEED_PRESETS),
                                       state="readonly")
        self.speed_combo.pack(fill="x",pady=(0,9))
        self.inputs.append(self.speed_combo)
        self.advanced_button = ttk.Button(settings,text="高级设置 ▸",style="Small.TButton")
        self.advanced_button.pack(anchor="w")
        advanced = tk.Frame(settings,bg=SURFACE)
        def toggle_advanced():
            if advanced.winfo_manager():
                advanced.pack_forget()
                self.advanced_button.configure(text="高级设置 ▸")
            else:
                advanced.pack(fill="x",pady=(8,0))
                self.advanced_button.configure(text="高级设置 ▾")
        self.advanced_button.configure(command=toggle_advanced)
        setting_grid = tk.Frame(advanced, bg=SURFACE)
        setting_grid.pack(fill="x")
        for index, (caption, key) in enumerate((("相机偏移 / 秒", "offset"),("最大时间差 / 秒", "delta"))):
            cell = tk.Frame(setting_grid, bg=SURFACE)
            cell.grid(row=0, column=index, sticky="ew", padx=(0, 7) if index < 2 else 0,
                      pady=(0, 9))
            label(cell, caption, muted=True, size=9).pack(anchor="w", pady=(0, 4))
            widget = ttk.Entry(cell, textvariable=variables[key], width=5)
            widget.pack(fill="x")
            self.inputs.append(widget)
        setting_grid.columnconfigure((0, 1), weight=1, uniform="settings")
        self.speed_hint = tk.StringVar()

        def update_speed_hint(*_args) -> None:
            limit = SPEED_PRESETS.get(variables["speed"].get())
            self.speed_hint.set(f"异常速度上限：{limit:g} m/s（{limit * 3.6:g} km/h）" if limit else "请选择速度档位")

        variables["speed"].trace_add("write", update_speed_hint)
        update_speed_hint()
        label(settings, textvariable=self.speed_hint, muted=True, size=9).pack(anchor="w", pady=(0, 4))
        label(advanced, "偏移为正：相机比手机快\n照片自带时区时，优先使用照片时区", muted=True,
              size=9, justify="left").pack(anchor="w")

        content = tk.Frame(body, bg=BACKGROUND)
        content.pack(side="left", fill="both", expand=True)
        counts = tk.Frame(content, bg=BACKGROUND)
        counts.pack(fill="x", pady=(0, 10))
        for index, caption in enumerate(("照片文件", "GPX 轨迹", "已匹配", "已跳过")):
            card = tk.Frame(counts, bg=SURFACE, padx=14, pady=9)
            card.grid(row=0, column=index, sticky="ew", padx=(0, 10) if index < 3 else 0)
            label(card, caption, muted=True, size=9).pack(side="left")
            label(card, textvariable=self.count_vars[index], size=15, bold=True).pack(side="right",padx=(8,0))
            counts.columnconfigure(index, weight=1, uniform="counts")

        workspace = tk.Frame(content, bg=SURFACE, highlightbackground=LINE, highlightthickness=1)
        workspace.pack(fill="both", expand=True)
        heading = tk.Frame(workspace, bg=SURFACE, padx=18, pady=13)
        heading.pack(fill="x")
        label(heading, "匹配工作台", bold=True, size=13).pack(anchor="w")
        label(heading, textvariable=self.result_hint, muted=True, size=9).pack(anchor="w", pady=(4, 0))
        tab_bar = tk.Frame(workspace, bg=SURFACE)
        tab_bar.pack(fill="x", padx=16, pady=(0, 8))
        self.tab_buttons: list[tk.Button] = []
        self.notebook = ttk.Notebook(workspace, style="Workspace.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        preview = tk.Frame(self.notebook, bg=SURFACE)
        track_detail = tk.Frame(self.notebook, bg=SURFACE)
        logs = tk.Frame(self.notebook, bg=SURFACE)
        self.notebook.add(preview, text="照片匹配")
        self.notebook.add(track_detail, text="轨迹详情")
        self.notebook.add(logs, text="处理记录")
        for index, caption in enumerate(("照片匹配", "轨迹详情", "处理记录")):
            button = tk.Button(tab_bar, text=caption, command=lambda index=index: self.notebook.select(index),
                                bg=SURFACE, fg=MUTED, activebackground=PALE_GREEN, activeforeground=GREEN,
                                relief="flat", bd=0, padx=15, pady=9, cursor="hand2", font=(FONT, 10))
            button.pack(side="left", padx=(0, 6))
            self.tab_buttons.append(button)

        def update_tabs(_event=None) -> None:
            selected = self.notebook.index("current")
            for index, button in enumerate(self.tab_buttons):
                button.configure(bg=PALE_GREEN if index == selected else SURFACE,
                                 fg=GREEN if index == selected else MUTED)

        self.notebook.bind("<<NotebookTabChanged>>", update_tabs)
        update_tabs()

        tools = tk.Frame(preview, bg=SURFACE)
        tools.pack(fill="x", pady=(9, 12), padx=4)
        for caption in ("全部", "已匹配", "已跳过", "失败"):
            ttk.Radiobutton(tools, text=caption, value=caption, variable=variables["filter"],
                            style="Filter.TRadiobutton", command=commands["filter"]).pack(side="left")
        search = ttk.Entry(tools, textvariable=variables["search"], width=17)
        search.pack(side="right")
        label(tools, "查找文件", muted=True, size=9).pack(side="right", padx=(0, 7))
        self.table = self._table(preview, (
            ("file", "照片文件", 125), ("capture", "拍摄时间", 150),
            ("track", "来源轨迹", 125), ("delta", "相差 / 秒", 75),
            ("coordinates", "纬度，经度", 180), ("status", "匹配结果", 160)))
        self.empty_state = tk.Frame(self.table, bg=SURFACE, padx=24, pady=20)
        illustration = tk.Canvas(self.empty_state, width=108, height=75, bg=SURFACE, highlightthickness=0)
        illustration.pack()
        illustration.create_rectangle(12, 14, 85, 65, fill=PALE_GREEN, outline="#c6ddcc", width=2)
        illustration.create_polygon(16, 59, 39, 37, 54, 50, 67, 40, 81, 59, fill="#9bbda5", outline="")
        illustration.create_oval(65, 0, 100, 35, fill=GREEN, outline="")
        illustration.create_polygon(68, 26, 97, 26, 82, 47, fill=GREEN, outline="")
        illustration.create_oval(75, 10, 90, 25, fill=SURFACE, outline="")
        self.empty_title = label(self.empty_state, "等待预览", size=14, bold=True)
        self.empty_title.pack(pady=(8, 5))
        label(self.empty_state, "先预览匹配结果，再为照片副本写入位置。", muted=True, size=9).pack()
        self.show_empty(True)
        self.table.bind("<<TreeviewSelect>>", commands["selection"])
        detail = tk.Frame(preview, bg=FIELD, padx=12, pady=10)
        detail.pack(fill="x", pady=(12, 0))
        self.detail_image = tk.Label(detail,bg=FIELD,fg=MUTED,font=(FONT,9))
        detail_text = label(detail, textvariable=self.detail_var, size=9, anchor="w", justify="left", wraplength=680)
        detail_text.pack(side="left",fill="x",expand=True)
        detail_text.bind("<Configure>",lambda event: detail_text.configure(wraplength=max(120,event.width)))
        label(preview, textvariable=self.time_hint, muted=True, size=9).pack(anchor="w", padx=4, pady=(8, 0))

        label(track_detail, "每条轨迹独立过滤异常点，自动按拍摄时间选择来源。", muted=True,
              size=9).pack(anchor="w", padx=5, pady=(14, 12))
        self.track_table = self._table(track_detail, (
            ("name", "GPX 文件", 185), ("begin", "开始时间", 145), ("end", "结束时间", 145),
            ("normal", "正常点", 75), ("excluded", "排除点", 75), ("note", "时间与点位检查", 230)))
        log_scroll = ttk.Scrollbar(logs)
        log_scroll.pack(side="right", fill="y", pady=(12, 0))
        self.log = tk.Text(logs, bg=SURFACE, fg=INK, bd=0, highlightthickness=0, state="disabled",
                           wrap="word", padx=12, pady=12, font=(FONT, 9), yscrollcommand=log_scroll.set)
        self.log.pack(fill="both", expand=True)
        log_scroll.configure(command=self.log.yview)

    def _section(self, parent: tk.Misc, number: str, title: str) -> tk.Frame:
        card = tk.Frame(parent, bg=SURFACE, padx=16, pady=13,
                         highlightbackground=LINE, highlightthickness=1)
        card.pack(fill="x", pady=(0, 12))
        heading = tk.Frame(card, bg=SURFACE)
        heading.pack(fill="x", pady=(0, 12))
        tk.Label(heading, text=number, bg=PALE_GREEN, fg=GREEN, padx=6, pady=2,
                 font=(FONT, 9, "bold")).pack(side="left", padx=(0, 8))
        label(heading, title, bold=True, size=11).pack(side="left")
        return card

    def _input_button(self, parent: tk.Misc, text: str, command, **pack) -> ttk.Button:
        button = ttk.Button(parent, text=text, command=command, style="Small.TButton")
        button.pack(**pack)
        self.inputs.append(button)
        return button

    def _path_row(self, parent: tk.Misc, text: str, variable: tk.StringVar, command) -> None:
        row = tk.Frame(parent, bg=SURFACE)
        row.pack(fill="x", pady=(0, 4))
        label(row, text, muted=True, size=9).pack(side="left")
        self._input_button(row, "选择…", command, side="right")
        entry = ttk.Entry(parent, textvariable=variable)
        entry.pack(fill="x", pady=(0, 10))
        def reveal_folder() -> None:
            if entry.focus_get() != entry:
                entry.icursor("end")
                entry.xview_moveto(1.0)

        entry.bind("<FocusOut>", lambda _event: reveal_folder())
        entry.bind("<Configure>", lambda _event: entry.after_idle(reveal_folder))
        variable.trace_add("write", lambda *_args: entry.after_idle(reveal_folder))
        self.inputs.append(entry)

    def set_inputs_enabled(self, enabled: bool) -> None:
        for widget in self.inputs:
            state = "readonly" if isinstance(widget, ttk.Combobox) else "normal"
            widget.configure(state=state if enabled else "disabled")
        self.next_button.configure(state="normal" if enabled else "disabled")

    def set_combined(self,combined):
        self.combined = combined
        self.process_button.pack_forget()
        self.output_button.pack_forget()
        self.next_button.pack_forget()
        if combined:
            self.next_button.pack(side="left",padx=(9,0))
        else:
            self.process_button.pack(side="left")
            self.output_button.pack(side="left",padx=(9,0))

    def show_empty(self, visible: bool, title: str = "等待预览") -> None:
        self.empty_title.configure(text=title)
        if visible:
            self.empty_state.place(relx=0.5, rely=0.45, anchor="center")
        else:
            self.empty_state.place_forget()

    @staticmethod
    def _table(parent: tk.Misc, columns: tuple) -> ttk.Treeview:
        container = tk.Frame(parent, bg=SURFACE)
        container.pack(fill="both", expand=True)
        table = ttk.Treeview(container, columns=tuple(key for key, _, _ in columns),
                             show="headings", selectmode="browse", height=1)
        for key, caption, width in columns:
            table.heading(key, text=caption, anchor="w")
            table.column(key, width=width, minwidth=width, anchor="w", stretch=(key in {"file", "name", "status", "note"}))
        vertical = ttk.Scrollbar(container, orient="vertical", command=table.yview)
        horizontal = ttk.Scrollbar(container, orient="horizontal", command=table.xview)
        table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        container.rowconfigure(0, weight=1)
        container.columnconfigure(0, weight=1)
        for name, color in (("ready", GREEN), ("skip", "#8c7958"), ("failed", "#ad443f"),
                            ("complete", GREEN)):
            table.tag_configure(name, foreground=color)
        table.tag_configure("stripe", background=FIELD)
        return table
