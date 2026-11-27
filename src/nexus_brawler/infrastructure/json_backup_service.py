"""Timestamped JSON backup adapter implementing BackupPort."""

import json
from datetime import datetime
from pathlib import Path

from nexus_brawler import SIGNATURE
from nexus_brawler.domain.entities import AppConfig
from nexus_brawler.domain.ports import BackupPort


class JsonBackupService(BackupPort):
    """Writes SPEC.md Section 4.2 config backups under backups/."""

    def __init__(self, backup_dir: str | Path) -> None:
        self._backup_dir = Path(backup_dir)
        self._backup_dir.mkdir(parents=True, exist_ok=True)

    def create_config_backup(self, config: AppConfig, source_db: str) -> str:
        """Create a timestamped JSON backup file and return its path string."""
        now = datetime.now().astimezone()
        stamp = now.strftime("%Y%m%d_%H%M%S")
        candidate = self._backup_dir / f"config_backup_{stamp}.json"
        suffix = 1
        while candidate.exists():
            candidate = self._backup_dir / f"config_backup_{stamp}_{suffix:02d}.json"
            suffix += 1

        payload = {
            "schema_version": "1.0",
            "signature": SIGNATURE,
            "backed_up_at": now.isoformat(timespec="seconds"),
            "source_db": source_db,
            "config": {
                "master_volume": config.audio.master_volume,
                "music_volume": config.audio.music_volume,
                "sfx_volume": config.audio.sfx_volume,
                "resolution": {
                    "width": config.video.width,
                    "height": config.video.height,
                    "fullscreen": config.video.fullscreen,
                },
                "pause_on_focus_loss": config.video.pause_on_focus_loss,
                "key_bindings": dict(config.key_bindings),
            },
        }
        candidate.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        return str(candidate)
