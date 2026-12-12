"""Content-addressed local detection cache; separate from cloud responses."""
from hashlib import file_digest, sha256
from pathlib import Path
import sys
from bird_images import validate_sources


def model_identity():
    path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "models/yolox_s.onnx"
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def detection_key(group, model):
    validate_sources(group)
    with Path(group["source"]).open("rb") as source:
        content = file_digest(source, "sha256").hexdigest()
    validate_sources(group)
    # Bump whenever preprocessing, tile geometry, thresholds, or suppression changes.
    settings = "yolox-s-five-regions-v1|640|0.20|iou=.45|containment=.85|area-first"
    return "local:" + sha256((model + "|" + content + "|" + settings).encode()).hexdigest()
