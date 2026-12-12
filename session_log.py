"""Bounded diagnostic logs for the current Windows account."""
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime
import os
import re


VERSION = "2026.12.12.1"


class SessionLog:
    def __init__(self, directory):
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        self.path = directory / f"session-{stamp}-{os.getpid()}.log"
        self.logger = logging.Logger("ShutterTail")
        self.handler = RotatingFileHandler(self.path, maxBytes=1024*1024, backupCount=1, encoding="utf-8")
        self.handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.logger.addHandler(self.handler)
        self.write("启动羽迹 " + VERSION)
        sessions = sorted(directory.glob("session-*.log"), reverse=True)
        for old in sessions[8:]:
            if re.fullmatch(r"session-\d{8}-\d{6}-\d{6}-\d+\.log", old.name):
                try:
                    old.unlink()
                    old.with_suffix(".log.1").unlink(missing_ok=True)
                except OSError as exc:
                    self.write(f"清理历史日志失败 ({type(exc).__name__})")

    def write(self, message, *, key="", error=False):
        if key:
            message = message.replace(key, "[已隐藏]")
        message = re.sub(r"(?i)((?:api[-_ ]?key|access_token|authorization)['\"]?\s*[:=]\s*['\"]?(?:Bearer\s+)?)[^\s,&'\"}]+",
                         r"\1[已隐藏]", message)
        self.logger.log(logging.ERROR if error else logging.INFO,
                        message.replace("\r", " ").replace("\n", " ")[:2000])

    def close(self):
        self.write("退出羽迹")
        self.handler.close()
        self.logger.removeHandler(self.handler)
