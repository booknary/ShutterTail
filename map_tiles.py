"""Viewport-only OSM tiles, fetched without photo data and cached per HTTP policy."""
import base64
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
from threading import RLock
import time
from uuid import uuid4

import requests
from map_labels import label_anchors


class TileCache:
    def __init__(self, directory=None, fetch=None):
        self.directory = Path(directory) if directory else Path(os.environ.get("LOCALAPPDATA", Path.home())) / "ShutterTrail" / "map_tiles"
        self.fetch = fetch or requests.get
        # Serialize requests for the same cache key without blocking unrelated layers.
        self.locks = [RLock() for _ in range(32)]
        self.retry_at = {}

    def get(self, zoom, x, y, provider='street'):
        if provider not in {'street', 'satellite', 'labels', 'terrain'}:
            raise ValueError('未知的地图底图')
        if any(type(v) is not int for v in (zoom, x, y)) or not 0 <= zoom <= 19:
            raise ValueError("无效的地图瓦片编号")
        if not (0 <= x < 2**zoom and 0 <= y < 2**zoom):
            raise ValueError("地图瓦片超出范围")
        labels = provider == 'labels'
        if labels and zoom > 14:
            raise ValueError("标注瓦片超出原生缩放级别")
        if provider == 'terrain' and zoom > 15:
            raise ValueError("地形瓦片超出原生缩放级别")
        key = (provider + "_" if provider != 'street' else "") + f"{zoom}_{x}_{y}"
        def result(data, cached, error=""):
            return dict(labels=json.loads(data), cached=cached, error=error) if labels else self._result(data, cached, error)
        with self.locks[hash(key) % len(self.locks)]:
            path = self.directory / (key + (".labels" if labels else ".png"))
            meta_path = self.directory / (key + ".json")
            data, meta = None, {}
            if path.is_file() and meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    data = path.read_bytes()
                except (OSError, ValueError) as exc:
                    raise RuntimeError(f"地图缓存读取失败：{key} / {exc}") from exc
                if not labels and not self._valid(data):
                    raise ValueError("地图缓存图像损坏，请使用无底图模式")
                if time.time() < meta.get("expires", 0):
                    return result(data, True)
            if time.time() < self.retry_at.get(provider, 0):
                return result(data, True, "地图连接暂不可用，正在使用缓存") if data else dict(url=None, error="地图连接暂不可用，稍后可重试")
            headers = {"User-Agent": "ShutterTail/1.0 (Windows desktop photo map)", "Accept": "image/png,image/jpeg"}
            if meta.get("etag"):
                headers["If-None-Match"] = meta["etag"]
            if meta.get("modified"):
                headers["If-Modified-Since"] = meta["modified"]
            cached_data = data
            try:
                url = (f"https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{zoom}/{y}/{x}"
                       if provider == 'satellite' else f"https://tile.openstreetmap.org/{zoom}/{x}/{y}.png")
                if labels:
                    url = f"https://vector.openstreetmap.org/shortbread_v1/{zoom}/{x}/{y}.mvt"
                    headers["Accept"] = "application/vnd.mapbox-vector-tile,application/x-protobuf"
                elif provider == 'terrain':
                    url = f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{x}/{y}.png"
                response = self.fetch(url, headers=headers,
                                      timeout=(5, 10), allow_redirects=False)
                if response.status_code == 304 and data:
                    pass
                else:
                    response.raise_for_status()
                    if response.status_code != 200:
                        raise ValueError("底图服务返回非图像响应")
                    data = response.content
                    if len(data) > 2_000_000 or (not labels and not self._valid(data)):
                        raise ValueError("底图服务返回了无效图像")
                    if labels:
                        data = json.dumps(label_anchors(data), ensure_ascii=False).encode("utf-8")
                lifetime = 7 * 86400
                directive = response.headers.get("Cache-Control", "")
                maximum = re.search(r"(?:^|,)\s*max-age=(\d+)", directive)
                if maximum:
                    lifetime = max(0, int(maximum[1]) - int(response.headers.get("Age", "0")))
                elif response.headers.get("Expires"):
                    lifetime = max(0, parsedate_to_datetime(response.headers["Expires"]).timestamp() - time.time())
                if "no-cache" in directive:
                    lifetime = 0
                if "no-store" not in directive:
                    self.directory.mkdir(parents=True, exist_ok=True)
                    record = dict(expires=time.time()+lifetime, etag=response.headers.get("ETag", meta.get("etag")),
                                  modified=response.headers.get("Last-Modified", meta.get("modified")))
                    self._atomic(path, data)
                    self._atomic(meta_path, json.dumps(record).encode())
                return result(data, response.status_code == 304)
            except (requests.RequestException, ValueError, OSError) as exc:
                # Missing coverage at one tile must not disable adjacent imagery or its parent.
                status = getattr(getattr(exc, "response", None), "status_code", None)
                if status not in (404, 410):
                    self.retry_at[provider] = time.time() + 30
                error = f"在线底图暂不可用：{type(exc).__name__}；可继续浏览照片点位"
                return result(cached_data, True, error) if cached_data else dict(url=None, error=error)

    @staticmethod
    def _atomic(path, data):
        temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _valid(data):
        return data.startswith(b"\x89PNG\r\n\x1a\n") or (data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"))

    @staticmethod
    def _result(data, cached, error=""):
        mime = 'image/png' if data.startswith(b"\x89PNG") else 'image/jpeg'
        return dict(url=f"data:{mime};base64," + base64.b64encode(data).decode("ascii"), cached=cached, error=error)
