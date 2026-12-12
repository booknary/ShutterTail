"""Task selection and persistent, single-window module navigation."""
from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk
from PIL import Image, ImageTk
from ui import (BACKGROUND, SURFACE, GREEN, INK, MUTED, PALE_GREEN, LINE, FONT,
                OCHRE, PALE_OCHRE, BLUE, PALE_BLUE, label)


TASKS = {
    "gps": ("补充照片位置", ("gps",)),
    "birds": ("识别与标注鸟种", ("birds",)),
    "combined": ("补位置＋识别鸟种", ("gps", "birds", "output")),
}
STAGES = {"gps":"位置匹配", "birds":"鸟种整理", "output":"输出结果"}


class TaskShell:
    def __init__(self, root, photos, commands):
        self.commands, self.photos = commands, photos
        self.mode, self.stage = None, None
        self.home = tk.Frame(root,bg=BACKGROUND)
        self.workspace = tk.Frame(root,bg=BACKGROUND)
        heading = tk.Frame(self.home,bg=BACKGROUND,padx=44,pady=16)
        heading.pack(fill="x")
        icon_path = Path(getattr(sys,"_MEIPASS",Path(__file__).resolve().parent))/"assets"/"shuttertrail.ico"
        self.brand_icon = None
        if icon_path.is_file():
            with Image.open(icon_path) as icon:
                self.brand_icon = ImageTk.PhotoImage(icon.convert("RGBA").resize((48,48),Image.Resampling.LANCZOS),master=root)
            tk.Label(heading,image=self.brand_icon,bg=BACKGROUND).pack(side="left",padx=(0,16))
        brand = tk.Frame(heading,bg=BACKGROUND)
        brand.pack(side="left")
        tk.Label(brand,text="ShutterTrail",bg=BACKGROUND,fg=INK,font=("Georgia",28,"bold")).pack(anchor="w")
        label(brand,"把拍摄地点与鸟种，留在每段旅程里。",muted=True,size=10).pack(anchor="w",pady=(4,0))
        journal = tk.Frame(heading,bg=BACKGROUND)
        journal.pack(side="right",anchor="center")
        label(journal,"照片  /  足迹  /  鸟种",muted=True,size=10).pack(anchor="e")
        tk.Frame(journal,bg=OCHRE,height=2,width=40).pack(anchor="e",pady=(10,0))
        content = tk.Frame(self.home,bg=BACKGROUND,padx=44)
        content.pack(fill="both",expand=True)
        folder_card = tk.Frame(content,bg=SURFACE,padx=20,pady=12,highlightbackground=LINE,highlightcolor=LINE,highlightthickness=1)
        folder_card.pack(fill="x")
        folder_row = tk.Frame(folder_card,bg=SURFACE)
        folder_row.pack(fill="x")
        label(folder_row,"照片文件夹",size=13,bold=True).pack(side="left")
        label(folder_row,"三个模块共用，随时可以更换",muted=True,size=9).pack(side="left",padx=16)
        self.home_folder_button = ttk.Button(folder_row,command=commands["photos"],style="Primary.TButton")
        self.home_folder_button.pack(side="right",padx=(16,0))
        self.home_folder = tk.StringVar()
        self.home_folder_entry = ttk.Entry(folder_card,textvariable=self.home_folder,state="readonly")
        self.home_folder_entry.pack(fill="x",pady=(8,0))
        label(content,"整理这一段旅程",size=19,bold=True).pack(anchor="w",pady=(16,6))
        label(content,"选好照片，按这次的需要开始。",muted=True).pack(anchor="w")
        cards = tk.Frame(content,bg=BACKGROUND)
        cards.pack(fill="x",pady=12)
        self.task_buttons = {}
        descriptions = {
            "gps": ("位置", "照片＋GPX 轨迹", "按拍摄时间匹配位置\n核对结果，生成定位副本"),
            "birds": ("鸟种", "只需照片", "本地找鸟、手动标注\n按需勾选懂鸟识别"),
            "combined": ("旅程", "照片＋GPX 轨迹", "一次导入，分步整理\n共享照片与位置匹配结果"),
        }
        accents = {"gps":(GREEN,PALE_GREEN,"Secondary.TButton","匹配照片位置 →"),
                   "birds":(OCHRE,PALE_OCHRE,"BirdTask.TButton","整理照片鸟种 →"),
                   "combined":(BLUE,PALE_BLUE,"JourneyTask.TButton","开始分步整理 →")}
        for index,(mode,(title,_)) in enumerate(TASKS.items()):
            accent,tint,button_style,button_text = accents[mode]
            card = tk.Frame(cards,bg=SURFACE,padx=22,pady=16,highlightbackground=LINE,highlightcolor=LINE,highlightthickness=1)
            card.grid(row=0,column=index,sticky="nsew",padx=(0,16) if index<2 else 0)
            category,requirements,description = descriptions[mode]
            card_heading = tk.Frame(card,bg=SURFACE)
            card_heading.pack(fill="x")
            self._task_icon(card_heading,mode,accent,tint)
            tk.Label(card_heading,text=category,bg=tint,fg=accent,font=(FONT,9),padx=9,pady=3).pack(side="right")
            label(card,title,size=15,bold=True).pack(anchor="w",pady=(8,8))
            label(card,requirements,muted=True,size=9).pack(anchor="w")
            label(card,description,muted=True,justify="left",wraplength=230).pack(anchor="w",pady=(8,12))
            button = ttk.Button(card,text=button_text,style=button_style,
                                command=lambda mode=mode: commands["route"](mode))
            button.pack(fill="x")
            self.task_buttons[mode] = button
            cards.columnconfigure(index,weight=1,uniform="task")
        self.resume_button = ttk.Button(content,text="继续当前任务 →",style="Primary.TButton",command=self.resume)
        self.home_note = label(content,"原照片始终保留。手动标注和本地找鸟免费；懂鸟上传前核对清单。",muted=True,size=9)
        self.home_note.pack(anchor="w",pady=(4,8))
        bar = tk.Frame(self.workspace,bg=INK,padx=20,pady=12)
        bar.pack(fill="x")
        self.home_button = ttk.Button(bar,text="← 任务首页",command=commands["home"],style="Header.TButton")
        self.home_button.pack(side="left",padx=(0,18))
        self.task_title = tk.StringVar()
        tk.Label(bar,textvariable=self.task_title,bg=INK,fg=SURFACE,font=(FONT,13,"bold")).pack(side="left")
        self.folder_button = ttk.Button(bar,text="更换照片…",command=commands["photos"],style="Header.TButton")
        self.folder_button.pack(side="right")
        self.folder_caption = tk.StringVar()
        tk.Label(bar,textvariable=self.folder_caption,bg=INK,fg="#c4cec0",wraplength=400,font=(FONT,9)).pack(side="right",padx=16)
        self.nav = tk.Frame(self.workspace,bg=BACKGROUND,padx=20,pady=10)
        self.nav_buttons = {}
        for stage,caption in STAGES.items():
            button = ttk.Button(self.nav,text=caption,command=lambda stage=stage: commands["route"](self.mode,stage))
            self.nav_buttons[stage] = button
        self.body = tk.Frame(self.workspace,bg=BACKGROUND)
        self.body.pack(fill="both",expand=True)
        self.hosts = {stage:tk.Frame(self.body,bg=BACKGROUND) for stage in STAGES}
        self._build_output(self.hosts["output"])
        photos.trace_add("write",self.update_folder)
        self.update_folder()
        self.show_home()

    @staticmethod
    def _task_icon(parent,mode,accent,tint):
        icon = tk.Canvas(parent,width=48,height=48,bg=SURFACE,highlightthickness=0)
        icon.pack(side="left")
        icon.create_oval(1,1,47,47,fill=tint,outline="")
        if mode=="gps":
            icon.create_oval(15,9,33,27,outline=accent,width=2)
            icon.create_line(16,23,24,37,32,23,fill=accent,width=2)
            icon.create_oval(21,15,27,21,fill=accent,outline="")
        elif mode=="birds":
            icon.create_oval(16,20,34,34,fill=accent,outline="")
            icon.create_oval(26,12,37,23,fill=accent,outline="")
            icon.create_polygon(36,16,42,19,36,21,fill=accent,outline="")
            icon.create_polygon(18,25,8,21,14,33,fill=accent,outline="")
            icon.create_line(19,24,28,29,31,23,smooth=True,fill=tint,width=2)
            icon.create_oval(32,15,34,17,fill=SURFACE,outline="")
            icon.create_line(24,33,24,37,16,37,35,37,fill=accent,width=2)
        else:
            icon.create_line(13,15,33,24,15,35,smooth=True,fill=accent,width=2)
            for x,y in ((13,15),(33,24),(15,35)):
                icon.create_oval(x-3,y-3,x+3,y+3,fill=accent,outline="")

    def resume(self):
        if self.mode:
            self.commands['route'](self.mode,getattr(self,'last_stage',None))

    def update_folder(self,*_):
        path = self.photos.get().strip()
        self.folder_caption.set(Path(path).name if path else "尚未选择照片文件夹")
        self.home_folder.set(path or "尚未选择照片文件夹")
        self.home_folder_entry.xview_moveto(0)
        self.home_folder_button.configure(text="更换照片文件夹…" if path else "选择照片文件夹…")

    def _build_output(self,parent):
        body = tk.Frame(parent,bg=BACKGROUND,padx=36,pady=24)
        body.pack(fill="both",expand=True)
        label(body,"分别保存，随时继续",size=22,bold=True).pack(anchor="w")
        label(body,"定位跳过的照片仍可标注鸟种。鸟种结果保存于本地记录。",muted=True).pack(anchor="w",pady=(8,22))
        self.gps_summary,self.bird_summary = tk.StringVar(),tk.StringVar()
        for title,variable,actions in (
            ("定位副本",self.gps_summary,(("生成定位副本","process"),("打开输出文件夹","open_output"))),
            ("鸟种记录",self.bird_summary,(("导出 CSV / JSON…","export_birds"),)),
        ):
            card = tk.Frame(body,bg=SURFACE,padx=24,pady=22,highlightbackground=LINE,highlightthickness=1)
            card.pack(fill="x",pady=(0,18))
            label(card,title,size=15,bold=True).pack(anchor="w")
            label(card,textvariable=variable,muted=True,wraplength=880,justify="left").pack(anchor="w",pady=(10,14))
            row = tk.Frame(card,bg=SURFACE)
            row.pack(anchor="w")
            for text,key in actions:
                button = ttk.Button(row,text=text,command=self.commands[key],style="Primary.TButton" if key=="process" else "TButton")
                button.pack(side="left",padx=(0,10))
                if key=="process":
                    self.output_process_button = button
        self.output_status = tk.StringVar()
        label(body,textvariable=self.output_status,muted=True,wraplength=900,justify="left").pack(anchor="w",pady=8)

    def show_home(self):
        if self.stage:
            self.last_stage = self.stage
            self.resume_button.configure(text=f"继续：{TASKS[self.mode][0]} →")
            self.resume_button.pack(anchor="w",pady=(0,4),before=self.home_note)
        self.workspace.pack_forget()
        self.home.pack(fill="both",expand=True)
        self.stage = None

    def show(self,mode,stage=None):
        if mode not in TASKS:
            raise ValueError("Unknown task")
        title,allowed = TASKS[mode]
        stage = stage or allowed[0]
        if stage not in allowed:
            raise ValueError("Stage is not part of this task")
        self.mode,self.stage = mode,stage
        self.home.pack_forget()
        self.workspace.pack(fill="both",expand=True)
        self.task_title.set(title)
        self.nav.pack_forget()
        if len(allowed)>1:
            self.nav.pack(fill="x",before=self.body)
        for name,button in self.nav_buttons.items():
            button.pack_forget()
            if name in allowed:
                button.configure(text=(f"{allowed.index(name)+1}  " if len(allowed)>1 else "")+STAGES[name],
                                 style="Secondary.TButton" if name==stage else "TButton")
                button.pack(side="left",padx=(0,8))
        for name,host in self.hosts.items():
            host.pack_forget()
            if name==stage:
                host.pack(fill="both",expand=True)

    def set_busy(self,busy):
        for button in [self.home_button,self.folder_button,self.home_folder_button,self.resume_button,*self.nav_buttons.values(),*self.task_buttons.values()]:
            button.configure(state="disabled" if busy else "normal")
