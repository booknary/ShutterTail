"""WebView2 desktop entry. No web server or remote frontend resources are needed."""
from __future__ import annotations

import base64
import json
import os
import sqlite3
from pathlib import Path
from io import BytesIO
import sys
import detector_model
import tempfile
import shutil
from threading import Thread

ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(ROOT / "vendor" / "webview_deps"))

from desktop_backend import DesktopBackend


class Bridge:
    def __init__(self, backend):
        self._backend = backend
        self._window = None
        self._inactive = False
        self._listening = False
        self._frontend_loaded = False
        self._ui_ready = False

    def call(self, action, payload=None):
        """Only this whitelisted command interface is exposed to JavaScript."""
        p = payload or {}
        b = self._backend
        try:
            actions = {
                "state": lambda: b.snapshot(p.get("since")),
                "library_groups": b.library_groups,
                "library_query": lambda: b.library_query(p),
                "photo_detail": lambda: b.photo_detail(p['id']),
                "refresh_library": lambda: b.refresh_library(bool(p.get('full'))),
                "relink_choose": lambda: self._relink_choose(p['old']),
                "relink_library": lambda: b.relink_library(p['old'], p['folder'], True),
                "organize": lambda: b.organize(p['ids'], p.get('rating'), p.get('favorite')),
                "review_ack": lambda: b.acknowledge_review(p['id']),
                "albums": lambda: b.albums(p.get('operation','list'), p.get('name',''), p.get('filters'), p.get('id')),
                "observations": lambda: b.observation_summary(p),
                "observations_export": lambda: self._export_observations(p),
                "lightroom_status": lambda: b.lightroom_status(p.get('automatic')),
                "poll_lightroom": b.poll_lightroom,
                "record_tools": lambda: b.record_tools(p.get("operation", "list"), p.get("name")),
                "undo_gps": lambda: b.undo_gps(p["batch"]),
                "cache_tools": lambda: b.cache_tools(bool(p.get("clear"))),
                "calibrate": lambda: b.calibrate(p["id"], p["reference"]),
                "sync_lightroom": b.sync_lightroom,
                "plugin_export": self._export_plugin,
                "appearance": lambda: b.set_appearance(p["value"]),
                "export_options": lambda: b.export_options(p),
                "ready": self._ready,
                "frontend_ready": self._frontend_ready,
                "display_scale": lambda: b.diagnostic(f"WebView2 显示像素比 {float(p['ratio']):g}"),
                "image": lambda: b.image(p["id"], p.get("kind", "view")),
                "configure": lambda: b.configure(p),
                "open_recent": lambda: self._open_recent(p["folder"]),
                "track_view": lambda: b.set_track_view(p["folder"], p["show"], p["hidden"]),
                "log_folder": self._log_folder,
                "ui_error": lambda: b.diagnostic("界面异常 · " + str(p.get("message", ""))[:1000], error=True),
                "open_birds": b.open_birds,
                "map_tracks": b.load_map_tracks,
                "map_tile": lambda: b.map_tile(p["z"], p["x"], p["y"], p.get("provider", "street")),
                "clipboard": lambda: self._copy_text(p["text"]),
                "map_export": lambda: self._map_export(p),
                "map_capture": lambda: self._map_capture(p),
                "map_capture_export": lambda: self._map_capture_export(p),
                "export_history": lambda: self._backend.export_history(p["id"]),
                "presence": lambda: b.presence(p["ids"], p["value"]),
                "preview": b.preview_gps,
                "write": lambda: b.write_gps(p.get("write_scope", "jpeg"), selection=p),
                "checked": lambda: b.checked(p["ids"], p["value"]),
                "annotate": lambda: b.annotate(p["ids"], p["names"], p.get("target")),
                "box": lambda: b.box(p["id"], p["box"], p.get("target")),
                "remove": lambda: b.remove(p["id"], p.get("target"), p.get("name")),
                "undo": b.undo,
                "model_available": detector_model.available,
                "detect": lambda: b.detect(download=p.get("download") is True),
                "key": lambda: b.set_key(p["value"]),
                "quota": b.query_quota,
                "prepare": lambda: b.prepare(p.get("id"), p.get("target")),
                "recognize": lambda: b.recognize(p["token"]),
                "resume": b.resume,
                "pause": b.pause.set,
                "choose": lambda: self._choose(p["kind"]),
                "window": lambda: self._control(p["command"]),
                "resize": lambda: self._resize(p["width"], p["height"]),
                "reveal": self._reveal,
            }
            if action not in actions:
                raise ValueError("未知界面命令")
            return dict(ok=True, data=actions[action]())
        except Exception as exc:
            b.diagnostic(f"界面操作 {action} · {type(exc).__name__}" +
                         ("" if action == "key" else " · " + b.safe_error(exc)), error=True)
            return dict(ok=False, error=f"{action}: {type(exc).__name__}: {b.safe_error(exc)}")

    def _open_recent(self, folder):
        if folder not in self._backend.recent_folders:
            raise ValueError("请选择照片库列表中的文件夹")
        self._backend.set_folder(folder)

    def _log_folder(self):
        if not self._backend.session_log:
            raise ValueError("本次运行没有可用的日志文件")
        os.startfile(str(self._backend.session_log.path.parent))

    def _on_native_message(self, sender, args):
        if args.get_WebMessageAsJson() != '"FilesDropped"' or args.Source != "about:blank":
            return
        objects = args.get_AdditionalObjects()
        paths = [str(item.Path) for item in objects] if objects is not None else []

        def import_drop():
            try:
                self._backend.import_paths(paths)
            except Exception as exc:
                message = self._backend.safe_error(exc)
                self._backend.diagnostic("拖入导入失败 · " + message, error=True)
                self._window.evaluate_js("window.showToast(" + json.dumps(message) + ")")
        Thread(target=import_drop, name="ShutterTail-drop", daemon=True).start()

    def load_frontend(self):
        if self._frontend_loaded:
            return
        self._frontend_loaded = True
        from System import Action, NotImplementedException
        from System.Runtime.InteropServices import COMException
        from System.Windows.Forms import FormBorderStyle
        from Microsoft.Web.WebView2.Core import CoreWebView2HostResourceAccessKind
        from preview_resources import PreviewResources
        native = self._window.native
        system_frame = False
        def configure_webview():
            nonlocal system_frame
            core = native.webview.CoreWebView2
            core.WebMessageReceived += self._on_native_message
            last_maximized = self._is_maximized()
            def window_resized(sender, args):
                nonlocal last_maximized
                maximized = self._is_maximized()
                if maximized != last_maximized:
                    last_maximized = maximized
                    core.PostWebMessageAsJson(json.dumps({"maximized": maximized}))
            native.Resize += window_resized
            try:
                # WebView2 applies native caption regions on the next navigation.
                core.Settings.IsNonClientRegionSupportEnabled = True
            except (NotImplementedException, COMException) as exc:
                native.FormBorderStyle = FormBorderStyle.Sizable
                system_frame = True
                self._backend.diagnostic(f"使用系统标题栏 · {type(exc).__name__}")
            core.SetVirtualHostNameToFolderMapping("shuttertail-map.invalid", str(ROOT / "web_ui" / "maplibre"),
                                                   CoreWebView2HostResourceAccessKind.Allow)
        native.Invoke(Action(configure_webview))
        resources = PreviewResources()
        try:
            native.Invoke(Action(lambda: native.webview.CoreWebView2.SetVirtualHostNameToFolderMapping(
                resources.host, str(resources.directory), CoreWebView2HostResourceAccessKind.DenyCors)))
        except Exception as exc:
            resources.close()
            self._backend._message("本地图片通道初始化失败，使用兼容显示：" + self._backend.safe_error(exc))
        else:
            self._backend.image_resources = resources
        # WebView2 applies host mappings to the next navigation, not the current document.
        html = frontend_html()
        if system_frame:
            html = html.replace("<body>", '<body class="windows-frame">', 1)
        self._window.load_html(html)

    def _ready(self):
        if self._listening:
            return
        self._listening = True

        def notify():
            backend = self._backend
            while True:
                backend.changed.wait()
                backend.changed.clear()
                if backend.stopping.is_set():
                    return
                if self._inactive:
                    continue
                try:
                    self._window.evaluate_js("window.backendChanged && window.backendChanged()")
                except Exception as exc:
                    if not backend.stopping.is_set():
                        # Lightweight periodic refresh remains available if notification fails.
                        print("UI notification failed: " + backend.safe_error(exc), file=sys.stderr)

        Thread(target=notify, name="ShutterTrail-notify", daemon=True).start()

    def inactive(self):
        self._inactive = True

    def _frontend_ready(self):
        if self._ui_ready:
            return self._is_maximized()
        self._ui_ready = True
        from startup_timing import startup_seconds
        try:
            elapsed = startup_seconds()
        except OSError as exc:
            self._backend.logs.append("启动计时不可用：" + self._backend.safe_error(exc))
        else:
            if elapsed is not None:
                self._backend.logs.append(f"首页已就绪 · 启动用时 {elapsed:.3f} 秒")
        self._backend._touch()
        return self._is_maximized()

    def active(self):
        self._inactive = False
        self._backend.changed.set()

    def _choose(self, kind):
        import webview
        self._backend._idle()
        if kind == "gpx":
            paths = self._window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True,
                                                     file_types=("GPX tracks (*.gpx)",))
            if paths:
                self._backend.import_paths(paths)
        elif kind in {"photos", "export"}:
            paths = self._window.create_file_dialog(webview.FileDialog.FOLDER)
            if paths:
                if kind == "photos":
                    self._backend.set_folder(paths[0])
                    return True
                else:
                    return self._backend.export(paths[0])
        else:
            raise ValueError("未知文件选择类型")

    def _reveal(self):
        folder = Path(self._backend.folder)
        if not self._backend.folder or not folder.is_dir():
            raise ValueError("请先选择照片文件夹")
        os.startfile(str(folder))

    def _export_plugin(self):
        import webview
        paths = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        if not paths:
            return dict(cancelled=True)
        target = Path(paths[0]) / "ShutterTail.lrplugin"
        if target.exists():
            raise ValueError("这个目录已有同名插件，请选择新位置")
        shutil.copytree(ROOT / "lightroom" / "ShutterTail.lrplugin", target)
        return dict(path=str(target))

    def _relink_choose(self, old):
        import webview
        paths = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return self._backend.relink_library(old, paths[0]) if paths else None

    def _export_observations(self, options):
        import webview
        extension = options.pop('format', 'csv')
        if extension not in {'csv','json'}: raise ValueError('导出格式无效')
        paths = self._window.create_file_dialog(webview.FileDialog.SAVE,
                    save_filename='羽迹-观察汇总.'+extension, file_types=(extension.upper()+' (*.'+extension+')',))
        return self._backend.export_observations(options, paths[0]) if paths else None

    def _copy_text(self, text):
        if not isinstance(text, str) or not text or len(text) > 32000:
            raise ValueError("复制内容为空或过长")
        from System import Action
        from System.Windows.Forms import Clipboard, TextDataFormat
        self._window.native.Invoke(Action(lambda: Clipboard.SetText(text, TextDataFormat.UnicodeText)))

    def _map_export(self, p):
        from photo_export import render_photo, save_jpeg
        action = p["destination"]
        if action not in ("preview", "file", "clipboard"):
            raise ValueError("未知的照片导出方式")
        group = self._backend.export_photo_group(p["folder"], p["id"])
        if action == "file":
            import webview
            source = Path(group["source"])
            saved = self._backend.libraries.option("export_folder").get("folder", "")
            directory = saved if saved and Path(saved).is_dir() else str(source.parent)
            paths = self._window.create_file_dialog(webview.FileDialog.SAVE, directory=directory,
                save_filename=source.stem+"-裁切.jpg", file_types=("JPEG (*.jpg;*.jpeg)",))
            if not paths:
                return dict(cancelled=True)
            group = self._backend.export_photo_group(p["folder"], p["id"])
        with render_photo(group, p.get("box"), p.get("species") is True, p.get("location") is True) as picture:
            result = dict(width=picture.width, height=picture.height)
            if action == "preview":
                from PIL import Image
                picture.thumbnail((1200,850), Image.Resampling.LANCZOS)
                with BytesIO() as stream:
                    picture.save(stream, "JPEG", quality=90, icc_profile=picture.info.get("icc_profile"))
                    result["url"] = "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode("ascii")
            elif action == "file":
                save_jpeg(picture, paths[0])
                result["path"] = paths[0]
                self._backend.libraries.option("export_folder", dict(folder=str(Path(paths[0]).parent)))
                try:
                    self._backend.record_photo_export(p["id"],paths[0],p,picture.size)
                except (OSError, ValueError, sqlite3.Error) as exc:
                    result["warning"] = "图片已保存，但导出记录保存失败：" + self._backend.safe_error(exc)
                    self._backend.diagnostic(result["warning"],error=True)
            else:
                self._copy_picture(picture)
            return result

    def _map_capture(self, rect):
        from System import Action
        clip = {key: int(rect[key]) for key in ("x", "y", "width", "height")}
        if min(clip.values()) < 0 or min(clip["width"], clip["height"]) < 1 or max(clip.values()) > 10000:
            raise ValueError("地图截图区域无效")
        clip["scale"] = 1
        native = self._window.native
        def capture():
            nonlocal task
            task = native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                "Page.captureScreenshot", json.dumps(dict(format="png", clip=clip, captureBeyondViewport=False)))
        task = None
        native.Invoke(Action(capture))
        # Await on the bridge thread so the WebView UI thread can finish painting.
        data = json.loads(str(task.GetAwaiter().GetResult()))["data"]
        return "data:image/png;base64," + data

    def _map_capture_export(self, options):
        from PIL import Image
        action = options["destination"]
        encoded = options["png"]
        if action not in ("file", "clipboard") or not isinstance(encoded, str) or len(encoded) > 128_000_000:
            raise ValueError("地图截图参数无效")
        data = base64.b64decode(encoded, validate=True)
        with Image.open(BytesIO(data), formats=("PNG",)) as picture:
            if picture.width * picture.height > 36_000_000:
                raise ValueError("地图截图尺寸过大")
            if action == "clipboard":
                self._copy_picture(picture)
                return dict(copied=True)
            import webview
            paths = self._window.create_file_dialog(webview.FileDialog.SAVE, save_filename="羽迹-路线地图.png",
                                                    file_types=("PNG (*.png)",))
            if not paths:
                return dict(cancelled=True)
            path = Path(paths[0])
            if path.suffix.lower() != ".png":
                raise ValueError("请选择 .png 文件名")
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".shuttertail-", delete=False) as tmp:
                temporary = Path(tmp.name)
            try:
                temporary.write_bytes(data)
                os.rename(temporary, path)
            finally:
                temporary.unlink(missing_ok=True)
            return dict(path=str(path))

    def _copy_picture(self, picture, publish=None):
        from System import Action
        from System.Drawing import Bitmap
        from System.Windows.Forms import Clipboard, DataObject
        with tempfile.TemporaryDirectory(prefix="ShutterTail-clipboard-") as folder:
            path = Path(folder) / "crop.bmp"
            picture.save(path, "BMP")
            def copy():
                bitmap = Bitmap(str(path))
                try:
                    data = DataObject()
                    data.SetImage(bitmap)
                    (publish or Clipboard.SetDataObject)(data, True, 5, 100)
                finally:
                    bitmap.Dispose()
            self._window.native.Invoke(Action(copy))

    def _control(self, command):
        if command == "minimize":
            self._window.minimize()
        elif command == "maximize":
            if self._is_maximized():
                self._window.restore()
            else:
                self._window.maximize()
        elif command == "close":
            if self._backend.job["busy"]:
                raise ValueError("任务仍在运行，请暂停或等待完成后关闭")
            self._window.destroy()
        else:
            raise ValueError("未知窗口操作")

    def _is_maximized(self):
        # Windows can also change this state via a caption double-click or snapping.
        return str(self._window.native.WindowState) == "Maximized"

    def _resize(self, width, height):
        width, height = max(1100, min(6000, int(width))), max(680, min(4000, int(height)))
        if self._is_maximized():
            self._window.restore()
        self._window.resize(width, height)


