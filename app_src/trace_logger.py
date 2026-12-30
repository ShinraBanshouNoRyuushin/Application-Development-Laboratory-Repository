import logging
import os
import re
import threading
from logging.handlers import RotatingFileHandler
from typing import Callable, Optional


_SECRET_PATTERNS = [
    re.compile(r'("?(?:access_token|refresh_token|client_secret|crypt15_key_hex|ftp_pass|password)"?\s*[:=]\s*"?)([^"\s,&}]+)', re.IGNORECASE),
    re.compile(r"(Bearer\s+)([A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE),
]


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    out = str(text)
    for pat in _SECRET_PATTERNS:
        out = pat.sub(r"\1***REDACTED***", out)
    return out


class TraceLogger:
    """Thread-safe rotating file + UI callback logger with automatic secret redaction."""

    def __init__(self, log_file: Optional[str] = None, ui_callback: Optional[Callable[[str, str], None]] = None):
        self._lock = threading.Lock()
        self._ui_callback = ui_callback
        self._logger = logging.getLogger(f"WhatsAppVaultStudio.{id(self)}")
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False
        self._logger.handlers.clear()

        if log_file:
            os.makedirs(os.path.dirname(os.path.abspath(log_file)), exist_ok=True)
            fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
            self._logger.addHandler(fh)

    def set_ui_callback(self, cb: Optional[Callable[[str, str], None]]) -> None:
        with self._lock:
            self._ui_callback = cb

    def log(self, level: str, message: str) -> None:
        safe_msg = redact_secrets(message)
        lvl = (level or "INFO").upper()
        with self._lock:
            if lvl == "ERROR":
                self._logger.error(safe_msg)
            elif lvl == "WARN":
                self._logger.warning(safe_msg)
            else:
                self._logger.info(safe_msg)
            cb = self._ui_callback
        if cb:
            try:
                cb(lvl, safe_msg)
            except Exception:
                pass

    def info(self, msg: str) -> None:
        self.log("INFO", msg)

    def success(self, msg: str) -> None:
        self.log("SUCCESS", msg)

    def warn(self, msg: str) -> None:
        self.log("WARN", msg)

    def error(self, msg: str) -> None:
        self.log("ERROR", msg)

    def close(self) -> None:
        with self._lock:
            for h in list(self._logger.handlers):
                try:
                    h.flush()
                    h.close()
                except Exception:
                    pass
                self._logger.removeHandler(h)
