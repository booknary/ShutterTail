"""Read-only photo grouping, oriented pixels and private upload images."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256, file_digest
from io import BytesIO
import json
from pathlib import Path
from PIL import Image, ImageOps
from metadata import ExifTool, JPEG_SUFFIXES, RAW_SUFFIXES, PHOTO_SUFFIXES
from photo_map import photo_information


def location_text(row):
    import math
    try:
        latitude,longitude = float(row["GPS:GPSLatitude"]),float(row["GPS:GPSLongitude"])
    except (KeyError,TypeError,ValueError):
        return ""
    if str(row.get("GPS:GPSLatitudeRef","")).upper() in {"S","1"}:
        latitude = -abs(latitude)
    if str(row.get("GPS:GPSLongitudeRef","")).upper() in {"W","1"}:
        longitude = -abs(longitude)
    if not math.isfinite(latitude) or not math.isfinite(longitude) or abs(latitude)>90 or abs(longitude)>180:
        return ""
    return f"照片 GPS：{latitude:.6f}, {longitude:.6f}"


def discover(folder: Path, tool: ExifTool, cache=None) -> list[dict]:
    paths = sorted(p.resolve() for p in folder.rglob("*")
                   if p.is_file() and not p.is_symlink() and not p.name.startswith(".shuttertrail-")
                   and ".shuttertail-lightroom" not in p.parts
                   and p.suffix.lower() in PHOTO_SUFFIXES)
    metadata = cache.read(paths, tool) if cache is not None else tool.read(paths)
    buckets = {}
    for path in paths:
        row = metadata[path]
        capture = row.get("ExifIFD:DateTimeOriginal", "")
        precise = row.get("Composite:SubSecDateTimeOriginal") or (
            str(capture) + "." + str(row.get("ExifIFD:SubSecTimeOriginal", "")) +
            str(row.get("ExifIFD:OffsetTimeOriginal", "")))
        key = (str(path.parent).casefold(), path.stem.casefold(), precise if capture else str(path))
        buckets.setdefault(key, []).append(path)
    groups = []
    for paths in buckets.values():
        source = next((p for p in paths if p.suffix.lower() in JPEG_SUFFIXES), paths[0])
        # A changed file creates a new group, so boxes cannot silently follow edited pixels.
        signatures = [(str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in paths]
        identity = sha256(json.dumps(signatures, ensure_ascii=False).encode()).hexdigest()
        groups.append(dict(id=identity, source=str(source), files=[str(p) for p in paths],
                           relative_files=[p.relative_to(folder.resolve()).as_posix() for p in paths],
                           signatures=signatures, name=str(source.relative_to(folder.resolve())),
                           capture=str(metadata[source].get("ExifIFD:DateTimeOriginal", "—")),
                           map_info=photo_information(metadata, source, paths),
                           location=next((location_text(metadata[p]) for p in [source]+paths if location_text(metadata[p])),""),
                           checked=False, labels=[], targets=[], detection="无法读取" if metadata[source].get("ReadError") else "未筛查", active=True))
    return groups


def validate_sources(group):
    for filename, size, mtime in group["signatures"]:
        stat = Path(filename).stat()
        if stat.st_size != size or stat.st_mtime_ns != mtime:
            raise ValueError("照片已变化，请重新导入，避免使用旧框坐标")


def source_digest(group):
    validate_sources(group)
    with Path(group['source']).open('rb') as stream:
        digest = file_digest(stream, 'sha256').hexdigest()
    validate_sources(group)
    return digest


def full_preview(group, tool=None):
    """Original JPEG bytes preserve detail and color profiles for local viewing only."""
    validate_sources(group)
    path = Path(group['source'])
    raw = path.suffix.lower() in RAW_SUFFIXES
    if raw:
        tool = tool or ExifTool()
    data = tool.embedded_jpeg(path) if raw else path.read_bytes()
    with Image.open(BytesIO(data)) as image:
        orientation = image.getexif().get(274, 1)
        width, height = image.size
    if raw and orientation == 1 and tool.orientation(path) != 1:
        with load_image(group, tool) as image, BytesIO() as stream:
            image.save(stream, 'PNG')
            return stream.getvalue(), 'image/png', *image.size, f'{path.suffix[1:].upper()} 内嵌预览'
    if orientation in {5, 6, 7, 8}:
        width, height = height, width
    return data, 'image/jpeg', width, height, f'{path.suffix[1:].upper()} 内嵌预览' if raw else '原始 JPEG'


def load_image(group: dict, tool: ExifTool | None = None, *, thumbnail_size=None) -> Image.Image:
    validate_sources(group)
    path = Path(group["source"])
    if path.suffix.lower() in RAW_SUFFIXES:
        raw_tool = tool or ExifTool()
        data = raw_tool.embedded_jpeg(path)
        with Image.open(BytesIO(data)) as image:
            embedded_orientation = image.getexif().get(274, 1)
            if thumbnail_size:
                image.draft("RGB", thumbnail_size)
            ImageOps.exif_transpose(image, in_place=True)
            oriented = image.convert("RGB")
        if embedded_orientation == 1:
            operation = {2: Image.Transpose.FLIP_LEFT_RIGHT, 3: Image.Transpose.ROTATE_180,
                         4: Image.Transpose.FLIP_TOP_BOTTOM, 5: Image.Transpose.TRANSPOSE,
                         6: Image.Transpose.ROTATE_270, 7: Image.Transpose.TRANSVERSE,
                         8: Image.Transpose.ROTATE_90}.get(raw_tool.orientation(path))
            if operation is not None:
                oriented = oriented.transpose(operation)
    else:
        with Image.open(path) as image:
            if thumbnail_size:
                image.draft("RGB", thumbnail_size)
            ImageOps.exif_transpose(image, in_place=True)
            oriented = image.convert("RGB")
    if thumbnail_size:
        oriented.thumbnail(thumbnail_size, Image.Resampling.LANCZOS)
    # Discard every EXIF, ICC and comment field; pixel orientation is now physical.
    clean = Image.new("RGB", oriented.size)
    clean.paste(oriented)
    oriented.close()
    return clean


def valid_box(box) -> list[float]:
    if len(box) != 4:
        raise ValueError("框需要四个坐标")
    import math
    if not all(math.isfinite(float(v)) for v in box):
        raise ValueError("框坐标必须为有限数字")
    x1, y1, x2, y2 = [max(0., min(1., float(v))) for v in box]
    if x2 <= x1 or y2 <= y1:
        raise ValueError("框区域为空")
    return [x1, y1, x2, y2]


@dataclass
class UploadImage:
    data: bytes
    size: tuple[int, int]
    region: list[float]
    key: str

    def map_box(self, pixels) -> list[float]:
        x, y, right, bottom = self.region
        w, h = self.size
        return valid_box([x + float(pixels[0]) / w * (right - x),
                          y + float(pixels[1]) / h * (bottom - y),
                          x + float(pixels[2]) / w * (right - x),
                          y + float(pixels[3]) / h * (bottom - y)])


def prepare_upload(image: Image.Image, box=None) -> UploadImage:
    region = valid_box(box or [0, 0, 1, 1])
    w, h = image.size
    crop = (int(region[0] * w + 1e-7), int(region[1] * h + 1e-7),
            min(w, int(region[2] * w + .999999)), min(h, int(region[3] * h + .999999)))
    region = [crop[0] / w, crop[1] / h, crop[2] / w, crop[3] / h]
    pixels = image.crop(crop)
    if min(pixels.size) < 11:
        pixels.close()
        raise ValueError("识别区域每边至少需要 11 像素，请扩大选框")
    pixels.thumbnail((8192, 8192), Image.Resampling.LANCZOS)
    if min(pixels.size) < 11:
        pixels.close()
        raise ValueError("识别区域过于细长，缩放后不足 11 像素，请扩大选框")
    try:
        pixels.info.clear()
        for _ in range(12):
            for quality in (92, 85, 75, 65, 50):
                with BytesIO() as stream:
                    pixels.save(stream, format="JPEG", quality=quality, optimize=True, exif=b'', icc_profile=None)
                    data = stream.getvalue()
                if len(data) < 1_900_000:
                    key = sha256(data + json.dumps({"region": region, "class": "B",
                                                   "version": "dongniao-v2/jpeg-v1"}, sort_keys=True).encode()).hexdigest()
                    return UploadImage(data, pixels.size, region, key)
            smaller = pixels.resize((max(11, int(pixels.width * .8)), max(11, int(pixels.height * .8))),
                                    Image.Resampling.LANCZOS)
            pixels.close()
            pixels = smaller
        raise ValueError("无法将图片压缩至 1.9 MB 以下")
    finally:
        pixels.close()


def box_area(box) -> float:
    return max(0, box[2]-box[0]) * max(0, box[3]-box[1])


def intersection_area(a, b) -> float:
    return max(0, min(a[2], b[2])-max(a[0], b[0])) * max(0, min(a[3], b[3])-max(a[1], b[1]))


def iou(a, b) -> float:
    area = intersection_area(a, b)
    union = box_area(a) + box_area(b) - area
    return area / union if union > 0 else 0.


def overlapping_boxes(a, b, threshold=.45, containment=.85) -> bool:
    smaller = min(box_area(a), box_area(b))
    return smaller > 0 and (iou(a, b) >= threshold or intersection_area(a, b)/smaller >= containment)
