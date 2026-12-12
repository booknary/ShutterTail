"""Library organization and read-only reports, independent of the desktop view."""
from datetime import datetime, timezone
import csv
import json
from pathlib import Path
import sqlite3
from contextlib import closing
from uuid import uuid4

from bird_store import RECORD_FILENAME, _check_schema
from discovery_cache import DiscoveryCache
from photo_organizer import public_group, review_signature
from lightroom_sync import EXCHANGE


class LibraryWorkflows:
    def _init_library_workflows(self):
        self.scan_cache = DiscoveryCache(Path(self.library_path).with_name('photo_scan.sqlite3') if self.library_path else None)
        self._lr_signature = None
        self._lr_pending = None
        self._lr_directories = set()

    def library_query(self, options):
        with self.lock:
            for error in self.catalog.load_known_records(self.recent_folders):
                self.diagnostic('照片库索引 · '+error, error=True)
            return self.catalog.query(options)

    def photo_detail(self, identity):
        with self.lock:
            return self.catalog.detail(identity) if identity.startswith('library:') else public_group(self._group(identity))

    def organize(self, identities, rating=None, favorite=None):
        with self.lock:
            self._idle(); self._ensure_store()
            if rating is not None and (type(rating) is not int or not 0 <= rating <= 5):
                raise ValueError('评级必须为 0–5')
            if favorite is not None and type(favorite) is not bool:
                raise ValueError('收藏状态无效')
            identities = self._ids(identities)
            with self.history.change(identities, '修改收藏与评级'):
                for identity in identities:
                    group = self.store.get(identity)
                    if rating is not None: group['rating'] = rating
                    if favorite is not None: group['favorite'] = favorite
                    self.store.save(group)
            self._index_library(); self._touch()

    def acknowledge_review(self, identity):
        with self.lock:
            self._idle(); self._ensure_store()
            group = self._group(identity)
            with self.history.change([identity], '保留人工判断并完成差异复核'):
                group['review_ack'] = review_signature(group)
                self.store.save(group)
            self._index_library(); self._touch()

    def albums(self, operation='list', name='', filters=None, identity=None):
        with self.lock:
            saved = self.libraries.option('smart_albums') or []
            if operation == 'save':
                name = str(name).strip()
                if not name or len(name) > 60: raise ValueError('相册名称需要 1–60 个字')
                if len(saved) >= 50: raise ValueError('最多保存 50 个智能相册')
                allowed = {'query','category','date','include_ai','favorite','rating','review','folder'}
                filters = {k:v for k,v in (filters or {}).items() if k in allowed}
                self.catalog.query(dict(filters, limit=1))  # Validate before saving.
                saved.append(dict(id=uuid4().hex, name=name, filters=filters))
            elif operation == 'delete':
                saved = [a for a in saved if a['id'] != identity]
            elif operation != 'list':
                raise ValueError('未知相册操作')
            if operation != 'list':
                self.libraries.option('smart_albums', saved); self._touch()
            return saved

    def observation_summary(self, options):
        with self.lock:
            self.library_query(dict(options, limit=1))
            rows = self.catalog.observations(options)
            return dict(rows=rows, species=len({r['species'] for r in rows}),
                        note='按日期、轨迹与已确认鸟种统计照片组；一组可含多个鸟种，不能据此计算鸟只数。')

    def export_observations(self, options, path):
        result = self.observation_summary(options)
        target = Path(path)
        if target.suffix.lower() not in {'.csv', '.json'}: raise ValueError('请选择 CSV 或 JSON')
        with target.open('x', encoding='utf-8-sig' if target.suffix.lower()=='.csv' else 'utf-8', newline='') as stream:
            if target.suffix.lower() == '.json':
                json.dump(dict(schema=1, created=datetime.now(timezone.utc).isoformat(), **result), stream, ensure_ascii=False, indent=2)
            else:
                writer = csv.writer(stream)
                writer.writerow(['日期','已确认鸟种','关联轨迹','照片组数（非鸟只数）','有位置照片组数'])
                for row in result['rows']: writer.writerow([row[k] for k in ('date','species','route','photos','located')])
        return dict(path=str(target), rows=len(result['rows']))

    def refresh_library(self, full=False):
        with self.lock:
            self._idle()
            if not self.folder: raise ValueError('请先打开照片库')
            if full: self.scan_cache.invalidate(self.folder)
            self.set_folder(self.folder)

    def relink_library(self, old, new, confirm=False):
        """Reconnect a moved intact folder; never move files or guess from filenames."""
        with self.lock:
            self._idle()
            if old not in self.recent_folders or Path(old).exists():
                raise ValueError('重新关联仅用于原路径已离线或已移动的照片库')
            root = Path(new).resolve()
            if not root.is_dir() or not (root / RECORD_FILENAME).is_file():
                raise ValueError('新位置需要包含照片与原 ShutterTrail.birds.sqlite3 记录文件')
            if str(root) in self.recent_folders:
                raise ValueError('新位置已是一个照片库，请直接打开，避免合并不同记录')
            with closing(sqlite3.connect((root / RECORD_FILENAME).as_uri()+'?mode=ro', uri=True)) as db:
                _check_schema(db)
                groups = [json.loads(r[0]) for r in db.execute('SELECT data FROM groups')]
            groups = [g for g in groups if g.get('active')]
            known = {json.loads(r[0]).get('origin_id') for r in self.catalog.db.execute('SELECT data FROM photos WHERE folder=?',(old,))}
            candidate_ids = {g['id'] for g in groups}
            if not known or known.isdisjoint(candidate_ids):
                raise ValueError('新位置的记录与原照片库不匹配，未进行关联')
            missing = known - candidate_ids
            if missing:
                raise ValueError(f'新位置缺少原照片库的 {len(missing)} 组活动记录，未进行关联')
            for group in groups:
                relatives, signatures = group.get('relative_files', []), group.get('signatures', [])
                if not relatives or len(relatives) != len(signatures): raise ValueError('记录缺少可验证的原片关联')
                for relative, signature in zip(relatives, signatures):
                    source = (root / relative).resolve()
                    if not source.is_relative_to(root) or source.is_symlink() or not source.is_file():
                        raise ValueError(f'照片缺失或路径无效：{relative}')
                    stat = source.stat()
                    if (stat.st_size, stat.st_mtime_ns) != tuple(signature[1:]):
                        raise ValueError(f'照片已变化，不能安全关联旧框：{relative}；请作为新照片库导入')
            result = dict(old=old, folder=str(root), groups=len(groups))
            if confirm:
                self.set_folder(str(root), relink_from=old, required_ids=known)
            return result

    def lightroom_status(self, automatic=None):
        with self.lock:
            if automatic is not None:
                self.libraries.option('lightroom_auto', bool(automatic))
            value = self.libraries.option('lightroom_auto')
            automatic = value if isinstance(value, bool) else True
            groups = self.store.active() if self.store else self.groups
            versions = [v for g in groups for v in g.get('versions', [])]
            return dict(automatic=automatic, versions=len(versions),
                        last=max((v.get('imported_at','') for v in versions), default=''))

    def poll_lightroom(self):
        with self.lock:
            if self.job['busy'] or not self.folder or self.libraries.option('lightroom_auto') is False:
                return dict(changed=False)
            token = []
            for directory in self._lr_directories:
                for path in directory.glob('*.shuttertail.json'):
                    stat = path.stat()
                    token.append((str(path), stat.st_size, stat.st_mtime_ns))
            token.sort()
            if not token or token == self._lr_signature:
                self._lr_pending = None
                return dict(changed=False)
            # Require two consecutive quiet scans; plugin publishes manifests atomically.
            if self._lr_pending != token:
                self._lr_pending = token
                return dict(changed=False, waiting=True)
            self._lr_signature, self._lr_pending = token, None
            self.sync_lightroom()
            return dict(changed=True)
