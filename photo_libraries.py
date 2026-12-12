"""User-local library history, shared by the portable and single-file releases."""
import json
import os
import sqlite3
from pathlib import Path


class PhotoLibraries:
    def __init__(self, path=None):
        if path:
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path or ":memory:", check_same_thread=False)
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                version = self.db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, 1):
                    raise ValueError(f"照片库历史格式 v{version} 需要更新的羽迹")
                self.db.execute("""CREATE TABLE IF NOT EXISTS libraries (
                    id TEXT PRIMARY KEY, folder TEXT NOT NULL, opened INTEGER NOT NULL,
                    tracks TEXT NOT NULL DEFAULT '[]', hidden TEXT NOT NULL DEFAULT '[]',
                    visible INTEGER NOT NULL DEFAULT 1)""")
                self.db.execute("SELECT id, folder, opened, tracks, hidden, visible FROM libraries LIMIT 0")
                self.db.execute("CREATE TABLE IF NOT EXISTS options (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
                self.db.execute("CREATE TABLE IF NOT EXISTS exports (id INTEGER PRIMARY KEY, folder TEXT NOT NULL, photo TEXT NOT NULL, data TEXT NOT NULL)")
                if version == 0:
                    self.db.execute("PRAGMA user_version=1")
        except Exception:
            self.db.close()
            raise

    def recent(self):
        return [row[0] for row in self.db.execute("SELECT folder FROM libraries ORDER BY opened DESC")]

    def option(self, name, value=None):
        if value is not None:
            with self.db:
                self.db.execute("INSERT INTO options VALUES (?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data", (name,json.dumps(value)))
        row = self.db.execute("SELECT data FROM options WHERE id=?", (name,)).fetchone()
        return json.loads(row[0]) if row else {}

    def preferences(self, folder):
        row = self.db.execute("SELECT tracks, hidden, visible FROM libraries WHERE id=?",
                              (os.path.normcase(str(folder)),)).fetchone()
        if row is None:
            return [], dict(show=True, hidden=[])
        return json.loads(row[0]), dict(show=bool(row[2]), hidden=json.loads(row[1]))

    def record_export(self, folder, photo, record):
        with self.db:
            self.db.execute("INSERT INTO exports(folder,photo,data) VALUES (?,?,?)",
                            (os.path.normcase(str(folder)),photo,json.dumps(record,ensure_ascii=False)))

    def export_history(self, folder, photo):
        return [json.loads(row[0]) for row in self.db.execute(
            "SELECT data FROM exports WHERE folder=? AND photo=? ORDER BY id DESC LIMIT 30",
            (os.path.normcase(str(folder)),photo))]

    def opened(self, folder, tracks=None):
        identity = os.path.normcase(str(folder))
        with self.db:
            self.db.execute("""INSERT INTO libraries (id,folder,opened)
                VALUES (?,?,(SELECT COALESCE(MAX(opened),0)+1 FROM libraries))
                ON CONFLICT(id) DO UPDATE SET folder=excluded.folder,opened=excluded.opened""",
                            (identity, str(folder)))
            if tracks is not None:
                self.db.execute("UPDATE libraries SET tracks=? WHERE id=?", (json.dumps(tracks), identity))

    def configure(self, folder, tracks, view):
        with self.db:
            self.db.execute("UPDATE libraries SET tracks=?,hidden=?,visible=? WHERE id=?",
                            (json.dumps(tracks), json.dumps(view["hidden"]), int(view["show"]),
                             os.path.normcase(str(folder))))

    def relink(self, old, new):
        tracks, view = self.preferences(old)
        def relocated(path):
            source = Path(path)
            return str(Path(new) / source.relative_to(old)) if source.is_relative_to(old) else path
        with self.db:
            self.db.execute('UPDATE libraries SET tracks=?,hidden=?,visible=? WHERE id=?',
                            (json.dumps([relocated(p) for p in tracks]), json.dumps([relocated(p) for p in view['hidden']]),
                             int(view['show']), os.path.normcase(new)))
            self.db.execute('DELETE FROM libraries WHERE id=?', (os.path.normcase(old),))
            self.db.execute('UPDATE exports SET folder=? WHERE folder=?', (os.path.normcase(new), os.path.normcase(old)))
        albums = self.option('smart_albums')
        if albums:
            for album in albums:
                if album['filters'].get('folder') == old: album['filters']['folder'] = new
            self.option('smart_albums', albums)
