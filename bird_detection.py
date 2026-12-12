"""YOLOX-S CPU inference, following the official ONNX example."""
from pathlib import Path
import sys
from runtime_dependencies import enable_project_dependencies
enable_project_dependencies()
import numpy as np
from PIL import Image
from bird_images import box_area, overlapping_boxes, valid_box


def suppress(boxes, threshold=.45):
    kept = []
    for candidate in sorted(boxes, key=lambda b: (box_area(b["box"]), b["score"]), reverse=True):
        if all(not overlapping_boxes(candidate["box"], b["box"], threshold) for b in kept):
            kept.append(candidate)
    return kept


class BirdDetector:
    def __init__(self, model: Path | None = None):
        from runtime_dependencies import enable_project_dependencies
        enable_project_dependencies()
        import onnxruntime as ort
        ort.disable_telemetry_events()
        root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        model = model or root / "models" / "yolox_s.onnx"
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self.name = self.session.get_inputs()[0].name
        self.grids = np.concatenate([np.stack(np.meshgrid(np.arange(640//s), np.arange(640//s)), axis=2).reshape(-1, 2)
                                     for s in (8, 16, 32)])
        self.strides = np.concatenate([np.full((640//s)**2, s) for s in (8, 16, 32)])[:, None]

    def _infer(self, image, region, threshold):
        width, height = image.size
        ratio = min(640 / width, 640 / height)
        resized = image.resize((int(width*ratio), int(height*ratio)), Image.Resampling.BILINEAR)
        padded = np.full((640, 640, 3), 114, dtype=np.float32)
        padded[:resized.height, :resized.width] = np.asarray(resized)[:, :, ::-1]
        tensor = np.ascontiguousarray(padded.transpose(2, 0, 1)[None])
        output = self.session.run(None, {self.name: tensor})[0][0].copy()
        if output.shape != (8400, 85):
            raise ValueError(f"模型输出形状不符：{output.shape}")
        scores = output[:, 4] * output[:, 19]  # COCO bird class index 14 + five box/object columns.
        output[:, :2] = (output[:, :2] + self.grids) * self.strides
        output[:, 2:4] = np.exp(output[:, 2:4]) * self.strides
        found = []
        for row, score in zip(output[scores >= threshold], scores[scores >= threshold]):
            x1, y1 = (row[:2] - row[2:4]/2) / ratio
            x2, y2 = (row[:2] + row[2:4]/2) / ratio
            x, y, r, b = region
            try:
                box = valid_box([x+x1/width*(r-x), y+y1/height*(b-y),
                                 x+x2/width*(r-x), y+y2/height*(b-y)])
            except ValueError:
                continue  # Padding-only predictions have no visible area.
            found.append(dict(box=box, score=float(score)))
        return suppress(found)

    def detect(self, image, threshold=.20):
        regions = [(0, 0, 1, 1), (0, 0, .6, .6), (.4, 0, 1, .6),
                   (0, .4, .6, 1), (.4, .4, 1, 1)]
        found = []
        for region in regions:
            w, h = image.size
            crop = tuple(round(v * (w if i % 2 == 0 else h)) for i, v in enumerate(region))
            actual = [crop[0]/w, crop[1]/h, crop[2]/w, crop[3]/h]
            found.extend(self._infer(image.crop(crop), actual, threshold))
        return suppress(found)
