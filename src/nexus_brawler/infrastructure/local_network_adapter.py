"""Non-blocking local-first network adapter implementing NetworkPort."""

from nexus_brawler.domain.ports import NetworkPort
from nexus_brawler.domain.states import NetworkStatus


class LocalNetworkAdapter(NetworkPort):
    """Local-first connectivity probe that never blocks the 60 FPS loop."""

    def __init__(self, connect_delay_seconds: float = 1.2) -> None:
        self._delay = max(0.1, connect_delay_seconds)
        self._elapsed = 0.0
        self._active = False
        self._cancelled = False

    def begin_connect(self) -> None:
        self._elapsed = 0.0
        self._active = True
        self._cancelled = False

    def poll_status(self, dt: float) -> tuple[NetworkStatus, str]:
        if self._cancelled:
            return NetworkStatus.CANCELLED, "CONEXION CANCELADA POR USUARIO"
        if not self._active:
            return NetworkStatus.OFFLINE, "MODO LOCAL SIN CONEXION"

        self._elapsed += max(0.0, dt)
        if self._elapsed < self._delay:
            return NetworkStatus.CONNECTING, "SONDEANDO PUERTA LOCAL-FIRST..."

        self._active = False
        return NetworkStatus.ERROR_RETRY, "LOCAL_FIRST_MODE // SERVIDOR REMOTO NO CONFIGURADO"

    def cancel(self) -> None:
        self._cancelled = True
        self._active = False
