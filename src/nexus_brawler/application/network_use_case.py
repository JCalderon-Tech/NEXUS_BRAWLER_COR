"""Non-blocking local-first network use case."""

from nexus_brawler.domain.ports import LoggerPort, NetworkPort
from nexus_brawler.domain.state_machine import StateMachine
from nexus_brawler.domain.states import GameState, NetworkStatus


class NetworkUseCase:
    """Coordinates non-blocking online connectivity probe and clean cancellation."""

    def __init__(
        self,
        state_machine: StateMachine,
        network_port: NetworkPort,
        logger: LoggerPort,
    ) -> None:
        self._state_machine = state_machine
        self._network_port = network_port
        self._logger = logger
        self._status: NetworkStatus = NetworkStatus.OFFLINE
        self._message: str = "LOCAL_ONLY"

    @property
    def status(self) -> NetworkStatus:
        return self._status

    @property
    def message(self) -> str:
        return self._message

    def start_online_check(self) -> None:
        """Begin non-blocking connectivity attempt from MODE_SELECT."""
        self._state_machine.enter_online_connecting()
        self._network_port.begin_connect()
        self._status = NetworkStatus.CONNECTING
        self._message = "PROBING_GATEWAY"
        self._logger.log("INFO", "NETWORK", "Iniciando verificacion de conectividad local-first")

    def poll(self, dt: float) -> tuple[NetworkStatus, str]:
        """Advance connectivity probe without blocking render frames."""
        status, message = self._network_port.poll_status(dt)
        self._status = status
        self._message = message

        if self._state_machine.state == GameState.ONLINE_CONNECTING:
            if status == NetworkStatus.CONNECTED:
                self._state_machine.on_online_connected()
                self._logger.log("INFO", "NETWORK", f"Conectado: {message}")
            elif status == NetworkStatus.ERROR_RETRY:
                self._state_machine.on_online_error()
                self._logger.log("WARN", "NETWORK", f"Error de conectividad: {message}")

        return status, message

    def cancel_and_return(self) -> GameState:
        """Cancel or dismiss online state and return cleanly to MAIN_MENU."""
        self._network_port.cancel()
        target = self._state_machine.cancel_online()
        self._status = NetworkStatus.CANCELLED
        self._message = "CANCELLED_BY_USER"
        self._logger.log("INFO", "NETWORK", "Flujo en linea cancelado; retorno limpio al menu")
        return target
