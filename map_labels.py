"""Read label anchors from OSM Shortbread v1 Mapbox Vector Tiles (MVT 2.1)."""
def _varint(data, pos):
    value = 0
    for shift in range(0, 70, 7):
        if pos >= len(data):
            break
        byte = data[pos]
        pos += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, pos
    raise ValueError("标注瓦片整数编码无效")


def _fields(data):
    pos = 0
    while pos < len(data):
        tag, pos = _varint(data, pos)
        wire = tag & 7
        if wire == 0:
            value, pos = _varint(data, pos)
        else:
            if wire == 2:
                size, pos = _varint(data, pos)
            elif wire in (1, 5):
                size = 8 if wire == 1 else 4
            else:
                raise ValueError("标注瓦片字段无效")
            end = pos + size
            if end > len(data):
                raise ValueError("标注瓦片不完整")
            value, pos = data[pos:end], end
        yield tag >> 3, value


def _packed(data):
    pos = 0
    while pos < len(data):
        number, pos = _varint(data, pos)
        yield number


def _anchor(geometry, extent):
    numbers = iter(_packed(geometry))
    x = y = 0
    inside = []
    for command in numbers:
        kind, count = command & 7, command >> 3
        if kind == 7:
            continue
        if kind not in (1, 2) or not count or count > len(geometry):
            raise ValueError("标注几何编码无效")
        for _ in range(count):
            dx, dy = next(numbers, None), next(numbers, None)
            if dy is None:
                raise ValueError("标注坐标不完整")
            x += (dx >> 1) ^ -(dx & 1)
            y += (dy >> 1) ^ -(dy & 1)
            if 0 <= x < extent and 0 <= y < extent:
                inside.append((x / extent, y / extent))
    return inside[len(inside) // 2] if inside else None


LAYERS = {b"boundary_labels": 0, b"place_labels": 0, b"water_polygons_labels": 1, b"water_lines_labels": 1,
          b"street_labels": 2, b"pois": 3}


def label_anchors(tile):
    result = []
    for field, layer in _fields(memoryview(tile)):
        if field != 3:
            continue
        # Layer names can follow the features. Keep geometry as views until needed.
        fields = list(_fields(layer))
        name = next((bytes(v) for k, v in fields if k == 1), b"")
        if name not in LAYERS:
            continue
        keys = [bytes(v) for k, v in fields if k == 3]
        values = [next((bytes(s).decode("utf-8") for t, s in _fields(v) if t == 1), "")
                  for k, v in fields if k == 4]
        extent = next((v for k, v in fields if k == 5), 4096)
        for k, feature in fields:
            if k != 2:
                continue
            attrs = dict(_fields(feature))
            pairs = iter(_packed(attrs.get(2, b"")))
            title = ""
            for key, val in zip(pairs, pairs):
                if key >= len(keys) or val >= len(values):
                    raise ValueError("标注属性索引无效")
                if keys[key] == b"name":
                    title = values[val][:96]
                    break
            if title and (point := _anchor(attrs.get(4, b""), extent)):
                result.append([LAYERS[name], title, *point])
    return result
