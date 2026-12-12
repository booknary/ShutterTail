"""ShutterTrail desktop application."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox

from metadata import ExifTool, PHOTO_SUFFIXES
from matching_options import CITY_TIMEZONES, DEFAULT_CITY, DEFAULT_SPEED_MODE, SPEED_PRESETS, timezone_label
from photo_workflow import Preview, Settings, create_preview, parse_timezone, process_preview
from ui import WorkspaceUI, configure_theme
from task_shell import TaskShell
from photo_thumbnails import PhotoThumbnails


def suggested_paths() -> tuple[str, list[Path], str]:
    executable_root = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    candidates = [executable_root, executable_root.parent, Path.cwd()]
    for root in candidates:
        gpx_files = sorted(root.glob("*.gpx"))
        photo_folders = [folder for folder in root.iterdir() if folder.is_dir()
                         and "_geotagged_" not in folder.name.lower()
                         and not folder.name.lower().startswith("verification_")
                         and any(p.suffix.lower() in PHOTO_SUFFIXES
                                 for p in folder.iterdir() if p.is_file())]
        if gpx_files and photo_folders:
            photos = photo_folders[0]
            output = root / f"{photos.name}_geotagged_{datetime.now():%Y%m%d_%H%M%S}"
            return str(photos), gpx_files, str(output)
    return "", [], ""


class ShutterTrailApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("ShutterTrail · 照片与鸟种整理")
        asset_root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        icon = asset_root / "assets" / "shuttertrail.ico"
        if icon.is_file():
            self.root.iconbitmap(str(icon))
        width = min(1440, root.winfo_screenwidth() - 80)
        height = min(960, root.winfo_screenheight() - 90)
        self.root.geometry(f"{width}x{height}+40+25")
        self.root.minsize(1180, 680)
        self.events: Queue[tuple] = Queue()
        self.preview: Preview | None = None
        self.preview_signature: tuple | None = None
        self.busy = False
        self.bird_workbench = None
        photos, self.gpx_paths, output = suggested_paths()
        self.photos_var = tk.StringVar(value=photos)
        self.output_var = tk.StringVar(value=output)
        self.timezone_var = tk.StringVar(value=DEFAULT_CITY)
        self.offset_var = tk.StringVar(value="0")
        self.speed_var = tk.StringVar(value=DEFAULT_SPEED_MODE)
        self.max_delta_var = tk.StringVar(value="60")
        self.filter_var = tk.StringVar(value="全部")
        self.search_var = tk.StringVar()
        self.outcomes: dict[int, str] = {}
        self.status_var = tk.StringVar(value="选择照片，添加一条或多条 GPX，预览后写入新副本。")
        self._build_ui()
        self.detail_thumbnails = PhotoThumbnails(root,self._detail_thumbnail_ready,size=(108,76),limit=24)
        self._detail_group = None
        self._refresh_track_list()
        for variable in (self.photos_var, self.output_var, self.timezone_var, self.offset_var,
                         self.speed_var, self.max_delta_var):
            variable.trace_add("write", self._invalidate_preview)
        self.search_var.trace_add("write", lambda *_: self._render_table())
        self.root.after(100, self._poll_events)
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _build_ui(self) -> None:
        configure_theme(self.root)
        self.shell = TaskShell(self.root,self.photos_var,{
            "route":self._route,"home":self._show_home,"photos":self._choose_photos,
            "process":self._start_process,"open_output":self._open_output,"export_birds":self._export_birds})
        self.ui = WorkspaceUI(self.shell.hosts["gps"], {
            "photos": self.photos_var, "output": self.output_var, "timezone": self.timezone_var,
            "offset": self.offset_var, "speed": self.speed_var, "delta": self.max_delta_var,
            "status": self.status_var, "filter": self.filter_var, "search": self.search_var,
        }, {"photos": self._choose_photos, "output": self._choose_output,
            "add_tracks": self._choose_gpx, "remove_tracks": self._remove_tracks,
            "preview": self._start_preview, "process": self._start_process,
            "open_output": self._open_output, "filter": self._render_table,
            "selection": self._show_selection, "birds": self._open_birds,
            "next":lambda: self._route("combined","birds")},embedded=True)
        self.table = self.ui.table
        self.log = self.ui.log
        self.progress_bar = self.ui.progress_bar
        self.preview_button = self.ui.preview_button
        self.process_button = self.ui.process_button

    def _open_birds(self) -> None:
        self._route("combined" if self.shell.mode=="combined" else "birds","birds")

    def _any_busy(self):
        return self.busy or bool(self.bird_workbench and self.bird_workbench.busy)

    def _show_home(self):
        if not self._any_busy():
            self.shell.show_home()

    def _route(self,mode,stage=None):
        if self._any_busy():
            return
        self.shell.show(mode,stage)
        self.ui.set_combined(mode=="combined")
        if self.shell.stage=="birds":
            if self.bird_workbench is None:
                from bird_ui import BirdWorkbench
                self.bird_workbench = BirdWorkbench(self.root,embedded_parent=self.shell.hosts["birds"],
                    folder_variable=self.photos_var,on_state=self._bird_state_changed,location_provider=self._bird_location,
                    on_next=lambda: self._route("combined","output"),on_choose=self._choose_photos)
            self.bird_workbench.set_combined(mode=="combined")
            self.bird_workbench.ensure_loaded()
        self._refresh_output()

    def _bird_state_changed(self):
        self.shell.set_busy(self._any_busy())
        self._refresh_output()

    def _bird_location(self,group):
        if self.preview is None:
            return ""
        entry = next((e for e in self.preview.entries if str(e.source) in group["files"] and e.position),None)
        if entry is None:
            return ""
        position = entry.position
        written = self.outcomes.get(self.preview.entries.index(entry))=="完成"
        return ("已生成定位副本：\n" if written else "轨迹预览位置（未写入原片）：\n")+f"{position.latitude:.6f}, {position.longitude:.6f}"

    def _refresh_output(self):
        if not hasattr(self,"shell"):
            return
        matched = sum(e.position is not None for e in self.preview.entries) if self.preview else 0
        written = sum(value=="完成" for value in self.outcomes.values())
        self.shell.gps_summary.set(f"可定位 {matched} 个文件 · 已生成 {written} 份副本\n输出：{self.output_var.get() or '尚未选择'}")
        self.shell.output_process_button.configure(state="normal" if self.preview and matched and not self._any_busy() and not self.outcomes else "disabled")
        self.shell.output_status.set(self.status_var.get())
        birds = self.bird_workbench
        if birds and birds.store and birds.loaded_folder==self.photos_var.get().strip() and not birds.busy:
            groups = birds.store.active()
            annotated = sum(bool(g["labels"] or any(t["manual"] for t in g["targets"])) for g in groups)
            self.shell.bird_summary.set(f"{len(groups)} 组照片 · {annotated} 组已有人工标注\n本地记录：{birds.store.path}")
        else:
            self.shell.bird_summary.set("进入鸟种整理载入照片后，可导出已有标注与 AI 建议。")

    def _export_birds(self):
        birds = self.bird_workbench
        if birds and birds.store and birds.loaded_folder==self.photos_var.get().strip() and not birds.busy:
            birds.export()
        else:
            messagebox.showinfo("鸟种记录","请先进入鸟种整理并载入当前照片。",parent=self.root)

    def _choose_photos(self) -> None:
        if self._any_busy():
            return
        chosen = filedialog.askdirectory(title="选择照片文件夹", initialdir=self.photos_var.get() or None)
        if chosen:
            self.photos_var.set(chosen)
            folder = Path(chosen)
            self.output_var.set(str(folder.with_name(f"{folder.name}_geotagged_{datetime.now():%Y%m%d_%H%M%S}")))
            if self.shell.stage=="birds":
                self.bird_workbench.ensure_loaded()

    def _choose_gpx(self) -> None:
        chosen = filedialog.askopenfilenames(title="添加 GPX 轨迹（可多选，可分次添加）",
                                             filetypes=[("GPX 轨迹", "*.gpx"), ("所有文件", "*.*")])
        if chosen:
            self.gpx_paths = list(dict.fromkeys([path.resolve() for path in self.gpx_paths] +
                                               [Path(path).resolve() for path in chosen]))
            self._refresh_track_list()
            self._invalidate_preview()

    def _remove_tracks(self) -> None:
        for index in reversed(self.ui.track_list.curselection()):
            del self.gpx_paths[index]
        self._refresh_track_list()
        self._invalidate_preview()

    def _refresh_track_list(self) -> None:
        self.ui.track_list.delete(0, "end")
        for path in self.gpx_paths:
            self.ui.track_list.insert("end", path.name)
        self.ui.track_hint.set(f"已添加 {len(self.gpx_paths)} 条 · 支持中断轨迹和跨天记录")
        self.ui.count_vars[1].set(str(len(self.gpx_paths)))

    def _invalidate_preview(self, *_args) -> None:
        if self.busy:
            return
        self.preview = None
        self.preview_signature = None
        self.outcomes.clear()
        self._detail_group = None
        self.ui.detail_image.configure(image="",text="")
        self.ui.detail_image.pack_forget()
        self.table.delete(*self.table.get_children())
        self.ui.show_empty(True)
        self.ui.track_table.delete(*self.ui.track_table.get_children())
        for index in (0, 2, 3):
            self.ui.count_vars[index].set("—")
        self.ui.result_hint.set("设置已更新，预览后查看照片的匹配结果。")
        self.ui.detail_var.set("选中一张照片，查看对应轨迹点的时间、坐标和海拔。")
        self.status_var.set("输入或设置已更新，请点击预览匹配。")
        self.process_button.configure(state="disabled")
        self.process_button.configure(text="生成定位副本")
        self._refresh_output()

    def _open_output(self) -> None:
        path = Path(self.output_var.get()).resolve()
        if not path.is_dir():
            messagebox.showinfo("输出文件夹", "写入新副本后，即可打开输出文件夹。")
            return
        try:
            os.startfile(path)
        except OSError as exc:
            messagebox.showerror("无法打开输出文件夹", str(exc))

    def _choose_output(self) -> None:
        chosen = filedialog.askdirectory(title="选择已有输出文件夹；也可以直接输入新路径")
        if chosen:
            self.output_var.set(chosen)

    def _settings(self) -> Settings:
        if not self.photos_var.get().strip() or not self.gpx_paths:
            raise ValueError("请选择照片文件夹，并添加至少一条 GPX 轨迹")
        city = CITY_TIMEZONES.get(self.timezone_var.get())
        speed = SPEED_PRESETS.get(self.speed_var.get())
        if city is None or speed is None:
            raise ValueError("请从下拉菜单中选择照片时区和速度档位")
        try:
            settings = Settings(
                Path(self.photos_var.get().strip()),
                tuple(self.gpx_paths),
                Path(self.output_var.get().strip()),
                city,
                float(self.offset_var.get().strip()),
                speed,
                float(self.max_delta_var.get().strip()),
            )
        except ValueError as exc:
            raise ValueError("相机偏移和最大时间差必须填写数字") from exc
        if not self.output_var.get().strip():
            raise ValueError("请选择输出文件夹")
        parse_timezone(settings.default_timezone)
        return settings

    def _signature(self, settings: Settings) -> tuple:
        return (str(settings.photos.resolve()), tuple(str(path) for path in settings.gpx_files),
                str(settings.output.resolve()), settings.default_timezone,
                settings.camera_ahead_seconds, settings.speed_limit_mps,
                settings.max_delta_seconds)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.ui.set_inputs_enabled(not busy)
        self.preview_button.configure(state="disabled" if busy else "normal")
        self.process_button.configure(state="disabled" if busy or self.preview is None else "normal")
        self.shell.set_busy(self._any_busy())
        self._refresh_output()

    def _start_preview(self) -> None:
        try:
            settings = self._settings()
        except ValueError as exc:
            messagebox.showerror("输入无效", str(exc))
            return
        self.preview = None
        self.preview_signature = None
        self.outcomes.clear()
        self.table.delete(*self.table.get_children())
        self.ui.track_table.delete(*self.ui.track_table.get_children())
        for index in (0, 2, 3):
            self.ui.count_vars[index].set("—")
        self.progress_bar["value"] = 0
        self.progress_bar.configure(mode="indeterminate")
        self.progress_bar.start(15)
        self.status_var.set("正在读取轨迹和照片…")
        self.ui.show_empty(True, "正在读取照片与轨迹…")
        self._set_busy(True)

        def worker() -> None:
            try:
                tool = ExifTool()
                result = create_preview(settings, tool, lambda text: self.events.put(("status", text)))
                self.events.put(("preview", result))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        Thread(target=worker, daemon=True).start()

    def _start_process(self) -> None:
        if self.preview is None:
            return
        try:
            settings = self._settings()
        except ValueError as exc:
            messagebox.showerror("输入无效", str(exc))
            return
        if self._signature(settings) != self.preview_signature:
            messagebox.showwarning("需要重新预览", "输入、输出或匹配设置已变化，请先重新预览。")
            return
        preview = self.preview
        self._set_busy(True)
        self.progress_bar.configure(maximum=len(preview.entries), value=0)
        self.status_var.set("正在验证并写入新副本…")

        def worker() -> None:
            try:
                result = process_preview(
                    preview, ExifTool(),
                    lambda index, total, entry, status: self.events.put(("progress", index, total, entry, status)),
                )
                self.events.put(("complete", result))
            except Exception as exc:
                self.events.put(("error", str(exc)))

        Thread(target=worker, daemon=True).start()

    def _show_preview(self, preview: Preview) -> None:
        self.preview = preview
        self.preview_signature = self._signature(preview.settings)
        display_zone = parse_timezone(preview.settings.default_timezone)
        self.progress_bar.stop()
        self.progress_bar.configure(mode="determinate", value=0)
        self._render_table()
        matched = sum(entry.position is not None for entry in preview.entries)
        for variable, value in zip(self.ui.count_vars, (len(preview.entries), len(preview.track.sources),
                                                       matched, len(preview.entries) - matched)):
            variable.set(str(value))
        for index, source in enumerate(preview.track.sources):
            summary = source.track.summary
            note = f"午夜修正 {summary.midnight_fixed_count} · 漂移 {summary.spike_count} · 可疑 {summary.suspect_count}"
            excluded = summary.original_count - len(source.track.points)
            self.ui.track_table.insert("", "end", iid=str(index), values=(
                source.path.name, source.begin.astimezone(display_zone).strftime("%Y-%m-%d %H:%M:%S"),
                source.end.astimezone(display_zone).strftime("%Y-%m-%d %H:%M:%S"),
                len(source.track.points), excluded, note))
            self._append_log(f"轨迹 {source.path.name}：正常 {len(source.track.points)} / {summary.original_count} 点；{note}")
        summary = preview.track.summary
        self.ui.result_hint.set(f"{preview.track.point_count} 个正常轨迹点 · 每张照片独立匹配 · 原照片保持不动")
        self.ui.time_hint.set(f"时间显示：{timezone_label(preview.settings.default_timezone)}，按日期调整夏令时；已应用相机偏移")
        self.status_var.set(f"预览完成：{matched} 张可写入，{len(preview.entries) - matched} 张跳过。\n"
                            f"轨迹点 {summary.original_count} 个，午夜时间修正 {summary.midnight_fixed_count} 个。")
        self._set_busy(False)
        self.process_button.configure(text=f"生成 {matched} 份定位副本")
        if not matched:
            self.process_button.configure(state="disabled")

    def _row_values(self, index: int) -> tuple:
        entry = self.preview.entries[index]
        zone = parse_timezone(self.preview.settings.default_timezone)
        capture = entry.capture_utc.astimezone(zone).strftime("%m-%d %H:%M:%S.%f")[:-3] if entry.capture_utc else "—"
        position = entry.position
        return (str(entry.relative), capture, Path(position.source).name if position else "—",
                f"{position.delta_seconds:.3f}" if position else "—",
                f"{position.latitude:.7f}, {position.longitude:.7f}" if position else "—",
                self.outcomes.get(index, entry.status))

    def _row_tags(self, index: int) -> tuple:
        entry = self.preview.entries[index]
        outcome = self.outcomes.get(index, "")
        tag = "failed" if outcome.startswith("失败") else "complete" if outcome == "完成" else (
            "ready" if entry.position else "skip")
        return (tag, "stripe") if index % 2 else (tag,)

    def _render_table(self) -> None:
        if self.preview is None:
            return
        selected = self.table.selection()
        self.table.delete(*self.table.get_children())
        mode, query = self.filter_var.get(), self.search_var.get().strip().casefold()
        for index, entry in enumerate(self.preview.entries):
            if query and query not in str(entry.relative).casefold():
                continue
            if (mode == "已匹配" and entry.position is None
                    or mode == "已跳过" and entry.position is not None
                    or mode == "失败" and not self.outcomes.get(index, "").startswith("失败")):
                continue
            self.table.insert("", "end", iid=str(index), values=self._row_values(index), tags=self._row_tags(index))
        if selected and self.table.exists(selected[0]):
            self.table.selection_set(selected[0])
        self.ui.show_empty(not self.table.get_children(), "没有符合筛选条件的照片")

    def _show_selection(self, _event=None) -> None:
        if self.preview is None or not self.table.selection():
            return
        index = int(self.table.selection()[0])
        entry = self.preview.entries[index]
        try:
            stat = entry.source.stat()
            identity = f"{entry.source}:{stat.st_size}:{stat.st_mtime_ns}"
            self._detail_group = dict(id=identity,source=str(entry.source),
                                      signatures=[(str(entry.source),stat.st_size,stat.st_mtime_ns)])
            self._detail_thumbnail_ready(identity,None)
        except OSError as exc:
            self._detail_group = None
            self.ui.detail_image.configure(image="",text="预览不可用")
            self.status_var.set(f"无法读取照片预览：{exc}")
        if entry.position is None:
            self.ui.detail_var.set(f"{entry.relative}\n{self.outcomes.get(index, entry.status)}")
            return
        position = entry.position
        zone = parse_timezone(self.preview.settings.default_timezone)
        time = position.time.astimezone(zone).strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        elevation = f"{position.altitude:.2f} m" if position.altitude is not None else "无记录"
        self.ui.detail_var.set(f"{entry.relative}  ·  海拔 {elevation}\n"
                               f"轨迹点时间 {time}  ·  {'等距两点的中点' if position.midpoint else '最近正常轨迹点'}\n"
                               f"相差 {position.delta_seconds:.3f} 秒 · {position.latitude:.6f}, {position.longitude:.6f}\n"
                               f"来源：{Path(position.source).name}")

    def _detail_thumbnail_ready(self,identity,error):
        group = self._detail_group
        if group is None or identity not in (None,group['id']):
            return
        bitmap = self.detail_thumbnails.get(group['id'])
        error = error or self.detail_thumbnails.errors.get(group['id'])
        self.ui.detail_image.configure(image=bitmap if bitmap else "",text="" if bitmap else "预览不可用" if error else "载入预览…")
        self.ui.detail_image.pack(side="right",padx=(12,0))
        if error:
            self.status_var.set(f"缩略图不可用：{Path(group['source']).name} · {error}")
        self.detail_thumbnails.request([group])

    def _append_log(self, line: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", line + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                kind = event[0]
                if kind == "status":
                    self.status_var.set(event[1])
                elif kind == "preview":
                    self._show_preview(event[1])
                elif kind == "progress":
                    _, index, total, entry, status = event
                    self.progress_bar["value"] = index
                    self.status_var.set(f"正在处理 {index}/{total}：{entry.relative}")
                    self.outcomes[index - 1] = status
                    if self.table.exists(str(index - 1)):
                        self.table.item(str(index - 1), values=self._row_values(index - 1), tags=self._row_tags(index - 1))
                    self._append_log(f"{index}/{total} {entry.relative} — {status}")
                elif kind == "complete":
                    written, skipped, failed = event[1]
                    self.status_var.set(f"处理完成：写入 {written}，跳过 {skipped}，失败 {failed}。\n结果已保存在输出文件夹。")
                    self.ui.result_hint.set(f"处理完成 · 成功 {written} · 跳过 {skipped} · 失败 {failed}")
                    self._render_table()
                    self._set_busy(False)
                    self.process_button.configure(state="disabled")
                    messagebox.showinfo("处理完成", self.status_var.get())
                elif kind == "error":
                    self.progress_bar.stop()
                    self.progress_bar.configure(mode="determinate", value=0)
                    self._set_busy(False)
                    self.status_var.set("操作失败：" + event[1])
                    self._append_log("错误：" + event[1])
                    messagebox.showerror("操作失败", event[1])
                self._refresh_output()
        except Empty:
            pass
        self.root.after(100, self._poll_events)

    def _close(self) -> None:
        if self.busy:
            messagebox.showwarning("正在处理", "请等待当前预览或写入操作完成后再关闭。")
            return
        if self.bird_workbench and self.bird_workbench.window.winfo_exists():
            if not self.bird_workbench.close():
                return
        self.detail_thumbnails.close()
        self.root.destroy()


def main() -> None:
    if len(sys.argv) == 4 and sys.argv[1] == "--self-check":
        from release_verification import run
        raise SystemExit(0 if run(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()) else 1)
    root = tk.Tk()
    ShutterTrailApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
