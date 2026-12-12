"""Small durable annotation history and verified SQLite snapshots."""
from contextlib import contextmanager, closing
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

FIELDS = ("labels", "targets", "bird_presence", "checked", "excluded_boxes", "rating", "favorite", "review_ack")


def annotation(group):
    return {key: deepcopy(group[key]) for key in FIELDS if key in group}


class RecordHistory:
    def __init__(self, store):
        self.store = store
        with store.db:
            store.db.execute("CREATE TABLE IF NOT EXISTS edit_history (id INTEGER PRIMARY KEY, data TEXT NOT NULL)")

    @contextmanager
    def change(self, identities, label):
        store = self.store
        identities = list(dict.fromkeys(identities))
        with store.lock:
            before = {i: annotation(store.get(i)) for i in identities}
            if len(identities) >= 10:
                self.backup(label)
            with store.transaction():
                yield
                after = {i: annotation(store.get(i)) for i in identities}
                if before != after:
                    data = dict(label=label, before=before, after=after, time=datetime.now(timezone.utc).isoformat())
                    store.db.execute("INSERT INTO edit_history(data) VALUES (?)", (json.dumps(data, ensure_ascii=False),))
                    store.db.execute("DELETE FROM edit_history WHERE id NOT IN (SELECT id FROM edit_history ORDER BY id DESC LIMIT 30)")

    def latest(self):
        row = self.store.db.execute("SELECT id,data FROM edit_history ORDER BY id DESC LIMIT 1").fetchone()
        return (row[0], json.loads(row[1])) if row else None

    def undo(self):
        store = self.store
        with store.lock:
            latest = self.latest()
            if not latest:
                raise ValueError("没有可撤销的记录")
            number, action = latest
            groups = {i: store.get(i) for i in action["after"]}
            if any(not g or not g.get("active") or annotation(g) != action["after"][i] for i, g in groups.items()):
                raise ValueError("这些照片的记录已变化，无法安全撤销；可从记录快照恢复人工标注")
            with store.transaction():
                for identity, group in groups.items():
                    for field in FIELDS:
                        group.pop(field, None)
                    group.update(action["before"][identity])
                    store.db.execute("UPDATE groups SET data=? WHERE id=?", (json.dumps(group, ensure_ascii=False), identity))
                store.db.execute("DELETE FROM edit_history WHERE id=?", (number,))
            return action["label"]

    @property
    def directory(self):
        return self.store.path.parent / ".shuttertail-record-backups"

    def backup(self, label="手动备份"):
        directory = self.directory
        if directory.is_symlink():
            raise ValueError("备份目录不能是符号链接")
        directory.mkdir(exist_ok=True)
        path = directory / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".sqlite3")
        with self.store.lock:
            with closing(sqlite3.connect(path)) as destination:
                self.store.db.backup(destination)
                if destination.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                    raise ValueError("记录快照校验失败")
        # This directory contains only app-created snapshots; photos are never copied.
        for old in sorted(directory.glob("*.sqlite3"), reverse=True)[5:]:
            if old.is_file() and not old.is_symlink():
                old.unlink()
        return path.name

    def snapshots(self):
        return [dict(id=p.name, bytes=p.stat().st_size) for p in sorted(self.directory.glob("*.sqlite3"), reverse=True)
                if p.is_file() and not p.is_symlink()]

    def restore_annotations(self, name):
        if name not in {s["id"] for s in self.snapshots()}:
            raise ValueError("请选择现有快照")
        with closing(sqlite3.connect((self.directory / name).as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("快照损坏")
            saved = {i: json.loads(data) for i, data in db.execute("SELECT id,data FROM groups")}
        groups = [g for g in self.store.active() if g["id"] in saved]
        self.backup("恢复前")
        with self.change([g["id"] for g in groups], "恢复人工标注"):
            with self.store.transaction():
                for group in groups:
                    old = saved[group["id"]]
                    group["labels"] = old.get("labels", [])
                    if "bird_presence" in old:
                        group["bird_presence"] = old["bird_presence"]
                    else:
                        group.pop("bird_presence", None)
                    by_target = {t["id"]: t for t in old.get("targets", [])}
                    # Restore labels on surviving targets; old geometry must not overwrite a newer image.
                    for target in group["targets"]:
                        if target["id"] in by_target:
                            target["manual"] = by_target[target["id"]].get("manual", [])
                    self.store.db.execute("UPDATE groups SET data=? WHERE id=?", (json.dumps(group, ensure_ascii=False), group["id"]))
        return len(groups)
