"""Clean shutdown use case guaranteeing resource release order."""

from datetime import datetime

from nexus_brawler.domain.entities import AppConfig
from nexus_brawler.domain.ports import AudioPort, ConfigRepository, InputPort, LoggerPort
from nexus_brawler.domain.state_machine import StateMachine


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class ShutdownUseCase:
    """Persists final state and releases audio, input, and log resources in order."""

    def __init__(
        self,
        state_machine: StateMachine,
        config_repo: ConfigRepository,
        audio_port: AudioPort,
        input_port: InputPort,
        logger: LoggerPort,
    ) -> None:
        self._state_machine = state_machine
        self._config_repo = config_repo
        self._audio_port = audio_port
        self._input_port = input_port
        self._logger = logger

    def execute(self, config: AppConfig, session_id: str, exit_code: int = 0) -> None:
        """Flush configuration and session audit, then shut down subsystems."""
        self._state_machine.confirm_exit_app()
        config.updated_at = _now_iso()
        self._config_repo.save_config(config)
        self._config_repo.record_session_end(
            session_id=session_id,
            ended_at=_now_iso(),
            exit_code=exit_code,
            notes="CLEAN_SHUTDOWN",
        )
        self._logger.log("INFO", "SHUTDOWN", "Cierre limpio: liberando audio, entrada y bitacora")
        self._audio_port.shutdown()
        self._input_port.shutdown()
        self._logger.close()
