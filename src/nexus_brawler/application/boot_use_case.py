"""Boot use case: schema initialization, timestamped config backup, audio init, audit start."""

from dataclasses import dataclass
from datetime import datetime
from uuid import uuid4

from nexus_brawler.domain.entities import AppConfig, SessionAuditRecord
from nexus_brawler.domain.ports import AudioPort, BackupPort, ConfigRepository, LoggerPort


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass(frozen=True)
class BootResult:
    """Output produced by BootUseCase."""

    config: AppConfig
    backup_path: str
    audio_active: bool
    session_id: str


class BootUseCase:
    """Orchestrates application startup invariants per SPEC.md RF-01 and RNF-03."""

    def __init__(
        self,
        config_repo: ConfigRepository,
        backup_port: BackupPort,
        audio_port: AudioPort,
        logger: LoggerPort,
    ) -> None:
        self._config_repo = config_repo
        self._backup_port = backup_port
        self._audio_port = audio_port
        self._logger = logger

    def execute(self, source_db: str) -> BootResult:
        """Initialize schema, load or seed config, create backup, init audio, log session."""
        self._config_repo.initialize_schema()
        had_config = self._config_repo.has_existing_config()
        config = self._config_repo.load_config()
        if not had_config:
            config.updated_at = _now_iso()
            self._config_repo.save_config(config)

        backup_path = self._backup_port.create_config_backup(config, source_db)
        self._logger.log("INFO", "LAUNCHER", f"Backup creado: {backup_path}")

        audio_active = self._audio_port.initialize(config.audio)
        if not audio_active:
            self._logger.log(
                "WARN",
                "AUDIO",
                "Dispositivo no disponible; activado adaptador silencioso",
            )

        session_id = uuid4().hex[:12]
        self._config_repo.record_session_start(
            SessionAuditRecord(
                session_id=session_id,
                started_at=_now_iso(),
                notes="BOOT_OK",
            )
        )
        self._logger.log("INFO", "STATE", "Transicion: ARRANQUE -> INTRO")

        return BootResult(
            config=config,
            backup_path=backup_path,
            audio_active=audio_active,
            session_id=session_id,
        )