def frontend_html():
    folder = ROOT / "web_ui"
    html = (folder / "index.html").read_text(encoding="utf-8")
    for name in ("styles.css", "glass.css", "leaflet/leaflet.css", "maplibre/maplibre.css", "photo_map.css", "workspace.css", "organizer.css"):
        css = (folder / name).read_text(encoding="utf-8")
        if name == "leaflet/leaflet.css":
            for picture in (folder / "leaflet" / "images").glob("*.png"):
                encoded = base64.b64encode(picture.read_bytes()).decode("ascii")
                css = css.replace("images/" + picture.name, "data:image/png;base64," + encoded)
        html = html.replace(f'<link rel="stylesheet" href="{name}">',
                            "<style>" + css + "</style>")
    for name in ("icons.js", "virtual_list.js", "viewer.js", "image_queue.js", "state_sync.js", "ui_controls.js", "recognition_ui.js", "name_picker.js", "leaflet/leaflet.js", "map_utils.js", "track_map.js", "map_labels.js", "terrain_tiles.js", "terrain_navigation.js", "terrain_photos.js", "terrain_view.js", "maplibre_view.js", "map_capture.js", "map_editor.js", "photo_map.js", "app.js", "library_map.js", "workspace_tools.js", "organizer.js"):
        html = html.replace(f'<script src="{name}"></script>',
                            "<script>" + (folder / name).read_text(encoding="utf-8") + "</script>")
    icon = base64.b64encode((ROOT / "assets" / "shuttertrail-glass.ico").read_bytes()).decode("ascii")
    return html.replace("../assets/shuttertrail.ico", "data:image/x-icon;base64," + icon)


