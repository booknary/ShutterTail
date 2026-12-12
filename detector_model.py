"""Resolve an independently obtained YOLOX-S model; never ship the weights."""
from hashlib import file_digest
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
from urllib.error import URLError

URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.onnx"
DIGEST = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
SIZE = 35858002


def cache_path():
    return Path(os.environ["LOCALAPPDATA"]) / "ShutterTail" / "models" / "yolox_s.onnx"


def local_path():
    root = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
    return root / "models" / "yolox_s.onnx"


def verified(path):
    if not path.is_file() or path.stat().st_size != SIZE:
        return False
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest() == DIGEST


def model_path():
    for path in (local_path(), cache_path()):
        if verified(path):
            return path
    raise FileNotFoundError("缺少匹配的 YOLOX-S 模型，请点本地识别下载，或将官方文件放到 " + str(local_path()))


def available():
    try:
        model_path()
        return True
    except FileNotFoundError:
        if cache_path().exists():
            raise ValueError(f"模型校验失败，请先移走 {cache_path()} 再试")
        return False


def download_model(cancelled=lambda: False):
    target = cache_path()
    if verified(target):
        return True
    if target.exists():
        raise ValueError(f"已有模型校验失败，请先移走该文件再试：{target}")
    target.parent.mkdir(exist_ok=True, parents=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=target.parent, delete=False) as output:
            temporary = Path(output.name)
            with urlopen(URL, timeout=40) as response:
                if not response.geturl().startswith("https://"):
                    raise ValueError("模型下载未使用 HTTPS")
                while block := response.read(256 * 1024):
                    if cancelled():
                        return False
                    if output.tell() + len(block) > SIZE:
                        raise ValueError("模型大小异常，已停止下载")
                    output.write(block)
        if not verified(temporary):
            raise ValueError("模型下载不完整或 SHA-256 校验失败，未加载")
        # Windows rename fails if another instance has already installed a file.
        if cancelled():
            return False
        temporary.rename(target)
        return True
    except (URLError, TimeoutError) as exc:
        raise RuntimeError(f"无法下载模型，可从官方手动下载到 {local_path()}。{exc.reason if isinstance(exc, URLError) else exc}") from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
