"""Independent bird workbench: local/manual actions never create an API client."""
from __future__ import annotations
from pathlib import Path
from queue import Queue, Empty
import re
from threading import Thread, Event
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from bird_api import DongniaoClient
from bird_canvas import BirdCanvas
from bird_detection import BirdDetector
from bird_images import discover, load_image
from bird_store import BirdStore
from bird_labels import source_caption
from photo_thumbnails import PhotoThumbnails
from bird_workflow import RecognitionRunner, plan_images, summary
from metadata import ExifTool
from ui import BACKGROUND, SURFACE, INK, MUTED, GREEN, PALE_GREEN, FONT, label


class BirdWorkbench:
    def __init__(self, parent, folder="", *, embedded_parent=None, folder_variable=None,
                 on_state=lambda: None, location_provider=lambda group: "",on_next=None,on_choose=None):
        self.embedded = embedded_parent is not None
        self.on_state,self.location_provider = on_state,location_provider
        self.on_next,self.on_choose = on_next,on_choose
        self.loaded_folder = None
        self.window = tk.Frame(embedded_parent) if self.embedded else tk.Toplevel(parent)
        self.window.configure(bg=BACKGROUND)
        if self.embedded:
            self.window.pack(fill="both",expand=True)
        else:
            self.window.title("ShutterTrail · 鸟种整理")
            width = min(1560, parent.winfo_screenwidth()-60)
            height = min(990, parent.winfo_screenheight()-90)
            self.window.geometry(f"{width}x{height}+30+25")
            self.window.minsize(1180,720)
            self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.events, self.pause = Queue(), Event()
        self.store = None
        self.busy = False
        self.current = None
        self.target_id = None
        self.folder = folder_variable if folder_variable is not None else tk.StringVar(value=folder)
        self.key = tk.StringVar()
        self.filter = tk.StringVar(value="全部")
        self.search = tk.StringVar()
        self.species = tk.StringVar()
        self.budget = tk.StringVar(value="10")
        self.quota_text = tk.StringVar(value="额度：尚未查询")
        self.status = tk.StringVar(value="默认不勾选。浏览、手动标注和本地检测均不消耗额度。")
        self.counts = tk.StringVar(value="尚未导入照片")
        self.details = tk.StringVar(value="照片级标注只记录鸟种，不推断鸟只数。")
        self.context_title = tk.StringVar(value="选择照片后开始标注")
        self.existing_names = tk.StringVar()
        self.location_text = tk.StringVar()
        self.scope = None
        self.photo_caption = tk.StringVar(value="选择照片")
        self.undo_history = []
        self.focus_view = False
        self._thumbnail_after = None
        self._build()
        self.thumbnails = PhotoThumbnails(self.window,self.thumbnail_ready)
        self.search.trace_add("write", lambda *_: self.render())
        self._poll_handle = self.window.after(100, self.poll_events)

    def _button(self, parent, text, command, primary=False):
        widget = ttk.Button(parent, text=text, command=command,
                            style="Primary.TButton" if primary else "Small.TButton")
        widget.pack(side="left", padx=(0,6), pady=3)
        return widget

    def _build(self):
        from bird_layout import build_workbench
        build_workbench(self)

    def choose_folder(self):
        if self.busy:
            return
        path = filedialog.askdirectory(parent=self.window,title="选择鸟种识别照片文件夹")
        if path:
            self.folder.set(path)
            self.import_photos()

    def ensure_loaded(self):
        folder = self.folder.get().strip()
        if folder and folder!=self.loaded_folder and not self.busy:
            self.import_photos()

    def set_combined(self,combined):
        self.next_button.pack_forget()
        if combined:
            self.next_button.pack(side="right",padx=(8,0))

    def settings(self):
        from bird_layout import show_settings
        show_settings(self)

    def schedule_thumbnails(self):
        if not hasattr(self,"thumbnails") or self._thumbnail_after:
            return
        self._thumbnail_after = self.window.after(80,self.load_visible_thumbnails)

    def load_visible_thumbnails(self):
        self._thumbnail_after = None
        if not self.store or self.focus_view:
            return
        visible = [identity for identity in self.table.get_children() if self.table.bbox(identity)]
        for identity in visible:
            bitmap = self.thumbnails.get(identity)
            self.table.item(identity,image=bitmap if bitmap else "")
        self.thumbnails.request([self.store.get(identity) for identity in visible])

    def thumbnail_ready(self,identity,error):
        if identity and self.table.exists(identity):
            bitmap = self.thumbnails.get(identity)
            self.table.item(identity,image=bitmap if bitmap else "")
            if error:
                self.status.set(f"缩略图不可用：{self.store.get(identity)['name']} · {error}")
        if identity is None:
            self.schedule_thumbnails()

    def toggle_focus(self):
        self.focus_view = not self.focus_view
        if self.focus_view:
            self._panel_widths = self.left_panel.winfo_width(),self.right_panel.winfo_width()
            self.body.forget(self.left_panel)
            self.body.forget(self.right_panel)
        else:
            self.body.add(self.left_panel,before=self.center_panel,width=self._panel_widths[0],minsize=280,stretch="never")
            self.body.add(self.right_panel,after=self.center_panel,width=self._panel_widths[1],minsize=250,stretch="never")
            self.schedule_thumbnails()
        self.focus_button.configure(text="恢复侧栏" if self.focus_view else "专注看图")
        self.window.after_idle(self.canvas.fit)

    def navigate_photo(self,step):
        rows = self.table.get_children()
        if not rows:
            return "break"
        index = rows.index(self.current) if self.current in rows else 0
        identity = rows[max(0,min(len(rows)-1,index+step))]
        self.table.selection_set(identity)
        self.table.focus(identity)
        self.table.see(identity)
        self.browse()
        return "break"

    def render_chips(self,names,batch):
        for child in self.label_chips.winfo_children():
            child.destroy()
        if batch:
            self.existing_names.set("追加到所选照片，保留已有鸟种。")
            return
        self.existing_names.set("已保存至本地" if names else "尚未标注鸟种")
        for name in names:
            chip = tk.Frame(self.label_chips,bg=PALE_GREEN)
            chip.pack(fill="x",pady=(0,4))
            remove = ttk.Button(chip,text="×",width=2,style="Chip.TButton",command=lambda name=name: self.remove_label(name))
            remove.pack(side="right")
            remove.configure(state="disabled" if self.busy else "normal")
            label(chip,name,size=10,wraplength=180,justify="left").pack(side="left",padx=8,pady=5)

    def remove_label(self,name):
        if self.busy or not self.store or not self.current or len(self.table.selection())>1:
            return
        self.store.change_label(self.current,name,self.target_id,remove=True)
        self.undo_history.append((self.current,"label",(name,self.target_id)))
        self.species.set("")
        self.status.set("已移除鸟种标签 · 已保存至本地，可撤销")
        self.render()

    def undo_delete(self):
        if self.busy or not self.store or not self.undo_history:
            return "break"
        identity,kind,value = self.undo_history[-1]
        if identity != self.current:
            self.status.set("请回到刚才删除内容的照片，再撤销删除。")
            return "break"
        if kind=="target":
            self.target_id = self.store.restore_target(identity,value)
        else:
            name,target_id = value
            if target_id and not any(t['id']==target_id for t in self.store.get(identity)['targets']):
                self.status.set("该框已合并或移除，无法恢复它的标签。")
                return "break"
            self.store.change_label(identity,name,target_id)
        self.undo_history.pop()
        self.status.set("已撤销删除 · 已保存至本地")
        self.render()
        return "break"

    def annotate_context(self):
        if self.busy:
            return
        identities = list(self.table.selection())
        if len(identities)>1:
            self._annotate(identities)
        elif self.target_id:
            self.annotate_target()
        else:
            self.annotate_photo()

    def update_context(self):
        identities = list(self.table.selection())
        group = self.store.get(self.current) if self.store and self.current else None
        target = next((t for t in group["targets"] if t["id"]==self.target_id),None) if group else None
        batch = len(identities)>1
        scope = (self.current,self.target_id,tuple(identities) if batch else ())
        names = [] if batch or not group else target["manual"] if target else group["labels"]
        if scope!=self.scope:
            self.scope = scope
            self.species.set("")
        number = group['targets'].index(target)+1 if target else None
        self.context_title.set(f"批量标注 · {len(identities)} 张" if batch else f"框 {number} · 人工标注" if target else "整张照片 · 人工标注")
        self.annotate_button.configure(text=f"添加至选中的 {len(identities)} 张" if batch else "保存这个框的鸟种" if target else "保存这张照片的鸟种",
                                       state="normal" if group and not self.busy else "disabled")
        self.render_chips(names,batch)
        self.undo_button.configure(state="normal" if self.undo_history and not self.busy else "disabled")
        self.batch_tools.pack_forget()
        if batch:
            self.batch_tools.pack(fill="x",before=self.table_frame,pady=(0,6))
        self.crop_button.pack_forget()
        self.confirm_button.pack_forget()
        self.targets_section.pack_forget()
        self.suggestions_section.pack_forget()
        if group and group["targets"]:
            self.targets_section.pack(fill="x")
        if target and not batch:
            self.crop_button.configure(state="normal" if group["checked"] and not self.busy else "disabled",
                                       text="识别这个框 · 1 次…" if group["checked"] else "勾选照片后可识别此框")
            self.crop_button.pack(fill="x",pady=(8,0))
            if target["suggestions"]:
                self.suggestions_section.pack(fill="x")
                self.confirm_button.configure(state="disabled" if self.busy else "normal")
                self.confirm_button.pack(fill="x",pady=(6,0))
        checked = sum(g["checked"] for g in self.store.active()) if self.store else 0
        self.upload_button.configure(text=f"识别已勾选 · {checked} 张…",state="normal" if checked and not self.busy else "disabled")
        self.resume_button.pack_forget()
        if self.store and any(j["status"] in {"pending","timeout"} for j in self.store.jobs()):
            self.resume_button.pack(side="left",padx=(0,6))
        if group:
            self.location_text.set(self.location_provider(group) or group.get("location","") or "尚无拍摄位置；仍可标注或识别")

    def _sync_controls(self):
        self.pause_button.pack_forget()
        self.detect_button.configure(state="disabled" if self.busy else "normal")
        if self.busy:
            self.pause_button.pack(side="left",padx=(0,6))
            self.progress.pack(fill="x",pady=(0,8),before=self.footer_actions)
        else:
            self.progress.pack_forget()
        self.update_context()
        self.on_state()

    def work(self, function, kind="done"):
        if self.busy:
            messagebox.showinfo("正在处理","请等待当前操作完成，或暂停新增提交。",parent=self.window)
            return
        self.busy = True
        self.canvas.editable = False
        self.canvas.gesture = None
        self.import_button.configure(state="disabled")
        self.choose_button.configure(state="disabled")
        self.progress.start(15)
        self._sync_controls()
        def worker():
            try:
                self.events.put((kind,function()))
            except Exception as exc:
                self.events.put(("error",str(exc)))
        Thread(target=worker,daemon=True).start()

    def notify(self, text):
        self.events.put(("status",text))

    def import_photos(self):
        if self.busy:
            return
        if not self.folder.get().strip():
            messagebox.showerror("无法导入","请先选择照片文件夹",parent=self.window)
            return
        folder = Path(self.folder.get()).expanduser().resolve()
        if not folder.is_dir():
            messagebox.showerror("无法导入","请选择有效照片文件夹",parent=self.window)
            return
        if self.store and self.loaded_folder!=str(folder):
            self.thumbnails.clear()
            self.undo_history.clear()
            self.store.close()
            self.store = None
            self.loaded_folder = self.current = self.target_id = None
            self.table.delete(*self.table.get_children())
            self.targets.delete(0,"end")
            self.candidates.delete(0,"end")
            self.canvas.image,self.canvas.targets = None,[]
            self.canvas.redraw()
            self.counts.set("正在载入新的照片文件夹")
        def action():
            groups = discover(folder,ExifTool())
            store = BirdStore.for_folder(folder)
            store.import_groups(groups)
            return store
        self._loading_folder = str(folder)
        self.work(action,"imported")

    def filtered(self):
        if not self.store:
            return []
        result = []
        for group in self.store.active():
            manual = bool(group["labels"] or any(t["manual"] for t in group["targets"]))
            mode = self.filter.get()
            if self.search.get().casefold() not in group["name"].casefold():
                continue
            if (mode=="只看已勾选" and not group["checked"] or mode in {"检出鸟","未检出鸟"} and group["detection"]!=mode
                or mode=="人工已标注" and not manual or mode=="待标注" and manual):
                continue
            result.append(group)
        return result

    def render(self):
        if not self.store:
            return
        selected = self.table.selection()
        focus = self.table.focus()
        scroll_position = self.table.yview()[0]
        self.table.delete(*self.table.get_children())
        groups = self.store.active()
        for group in self.filtered():
            manual = bool(group["labels"] or any(t["manual"] for t in group["targets"]))
            has_ai = any(t["suggestions"] for t in group["targets"])
            state = "人工标注" if manual else "AI建议" if has_ai else group.get("ai_status",group["detection"])
            pair = " +RAW" if len(group["files"])>1 else ""
            names = list(dict.fromkeys(group['labels']+[n for t in group['targets'] for n in t['manual']]))
            caption = Path(group['name']).name+pair+"\n"+("、".join(names) if names else state)
            bitmap = self.thumbnails.get(group['id'])
            self.table.insert("","end",iid=group["id"],image=bitmap if bitmap else "",
                              values=("☑" if group["checked"] else "☐",caption,state))
        self.table.selection_set([i for i in selected if self.table.exists(i)])
        if self.table.exists(focus):
            self.table.focus(focus)
        self.table.yview_moveto(scroll_position)
        checked = sum(g["checked"] for g in groups)
        pending = sum(j["status"] in {"pending","timeout"} for j in self.store.jobs())
        self.counts.set(f"{len(groups)} 组 · 已勾选 {checked} · 待查询 {pending}")
        self.names.configure(values=self.store.history())
        self.schedule_thumbnails()
        if self.current:
            self.show_targets()
        else:
            self.update_context()

    def toggle_check(self,event):
        if self.store and self.table.identify_region(event.x,event.y)=="cell" and self.table.identify_column(event.x)=="#1":
            identity = self.table.identify_row(event.y)
            if identity:
                self.store.checked(identity,not self.store.get(identity)["checked"])
                self.render()
            return "break"

    def check_visible(self):
        if self.store:
            for group in self.filtered():
                self.store.checked(group["id"],True)
            self.render()

    def check_detected(self):
        if self.store:
            for group in self.store.active():
                if group["detection"]=="检出鸟":
                    self.store.checked(group["id"],True)
            self.render()

    def uncheck_all(self):
        if self.store:
            for group in self.store.active():
                self.store.checked(group["id"],False)
            self.render()

    def browse(self,event=None):
        identity = self.table.focus()
        if not identity or not self.store or not self.table.exists(identity):
            return
        if identity != self.current:
            try:
                image = load_image(self.store.get(identity))
                self.current, self.target_id = identity, None
                self.canvas.show_image(image)
            except Exception as exc:
                messagebox.showerror("无法读取照片",str(exc),parent=self.window)
                return
        rows = self.table.get_children()
        self.photo_caption.set(f"{rows.index(identity)+1} / {len(rows)} · {Path(self.store.get(identity)['name']).name}")
        self.show_targets()

    def show_targets(self):
        group = self.store.get(self.current)
        if self.target_id not in {t["id"] for t in group["targets"]}:
            self.target_id = None
        self.canvas.targets = group["targets"]
        self.canvas.selected_id = self.target_id
        self.targets.delete(0,"end")
        for index,target in enumerate(group["targets"]):
            text = " / ".join(target["manual"]) or ("AI建议" if target["suggestions"] else "待标注")
            self.targets.insert("end",f"{index+1}. {source_caption(target)} · {text}")
            if target["id"]==self.target_id:
                self.targets.selection_set(index)
        self.candidate_values = []
        self.candidates.delete(0,"end")
        target = next((t for t in group["targets"] if t["id"]==self.target_id),None)
        if target:
            for suggestion in target["suggestions"]:
                for candidate in suggestion["candidates"]:
                    self.candidate_values.append(candidate)
                    self.candidates.insert("end",f"{candidate['name'].split('|')[0]}  {candidate['confidence']:g}%")
        self.details.set(("框来源："+source_caption(target)+(" · 人工已确认" if target["manual"] else " · 待人工确认")
                          if target else group["detection"]+f" · {len(group['targets'])} 个候选框")+
                         "\n照片级标注不推断鸟只数。")
        self.canvas.redraw()
        self.update_context()

    def select_target(self,identity):
        if self.current and identity and len(self.table.selection())>1:
            self.table.selection_set(self.current)
        self.target_id = identity
        if self.current:
            self.show_targets()

    def target_list_select(self,event=None):
        if self.current and self.targets.curselection():
            group = self.store.get(self.current)
            self.select_target(group["targets"][self.targets.curselection()[0]]["id"])

    def box_changed(self,identity,box):
        if self.current:
            self.target_id = self.store.target(self.current,box,identity)
            self.show_targets()

    def delete_box(self,identity=None):
        identity = identity or self.target_id
        if not self.busy and self.current and identity:
            target = next((t for t in self.store.get(self.current)['targets'] if t['id']==identity),None)
            if target:
                if not hasattr(self,"undo_history"):
                    self.undo_history = []
                self.undo_history.append((self.current,"target",target))
            self.store.delete_target(self.current,identity)
            if self.target_id == identity:
                self.target_id = None
            self.show_targets()
            self.status.set("已删除此框 · 已保存至本地，可撤销；重复筛查不会恢复它。")
        return "break"

    def merge_boxes(self):
        if not self.busy and self.current:
            aliases = self.store.merge_targets(self.current)
            self.target_id = aliases.get(self.target_id,self.target_id)
            self.show_targets()
            self.status.set(f"已合并 {len(aliases)} 个重叠框；人工标注和 AI 候选已保留 · 零 API 请求")

    def _annotate(self,identities,target=None):
        if not identities:
            return
        try:
            names = re.split(r"[,，、;；\n]+",self.species.get())
            if target:
                existing = next(t for t in self.store.get(identities[0])['targets'] if t['id']==target)['manual']
                if not any(n.strip() for n in names):
                    raise ValueError("请填写至少一个鸟种名称")
                names = existing+names
            self.store.annotate(identities,names,target)
            self.species.set("")
            self.status.set(f"已人工标注 {len(identities)} 组 · 已保存至本地")
            self.render()
        except ValueError as exc:
            messagebox.showerror("无法标注",str(exc),parent=self.window)

    def annotate_photo(self):
        self._annotate([self.current] if self.current else [])

    def annotate_batch(self):
        self._annotate(list(self.table.selection()))

    def annotate_target(self):
        if self.current and self.target_id:
            self._annotate([self.current],self.target_id)

    def confirm_candidate(self):
        if self.target_id and self.candidates.curselection():
            candidate = self.candidate_values[self.candidates.curselection()[0]]
            group = self.store.get(self.current)
            target = next(t for t in group["targets"] if t["id"]==self.target_id)
            self.store.annotate([self.current],target["manual"]+[candidate["name"].split("|")[0]],self.target_id)
            self.render()

    def detect(self):
        if not self.store:
            return
        groups = self.filtered()
        self.pause.clear()
        def action():
            detector = BirdDetector()
            count = 0
            for index,group in enumerate(groups,1):
                if self.pause.is_set():
                    break
                self.notify(f"本地找鸟 {index} / {len(groups)}："+group["name"])
                self.store.detection(group["id"],detector.detect(load_image(group)))
                count += 1
            return f"本地筛查完成：{count} 组 · 未上传任何图片"
        self.work(action)

    def query_quota(self):
        try:
            client = DongniaoClient(self.key.get())
        except ValueError as exc:
            messagebox.showinfo("查询额度",str(exc),parent=self.window)
            return
        self.work(client.quota,"quota")

    def preflight(self,crop):
        if not self.store or self.busy:
            return
        crops = None
        if crop:
            if not self.current or not self.target_id or not self.store.get(self.current)["checked"]:
                messagebox.showinfo("框选补识别","请先勾选当前照片，并选择一个框。",parent=self.window)
                return
            target = next(t for t in self.store.get(self.current)["targets"] if t["id"]==self.target_id)
            crops = {self.current:[target["box"]]}
        key = self.key.get()
        def action():
            plans = plan_images(self.store,crops,self.notify)
            totals = summary(plans)
            quota = DongniaoClient(key).quota() if key and totals["new"] else None
            return plans,totals,quota
        self.work(action,"preflight")

    def show_preflight(self,payload):
        plans,totals,quota = payload
        if not plans:
            messagebox.showinfo("上传清单","请先在照片列表的云端列勾选需要识别的图片。",parent=self.window)
            return
        dialog = tk.Toplevel(self.window)
        dialog.title("确认上传清单 · 包括筛选隐藏的已勾选照片")
        dialog.geometry("740x530")
        dialog.configure(bg=SURFACE)
        dialog.transient(self.window)
        dialog.grab_set()
        remaining = str(quota["remaining"]) if quota else "未查询（缺少 key 或无需新增提交）"
        text = (f"照片组 {totals['groups']} · 裁剪 {totals['crops']} · 缓存 {totals['cached']}\n"
                f"待新增 {totals['new']} 次 · 本批最多 {self.budget.get()} 次 · 平台剩余 {remaining}\n"
                f"已有待查询 {totals['pending']} · 不确定 / 失败 {totals['uncertain']}（不会重传）")
        label(dialog,text,justify="left",wraplength=695).pack(anchor="w",padx=20,pady=18)
        if (totals["new"] or totals["pending"]) and not self.key.get():
            key_row = tk.Frame(dialog,bg=SURFACE)
            key_row.pack(fill="x",padx=20,pady=(0,12))
            label(key_row,"懂鸟 API key（仅本次运行）").pack(side="left",padx=(0,10))
            ttk.Entry(key_row,textvariable=self.key,show="●").pack(side="left",fill="x",expand=True)
        listing = tk.Text(dialog,wrap="word",height=12,font=(FONT,10),relief="flat",bg="#f5f8f5")
        listing.pack(fill="both",expand=True,padx=20)
        for plan in plans:
            state = "缓存" if plan.cached else plan.job["status"]
            listing.insert("end",f"{plan.name}  ·  {'裁剪' if plan.crop else '整图'}  ·  {state}\n")
        listing.configure(state="disabled")
        row = tk.Frame(dialog,bg=SURFACE)
        row.pack(fill="x",padx=20,pady=16)
        def start():
            key = self.key.get()
            if (totals["new"] or totals["pending"]) and not key:
                messagebox.showinfo("需要 API key","仅云端提交或查询需要 key。可取消后继续手动标注。",parent=dialog)
                return
            budget = int(self.budget.get())
            dialog.destroy()
            self.pause.clear()
            client = DongniaoClient(key) if key else None
            self.work(lambda: RecognitionRunner(self.store,client,self.pause,self.notify).run(plans,budget),"recognized")
        self._button(row,"开始处理此清单",start,True)
        self._button(row,"取消",dialog.destroy)

    def resume(self):
        if not self.store or self.busy:
            return
        try:
            client = DongniaoClient(self.key.get())
        except ValueError as exc:
            messagebox.showinfo("继续查询",str(exc),parent=self.window)
            return
        def action():
            RecognitionRunner(self.store,client,notify=self.notify).resume_queries()
            return "已有任务查询结束；未新增图片提交"
        self.work(action)

    def export(self):
        if not self.store:
            return
        folder = filedialog.askdirectory(parent=self.window,title="选择 CSV / JSON 导出文件夹",
                                         initialdir=str(self.store.path.parent))
        if folder:
            try:
                paths = self.store.export(Path(folder))
                self.status.set("已导出："+paths[0].name+" / "+paths[1].name)
            except OSError as exc:
                messagebox.showerror("导出失败",str(exc),parent=self.window)

    def poll_events(self):
        try:
            while True:
                kind,value = self.events.get_nowait()
                if kind=="status":
                    self.status.set(value)
                    continue
                self.busy = False
                self.canvas.editable = True
                self.progress.stop()
                self.import_button.configure(state="normal")
                self.choose_button.configure(state="normal")
                if kind=="imported":
                    self.thumbnails.clear()
                    self.undo_history.clear()
                    if self.store:
                        self.store.close()
                    self.store = value
                    self.loaded_folder = self._loading_folder
                    self.current = None
                    self.target_id = None
                    self.canvas.image = None
                    self.canvas.targets = []
                    self.canvas.redraw()
                    self.status.set("已载入本地记录；新照片默认不勾选。")
                    self.render()
                    children = self.table.get_children()
                    if children:
                        self.table.selection_set(children[0])
                        self.table.focus(children[0])
                        self.browse()
                elif kind=="preflight":
                    self.show_preflight(value)
                elif kind=="quota":
                    self.quota_text.set(f"图片额度：剩余 {value['remaining']} / 总量 {value.get('total','—')}")
                elif kind=="recognized":
                    self.status.set(f"本批提交 {value['submitted']} · 缓存复用 {value['cached']} · 留待下批 {value['deferred']}")
                    self.render()
                elif kind=="error":
                    self.status.set("操作失败："+value)
                    messagebox.showerror("操作失败",value,parent=self.window)
                    self.render()
                else:
                    self.status.set(str(value))
                    self.render()
                self._sync_controls()
        except Empty:
            pass
        if self.window.winfo_exists():
            self._poll_handle = self.window.after(100,self.poll_events)

    def close(self):
        if self.busy:
            self.pause.set()
            messagebox.showinfo("正在处理","已暂停新增提交。请等待当前操作或已有任务查询结束后关闭。",parent=self.window)
            return False
        self.key.set("")
        self.thumbnails.close()
        if self._thumbnail_after:
            self.window.after_cancel(self._thumbnail_after)
        self.window.after_cancel(self._poll_handle)
        if self.store:
            self.store.close()
        self.window.destroy()
        return True
