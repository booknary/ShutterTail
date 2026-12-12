"""Render a map photo derivative from its oriented source pixels."""
from functools import lru_cache
from io import BytesIO
from math import floor, isfinite
import os
from pathlib import Path
import tempfile

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageStat

from bird_images import full_preview, valid_box, validate_sources


def watermark_lines(group, species, location):
    lines = []
    if species:
        names = [*group.get("labels", ())]
        for target in group.get("targets", ()):
            names.extend(target.get("manual", ()))
        names = list(dict.fromkeys(name.split("|")[0].strip() for name in names if name.split("|")[0].strip()))
        if names:
            lines.append(("、".join(names), True))
    if location:
        info = group.get("map_info") or {}
        gps = info.get("gps")
        if gps and all(isfinite(v) for v in gps):
            lat, lon = gps
            text = f"{abs(lat):.4f}°{'N' if lat >= 0 else 'S'}  ·  {abs(lon):.4f}°{'E' if lon >= 0 else 'W'}"
            altitude = info.get("altitude")
            if altitude is not None and isfinite(altitude):
                text += f"  ·  海拔 {altitude:.0f} m"
            lines.append((text, False))
    return lines


@lru_cache(maxsize=32)
def _font(size, bold):
    directory = Path(os.environ["SystemRoot"]) / "Fonts"
    for name in (("msyhbd.ttc", "msyh.ttc", "simsun.ttc") if bold else ("msyh.ttc", "simsun.ttc")):
        if (directory / name).is_file():
            return ImageFont.truetype(str(directory / name), size)
    raise OSError("无法载入 Windows 中文水印字体")


def _watermark(image, lines):
    if not lines:
        return
    width, height = image.size
    unit = min(width, height)
    margin = max(3, round(unit * .022))
    pad = max(3, round(unit * .011))
    available = width - 2*margin - 2*pad
    layout = []
    for text, bold in lines:
        font = _font(max(9, round(unit*(.028 if bold else .017))), bold)
        if font.getlength(text) <= available:
            layout.append((text,font,bold))
            continue
        current = ""
        for char in text:
            if current and font.getlength(current + char) > available:
                layout.append((current,font,bold))
                current = ""
            current += char
        layout.append((current,font,bold))
    line_heights = [font.getbbox(text, anchor="lt")[3] for text,font,_ in layout]
    gap = max(2, pad//2)
    plate_w = round(max(font.getlength(text) for text,font,_ in layout)) + 2*pad
    plate_h = sum(line_heights) + gap*(len(layout)-1) + 2*pad
    if plate_w > width-2*margin or plate_h > height-2*margin:
        raise ValueError("裁切区域太小，无法完整放下水印。请扩大选区或关闭水印。")
    origin = (margin, height-margin-plate_h)
    box = (*origin, margin+plate_w, height-margin)
    with image.crop(box) as background:
        with background.convert("L") as luminance:
            light = ImageStat.Stat(luminance).mean[0] >= 135
        with background.filter(ImageFilter.GaussianBlur(max(1,pad*.55))) as frost:
            with Image.new("RGB", frost.size, "#eff6ee" if light else "#203930") as tint:
                plate = Image.blend(frost, tint, .82 if light else .74)
    draw = ImageDraw.Draw(plate)
    y = pad
    for (text,font,bold), step in zip(layout,line_heights):
        color = ("#183c32" if bold else "#38574c") if light else ("#f9fbf2" if bold else "#dfebe2")
        draw.text((pad,y),text,font=font,fill=color,anchor="lt")
        y += step+gap
    with Image.new("L",plate.size) as mask:
        ImageDraw.Draw(mask).rounded_rectangle((0,0,plate_w-1,plate_h-1),radius=pad,fill=255)
        image.paste(plate,origin,mask)
    plate.close()


def render_photo(group, box, species=False, location=False):
    box = valid_box(box) if box is not None else [0,0,1,1]
    data, _, _, _, _ = full_preview(group)
    with Image.open(BytesIO(data)) as source:
        profile = source.info.get("icc_profile") if source.mode == "RGB" else None
        ImageOps.exif_transpose(source, in_place=True)
        w,h = source.size
        rect = tuple(floor(value * (w if i%2==0 else h) + .5) for i,value in enumerate(box))
        if rect[2] <= rect[0] or rect[3] <= rect[1]:
            raise ValueError("裁切区域不足一个像素")
        with source.crop(rect) as region:
            image = region.convert("RGB")
    try:
        image.info.clear()
        if profile:
            image.info["icc_profile"] = profile
        _watermark(image, watermark_lines(group,species,location))
        validate_sources(group)
        return image
    except Exception:
        image.close()
        raise


def save_jpeg(image, destination):
    destination = Path(destination)
    if destination.suffix.lower() not in {".jpg", ".jpeg"}:
        raise ValueError("请选择 .jpg 或 .jpeg 文件名")
    if destination.exists():
        raise FileExistsError("所选文件已存在，请使用新文件名")
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".shuttertail-", suffix=".tmp", delete=False) as tmp:
        path = Path(tmp.name)
    try:
        image.save(path, "JPEG", quality=95, subsampling=0, icc_profile=image.info.get("icc_profile"))
        # Windows rename is atomic and refuses an existing destination.
        os.rename(path, destination)
    finally:
        path.unlink(missing_ok=True)