def main():
    # The two EXEs declare PMv2 before Windows creates the process. Apply the
    # same preference for developers launching the app from a Python host.
    dpi_warning = None
    if sys.platform == "win32" and not getattr(sys, "frozen", False):
        import ctypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        set_awareness = getattr(user32, "SetProcessDpiAwarenessContext", None)
        if set_awareness and not set_awareness(ctypes.c_void_p(-4)):
            dpi_warning = f"Python 宿主保留现有 DPI 模式（Windows {ctypes.get_last_error()}）"
    import webview
    from windows_credentials import WindowsCredentialStore
    from session_log import SessionLog
    profile = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "ShutterTail"
    warnings = [dpi_warning] if dpi_warning else []
    try:
        journal = SessionLog(profile / "logs")
    except OSError as exc:
        journal = None
        warnings.append("日志目录不可用 · " + str(exc))
    try:
        backend = DesktopBackend(credentials=WindowsCredentialStore(), library_path=profile / "libraries.sqlite3",
                                 session_log=journal)
    except (sqlite3.Error, OSError, ValueError) as exc:
        backend = DesktopBackend(credentials=WindowsCredentialStore(), session_log=journal)
        warnings.append("照片库历史无法载入，本次使用临时列表 · " + str(exc))
    for warning in warnings:
        backend._message(warning)
    bridge = Bridge(backend)
    webview.settings["ALLOW_FILE_URLS"] = False
    webview.settings["ALLOW_DOWNLOADS"] = False
    boot = '<!doctype html><html><body style="margin:0;background:#eef2ef"></body></html>'
    window = webview.create_window("羽迹 · ShutterTail", html=boot, js_api=bridge,
                                   width=1440, height=900, min_size=(1100, 680),
                                   background_color="#eef2ef", frameless=True, easy_drag=False, shadow=True)
    bridge._window = window

    def closing():
        if backend.job["busy"]:
            window.evaluate_js("window.showToast('任务仍在运行，请暂停或等待完成后关闭')")
            return False
        return True

    window.events.closing += closing
    window.events.closed += backend.close
    window.events.loaded += bridge.load_frontend
    window.events.minimized += bridge.inactive
    window.events.restored += bridge.active
    webview.start(gui="edgechromium", private_mode=True, icon=str(ROOT / "assets" / "shuttertrail-glass.ico"))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] in {"--verify-modern", "--verify-modern-download"}:
        from modern_verification import run
        sys.exit(0 if run(*sys.argv[2:], download=sys.argv[1] == "--verify-modern-download") else 1)
    else:
        main()
