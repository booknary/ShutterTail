"""User-local searchable index. Original folders and task records stay independent."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
from threading import RLock
from contextlib import closing
import catalog_search
from photo_organizer import public_group


class LibraryCatalog:
    def __init__(self, path=None):
        self.lock = RLock()
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS photos (id TEXT PRIMARY KEY, folder TEXT NOT NULL, data TEXT NOT NULL)")
            self.db.execute("CREATE INDEX IF NOT EXISTS photos_folder ON photos(folder)")
        catalog_search.initialize(self.db)

    def update(self, folder, groups):
        folder = str(Path(folder).resolve())
        records = []
        for g in groups:
            group = deepcopy(g)
            group["origin_id"] = g["id"]
            group["library_folder"] = folder
            group["id"] = "library:" + sha256((os.path.normcase(folder) + "|" + g["id"]).encode()).hexdigest()
            for key in ("local_detection_cache", "excluded_boxes"):
                group.pop(key, None)
            records.append((group["id"], folder, json.dumps(group, ensure_ascii=False)))
        with self.lock, self.db:
            old = dict(self.db.execute("SELECT id,data FROM photos WHERE folder=?", (folder,)))
            for identity, parent, data in records:
                if old.pop(identity, None) != data:
                    self.db.execute("INSERT OR REPLACE INTO photos VALUES (?,?,?)", (identity, parent, data))
                    catalog_search.index_group(self.db, identity, parent, json.loads(data))
            self._remove_ids(old)

    def _remove_ids(self, identities):
        for identity in identities:
            for table in ('photos', 'search_photos', 'search_species'):
                self.db.execute('DELETE FROM '+table+' WHERE id=?', (identity,))

    def remove_folder(self, folder):
        with self.lock, self.db:
            self._remove_ids([r[0] for r in self.db.execute('SELECT id FROM photos WHERE folder=?', (str(Path(folder).resolve()),))])

    def query(self, options):
        with self.lock:
            return catalog_search.query(self.db, options)

    def observations(self, options):
        with self.lock:
            return catalog_search.observations(self.db, options)

    def detail(self, identity):
        with self.lock:
            row = self.db.execute('SELECT data FROM photos WHERE id=?', (identity,)).fetchone()
        if not row:
            raise ValueError('照片索引已失效，请刷新照片库')
        group = public_group(json.loads(row[0]))
        group.update(offline=not Path(group['library_folder']).is_dir(), checked=False)
        return group

    def groups(self):
        with self.lock:
            groups = [json.loads(row[0]) for row in self.db.execute("SELECT data FROM photos ORDER BY folder,id")]
        available = {folder: Path(folder).is_dir() for folder in {g["library_folder"] for g in groups}}
        for group in groups:
            group["offline"] = not available[group["library_folder"]]
            group.pop("signatures", None)
            group["checked"] = False
        return groups

    def load_known_records(self, folders):
        from bird_store import RECORD_FILENAME, _check_schema
        with self.lock:
            known = {row[0] for row in self.db.execute("SELECT DISTINCT folder FROM photos")}
        errors = []
        for folder in folders:
            if folder in known:
                continue
            path = Path(folder) / RECORD_FILENAME
            if not path.is_file():
                continue
            try:
                with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True)) as db:
                    _check_schema(db)
                    groups = [json.loads(data) for data, in db.execute("SELECT data FROM groups")]
                self.update(folder, [g for g in groups if g.get("active")])
            except (OSError, sqlite3.Error, ValueError) as exc:
                errors.append(f"{folder} · {exc}")
        return errors

    def get(self, identity):
        with self.lock:
            row = self.db.execute("SELECT data FROM photos WHERE id=?", (identity,)).fetchone()
        if not row:
            raise ValueError("索引照片已失效，请刷新全部照片库")
        group = json.loads(row[0])
        if not Path(group["library_folder"]).is_dir():
            raise ValueError("照片库离线，连接原硬盘后可查看原图；已有记录仍可浏览")
        return group

    def close(self):
        self.db.close()
