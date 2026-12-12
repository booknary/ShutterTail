"""Import explicit local Lightroom renditions, never interpret develop settings."""
from copy import deepcopy
from hashlib import file_digest
import json
from pathlib import Path
from datetime import datetime, timezone
from PIL import Image

EXCHANGE = ".shuttertail-lightroom"


def import_renditions(folder, store):
    folder = Path(folder).resolve()
    groups = store.active()
    by_source = {str(Path(p).resolve()).casefold(): g for g in groups for p in g["files"]}
    count, errors = 0, []
    for manifest in folder.rglob("*.shuttertail.json"):
        if manifest.parent.name != EXCHANGE or manifest.is_symlink():
            continue
        try:
            if manifest.stat().st_size > 1024*1024:
                raise ValueError("同步清单过大")
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            if data.get("schema") != 1:
                raise ValueError("同步清单版本不支持")
            source = Path(data["source"]).resolve()
            group = by_source.get(str(source).casefold())
            if not group:
                raise ValueError("未找到原照片关联")
            rendered = (manifest.parent / data["jpeg"]).resolve()
            if rendered.parent != manifest.parent.resolve() or rendered.suffix.lower() not in {".jpg", ".jpeg"} or rendered.is_symlink():
                raise ValueError("同步 JPEG 路径无效")
            with Image.open(rendered) as picture:
                picture.verify()
            with rendered.open("rb") as stream:
                digest = file_digest(stream, "sha256").hexdigest()
            version_id = "lr-" + str(data["photo_id"])
            versions = group.setdefault("versions", [])
            old = next((v for v in versions if v["id"] == version_id), None)
            stat = rendered.stat()
            version = dict(id=version_id, relative=rendered.relative_to(folder).as_posix(),
                           digest=digest, size=stat.st_size, mtime=stat.st_mtime_ns,
                           label=data.get("copy_name") or "Lightroom 编辑版", time=data.get("time", ""))
            if old and all(old.get(key) == value for key, value in version.items()):
                continue
            version["imported_at"] = datetime.now(timezone.utc).isoformat()
            if old and old["digest"] == digest:
                old.update(version)
            else:
                # Geometry is bound to the exact rendition, never silently copied across crops.
                if old:
                    versions.remove(old)
                versions.append(version)
            group["preferred_version"] = version_id
            store.save(group)
            count += 1
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{manifest.name} · {exc}")
    return dict(imported=count, errors=errors)


def version_group(folder, group, version_id):
    version = next((v for v in group.get("versions", []) if v["id"] == version_id), None)
    if not version:
        raise ValueError("编辑版本不存在，请重新同步 Lightroom")
    root = Path(folder).resolve()
    source = (root / version["relative"]).resolve()
    if not source.is_relative_to(root) or source.is_symlink():
        raise ValueError("编辑版本路径无效")
    result = deepcopy(group)
    result.update(source=str(source), signatures=[(str(source), version["size"], version["mtime"])],
                  targets=[], detection="编辑版本未检测", display_version=version["label"])
    return result
