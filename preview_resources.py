"""Bounded, session-only JPEG resources for WebView2's virtual local host."""
from collections import OrderedDict
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock
from uuid import uuid4


class PreviewResources:
    host = "shuttertrail-images.invalid"
    limits = {"thumb": (160, 12*1024*1024), "view": (3, 24*1024*1024), "full": (2, 96*1024*1024)}

    def __init__(self):
        self._temporary = TemporaryDirectory(prefix="shuttertrail_previews_")
        self.directory = Path(self._temporary.name)
        self.items = OrderedDict()
        self.lock = RLock()

    def get(self, key):
        with self.lock:
            if key not in self.items:
                return None
            self.items.move_to_end(key)
            return self.items[key][1].copy()

    def put(self, key, jpeg, width, height, mime='image/jpeg', **details):
        with self.lock:
            existing = self.get(key)
            if existing:
                return existing
            path = self.directory / (uuid4().hex + (".png" if mime == 'image/png' else ".jpg"))
            path.write_bytes(jpeg)
            result = dict(width=width, height=height, encoded_bytes=len(jpeg), transport="local",
                          url=f"https://{self.host}/{path.name}", **details)
            self.items[key] = (path, result)
            count, budget = self.limits[key[1]]
            siblings = [k for k in self.items if k[1] == key[1]]
            total = sum(self.items[k][1]["encoded_bytes"] for k in siblings)
            # Always retain the newly requested picture, including oversized originals.
            while len(siblings) > 1 and (len(siblings) > count or total > budget):
                old = siblings.pop(0)
                old_path, info = self.items.pop(old)
                total -= info["encoded_bytes"]
                old_path.unlink(missing_ok=True)
            return result.copy()

    def clear(self):
        with self.lock:
            for path, _ in self.items.values():
                path.unlink(missing_ok=True)
            self.items.clear()

    def close(self):
        with self.lock:
            self.items.clear()
            self._temporary.cleanup()
