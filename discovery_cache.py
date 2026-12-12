"""Rebuildable metadata cache. Never used to authorize pixel or metadata writes."""
import json
from pathlib import Path
import sqlite3
from threading import RLock


class DiscoveryCache:
    def __init__(self, path=None):
        self.lock = RLock()
        self.db = sqlite3.connect(path or ':memory:', check_same_thread=False)
        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS metadata (path TEXT PRIMARY KEY,size INTEGER,mtime INTEGER,data TEXT)')
        self.last_stats = {}

    def read(self, paths, tool):
        result, pending, signatures = {}, [], {}
        with self.lock:
            for path in paths:
                stat = path.stat()
                signature = (stat.st_size, stat.st_mtime_ns)
                signatures[path] = signature
                row = self.db.execute('SELECT size,mtime,data FROM metadata WHERE path=?', (str(path),)).fetchone()
                if row and tuple(row[:2]) == signature:
                    result[path] = json.loads(row[2])
                else:
                    pending.append(path)
            fresh = tool.read(pending) if pending else {}
            with self.db:
                for path in pending:
                    stat = path.stat()
                    if (stat.st_size, stat.st_mtime_ns) != signatures[path]:
                        raise ValueError(f'扫描期间照片发生变化，请重试：{path.name}')
                    result[path] = fresh[path]
                    self.db.execute('INSERT OR REPLACE INTO metadata VALUES (?,?,?,?)',
                                    (str(path), *signatures[path], json.dumps(fresh[path], ensure_ascii=False)))
            self.last_stats = dict(reused=len(paths)-len(pending), read=len(pending))
        return result

    def invalidate(self, folder):
        root = Path(folder).resolve()
        with self.lock, self.db:
            keys = [row[0] for row in self.db.execute('SELECT path FROM metadata')
                    if Path(row[0]).is_relative_to(root)]
            self.db.executemany('DELETE FROM metadata WHERE path=?', [(key,) for key in keys])

    def close(self):
        self.db.close()
