"""Timestamped structured file logger implementing LoggerPort."""

from datetime import datetime
from pathlib import Path
from typing import TextIO

from nexus_brawler.domain.ports import LoggerPort


class TimestampLogger(LoggerPort):
    """Writes ISO-8601 structured diagnostic logs to logs/nexus_YYYYMMDD_HHMMSS.log."""

    def __init__(self, log_dir: str | Path) -> None:
        self._log_dir = Path(log_dir)
        self._log_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        target = self._log_dir / f"nexus_{stamp}.log"
        suffix = 1
        while target.exists():
            target = self._log_dir / f"nexus_{stamp}_{suffix:02d}.log"
            suffix += 1
        self._log_path = target
        self._stream: TextIO | None = target.open("a", encoding="utf-8")

    @property
    def log_path(self) -> Path:
        return self._log_path

    def log(self, level: str, component: str, message: str) -> None:
        if self._stream is None or self._stream.closed:
            return
        ts = datetime.now().astimezone().isoformat(timespec="milliseconds")
        self._stream.write(f"{ts} | {level.upper()} | {component.upper()} | {message}\n")
        self._stream.flush()

    def close(self) -> None:
        if self._stream is not None and not self._stream.closed:
            self._stream.flush()
            self._stream.close()
        self._stream = None
