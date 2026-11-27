# SPEC.md — Especificación Funcional y de Arquitectura (`v0.1`)

- **Proyecto Objetivo:** `NEXUS_BRAWLER_CORE`
- **Firma Técnica:** `NEXUS_CALDERON // SYSTEM CORE`
- **Versión del Documento:** `v0.1` (Borrador de línea base Clean Room)
- **Fecha:** `2026-11-27`
- **Plataforma Objetivo:** Windows (x64), ejecución en Python 3 + `pygame` / `pygame-ce` (60 FPS) + SQLite

---

## 0. Alcance, Clean Room y Niveles de Evidencia

Este documento describe de forma **100 % abstracta y original** el comportamiento funcional, máquina de estados, ciclo de vida de recursos y esquemas de datos observados o especificados para una aplicación interactiva de acción 2D con progresión por sectores y persistencia local.

- **Aislamiento de Propiedad Intelectual (Clean Room):** No se incluyen nombres comerciales de terceros, personajes protegidos, textos literales de interfaz ni activos con derechos de autor. Todas las pantallas, estados, entidades y acciones se expresan mediante identificadores funcionales propios.
- **Etiquetas de trazabilidad utilizadas en esta especificación:**
  - `[VERIFICADO REA MCP Fases 0–1]`: Hecho observado directamente mediante herramientas pasivas de REA MCP (`binary_session`, `list_frida_devices`, `inspect_pcap_client`, `inspect_desktop_application`).
  - `[CONFIRMADO Flujo Bloques B–C]`: Flujo de estados y transiciones confirmado por el usuario en la especificación funcional de los bloques de menú, configuración y partida local.
  - `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]`: Comportamiento especificado por defecto ante ausencia de captura viva en Windows (por límites de host de REA MCP o ausencia de captura `.pcapng`/observación manual detallada).

---

## 1. Requisitos Funcionales y No Funcionales

### 1.1 Requisitos Funcionales (RF)

| ID | Nombre | Descripción Funcional | Nivel de Evidencia |
| :--- | :--- | :--- | :--- |
| **RF-01** | Arranque y Pantalla de Presentación | Al iniciar vía `LAUNCHER.py`, la aplicación valida el entorno, ejecuta respaldo automático con timestamp de la configuración si existe, inicializa subsistemas y muestra `Pantalla_Intro` hasta recibir una entrada de confirmación o superar el tiempo de presentación. | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-02** | Navegación del Menú Principal | Desde `Pantalla_MenuPrincipal`, el usuario puede navegar con teclado o mando hacia: `Pantalla_SeleccionModo`, `Pantalla_Configuracion`, `Pantalla_Extras` o `Dialogo_Salida`. | `[CONFIRMADO Flujo Bloques B–C]` |
| **RF-03** | Configuración de Audio, Video y Controles | En `Pantalla_Configuracion`, el usuario ajusta parámetros en 3 subsecciones: **Audio** (volumen general, música y efectos mediante controles discretos `[+]` / `[-]` aplicados en vivo), **Video** (resolución y modo ventana/pantalla completa con diálogo de confirmación temporal de `10 s` y reversión automática si no se confirma) y **Controles** (reasignación de teclado y detección en caliente de mando). | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-04** | Gestión de Ranuras de Guardado | En `Pantalla_SeleccionRanura`, el sistema expone **3 ranuras persistentes** (`SLOT_1`, `SLOT_2`, `SLOT_3`), permitiendo crear una nueva campaña, cargar una existente o reiniciar/eliminar una ranura previa confirmación explícita. | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-05** | Selección de Arquetipo Original | En `Pantalla_SeleccionPersonaje`, el usuario elige entre **4 arquetipos originales** (`NEXUS-01 VANGUARD`, `NEXUS-02 STRIKER`, `NEXUS-03 SENTINEL`, `NEXUS-04 PHANTOM`) con parámetros diferenciados de vitalidad, velocidad y potencia. | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-06** | Navegación del Mapa de Sectores | En `Pantalla_MapaMundial`, el usuario visualiza un grafo/secuencia de nodos de sector con estado (`LOCKED`, `UNLOCKED`, `CLEARED`), selecciona un sector desbloqueado para iniciar `Pantalla_Nivel`, o regresa a `Pantalla_SeleccionPersonaje` / `Pantalla_MenuPrincipal`. | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-07** | Sesión Interactiva de Combate 2D (`Pantalla_Nivel`) | Bucle de juego a 60 FPS sobre plano 2D con profundidad (ejes X e Y acotados al escenario), permitiendo desplazamiento en 8 direcciones, salto (eje Z simulado), ataque ligero/fuerte, defensa/esquiva, oleadas de entidades hostiles sintéticas, HUD táctico en tiempo real y transición a `Pantalla_ResumenSector` al completar o fallar el sector. | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-08** | Menú de Pausa y Confirmación de Salida | Durante `Pantalla_Nivel`, la acción de pausa congela la simulación lógica y abre `Menu_Pausa` con opciones: `Reanudar`, `Ajustes` (acceso directo a `Pantalla_Configuracion` en modo superpuesto) y `Salir al mapa/menú` (dispara `Dialogo_ConfirmacionSalida` antes de descartar progreso no consolidado de la oleada actual). | `[CONFIRMADO Flujo Bloques B–C]` |
| **RF-09** | Conectividad y Modo en Línea Local-First | En `Pantalla_SeleccionModo`, el acceso a modo conectado/marcadores transita por una máquina de estados de red (`OFFLINE` → `CONNECTING` → `CONNECTED` \| `CANCELLED` \| `ERROR_RETRY`). Ante fallo o cancelación, la aplicación nunca bloquea la interfaz y retorna limpiamente al menú operativo. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RF-10** | Cierre Limpio y Liberación de Recursos | Desde `Dialogo_Salida` o evento de cierre de ventana del SO, el sistema consolida configuración y progreso en SQLite, registra el cierre en bitácora, libera dispositivos de audio/entrada/ventana y termina el proceso con código `0`. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |

### 1.2 Requisitos No Funcionales (RNF)

| ID | Categoría | Requisito | Nivel de Evidencia |
| :--- | :--- | :--- | :--- |
| **RNF-01** | Rendimiento y Bucle | Bucle principal determinista a **60 FPS** (`dt` acotado) con actualización desacoplada de la tasa de refresco variable mediante paso de tiempo fijo o acotado (`max_dt <= 0.05 s`). | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RNF-02** | Arquitectura Clean + SRP | Dependencias estrictamente dirigidas hacia el centro (`presentation` → `application` → `domain`; `infrastructure` implementa puertos de `domain`; `LAUNCHER.py` ensambla el grafo de dependencias). El núcleo `domain/` no importa librerías gráficas ni de E/S. | Requisito de diseño obligatorio |
| **RNF-03** | Persistencia Atómica y Respaldo | Toda escritura en SQLite usa transacciones ACID. Al arranque (`LAUNCHER.py`), toda configuración existente se respalda con timestamp (`config_backup_YYYYMMDD_HHMMSS.json`) antes de abrir la sesión. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RNF-04** | Resiliencia de SO y Dispositivos | La aplicación tolera ausencia o desconexión de dispositivo de audio (fallback a adaptador silencioso), desconexión en caliente de mando (retiene control por teclado), pérdida de foco (`Alt+Tab`, pausando simulación/audio si está configurado) y ausencia de red. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **RNF-05** | Trazabilidad y Aislamiento Clean Room | Entorno de ejecución nativo sin dependencias de motores propietarios externos (`[VERIFICADO REA MCP Fases 0–1]`: la aplicación de referencia es nativa de Windows con 2,994 entradas y sin marcadores .NET/Unity/Unreal/Godot/Electron). La reconstrucción `NEXUS_BRAWLER_CORE` se aloja en directorio aislado con activos sintéticos originales. | `[VERIFICADO REA MCP Fases 0–1]` |

---

## 2. Flujo Completo de Usuario (Estados, Disparadores y Respuestas)

### 2.1 Diagrama de Máquina de Estados

```mermaid
stateDiagram-v2
    [*] --> Arranque_Launcher : "Ejecutar LAUNCHER.py"
    Arranque_Launcher --> Pantalla_Intro : "Entorno OK + Respaldo creado"
    Arranque_Launcher --> [*] : "Error fatal de entorno (log)"

    Pantalla_Intro --> Pantalla_MenuPrincipal : "Accion_Confirmar / Timeout"

    Pantalla_MenuPrincipal --> Pantalla_SeleccionModo : "Seleccionar Modo"
    Pantalla_MenuPrincipal --> Pantalla_Configuracion : "Seleccionar Configuracion"
    Pantalla_MenuPrincipal --> Pantalla_Extras : "Seleccionar Extras"
    Pantalla_MenuPrincipal --> Dialogo_Salida : "Accion_Salir / Cerrar Ventana"

    Pantalla_Extras --> Pantalla_MenuPrincipal : "Accion_Volver"
    Pantalla_Configuracion --> Pantalla_MenuPrincipal : "Accion_Volver (desde Menu)"
    Pantalla_Configuracion --> Menu_Pausa : "Accion_Volver (desde Pausa)"
    Pantalla_Configuracion --> Dialogo_ConfirmacionVideo : "Cambio de resolucion/modo"
    Dialogo_ConfirmacionVideo --> Pantalla_Configuracion : "Confirmar o Timeout 10s (revertir)"

    Pantalla_SeleccionModo --> Pantalla_SeleccionRanura : "Modo Local"
    Pantalla_SeleccionModo --> Estado_Red_Conectando : "Modo En Linea / Marcadores"
    Pantalla_SeleccionModo --> Pantalla_MenuPrincipal : "Accion_Volver"

    Estado_Red_Conectando --> Pantalla_MenuPrincipal : "Cancelar / Error -> Volver"
    Estado_Red_Conectando --> Pantalla_SeleccionRanura : "Conectado (si aplica)"

    Pantalla_SeleccionRanura --> Pantalla_SeleccionPersonaje : "Ranura seleccionada/creada"
    Pantalla_SeleccionRanura --> Pantalla_SeleccionModo : "Accion_Volver"

    Pantalla_SeleccionPersonaje --> Pantalla_MapaMundial : "Arquetipo confirmado"
    Pantalla_SeleccionPersonaje --> Pantalla_SeleccionRanura : "Accion_Volver"

    Pantalla_MapaMundial --> Pantalla_Nivel : "Seleccionar Sector desbloqueado"
    Pantalla_MapaMundial --> Pantalla_SeleccionPersonaje : "Cambiar Arquetipo"
    Pantalla_MapaMundial --> Pantalla_MenuPrincipal : "Accion_SalirAlMenu"

    Pantalla_Nivel --> Menu_Pausa : "Accion_Pausa / Perdida de foco"
    Pantalla_Nivel --> Pantalla_ResumenSector : "Sector completado o Derrota"

    Menu_Pausa --> Pantalla_Nivel : "Reanudar"
    Menu_Pausa --> Pantalla_Configuracion : "Ajustes"
    Menu_Pausa --> Dialogo_ConfirmacionSalida : "Salir al mapa o menu"

    Dialogo_ConfirmacionSalida --> Menu_Pausa : "Cancelar"
    Dialogo_ConfirmacionSalida --> Pantalla_MapaMundial : "Confirmar salida al mapa"
    Dialogo_ConfirmacionSalida --> Pantalla_MenuPrincipal : "Confirmar salida al menu"

    Pantalla_ResumenSector --> Pantalla_MapaMundial : "Continuar (guarda progreso)"
    Pantalla_ResumenSector --> Pantalla_Nivel : "Reintentar sector"

    Dialogo_Salida --> Pantalla_MenuPrincipal : "Cancelar"
    Dialogo_Salida --> Cierre_Limpio : "Confirmar"
    Cierre_Limpio --> [*]
```

### 2.2 Tabla de Estados, Disparadores y Respuestas del Sistema

| Estado Actual | Disparador (Input / Evento) | Precondición | Respuesta Observable del Sistema | Estado Destino | Nivel de Evidencia |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Arranque_Launcher` | Inicio de proceso | Python 3 + `pygame` disponibles | Verifica dependencias, crea carpeta de datos, genera respaldo JSON con timestamp, abre ventana e inicializa audio/SQLite. | `Pantalla_Intro` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_Intro` | `Accion_Confirmar` o `tiempo >= 3.0 s` | Ventana activa | Transiciona al menú principal e inicia música de ambiente si volumen > 0. | `Pantalla_MenuPrincipal` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_MenuPrincipal` | Navegación arriba/abajo + `Accion_Confirmar` | Ninguna | Resalta elemento activo con indicador cian/ámbar y reproduce SFX de cursor; abre la pantalla elegida. | `Pantalla_SeleccionModo` \| `Pantalla_Configuracion` \| `Pantalla_Extras` \| `Dialogo_Salida` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_Configuracion` | Botones discretos `[+]` / `[-]` en Audio | Subsección Audio activa | Ajusta volumen en pasos discretos de `10 %` (`0..100`), actualiza mezclador en vivo y persiste en SQLite. | `Pantalla_Configuracion` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_Configuracion` | Cambio de resolución o pantalla completa | Subsección Video activa | Aplica nuevo modo gráfico e inicia temporizador de `10 s` para confirmación. | `Dialogo_ConfirmacionVideo` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Dialogo_ConfirmacionVideo` | `Confirmar` o expiración de `10 s` | Cambio pendiente | Si confirma, guarda nueva configuración; si expira o cancela, revierte al modo anterior. | `Pantalla_Configuracion` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_Configuracion` | Conexión/desconexión de gamepad | En ejecución | Detecta evento de dispositivo, actualiza estado de controlador activo sin interrumpir teclado. | `Pantalla_Configuracion` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_SeleccionModo` | Seleccionar Modo Local | Ninguna | Carga inventario de ranuras desde SQLite. | `Pantalla_SeleccionRanura` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_SeleccionModo` | Seleccionar Modo En Línea | Ninguna | Inicia intento de conexión no bloqueante (`Estado_Red_Conectando`). | `Estado_Red_Conectando` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Estado_Red_Conectando` | `Accion_Cancelar` o fallo/timeout de red | Solicitud en curso | Libera socket/estado, muestra código de estado de error recuperable y habilita retorno limpio. | `Pantalla_MenuPrincipal` / `Pantalla_SeleccionModo` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_SeleccionRanura` | Seleccionar ranura + `Accion_Confirmar` | Ranura válida (1..3) | Crea o carga registro de `save_slots` y sus nodos de `sector_progress`. | `Pantalla_SeleccionPersonaje` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_SeleccionPersonaje` | Elegir arquetipo + `Accion_Confirmar` | Ranura activa | Asocia `archetype_id` a la sesión activa y actualiza estadísticas base. | `Pantalla_MapaMundial` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_MapaMundial` | Elegir nodo desbloqueado + `Accion_Confirmar` | `sector.status != LOCKED` | Inicializa oleadas del sector, resetea entidades de combate y activa simulación a 60 FPS. | `Pantalla_Nivel` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Pantalla_Nivel` | `Accion_Pausa` o pérdida de foco (`Alt+Tab`) | Nivel activo | Congela actualización física/IA de entidades, atenúa o pausa audio y renderiza capa de pausa. | `Menu_Pausa` | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Pantalla_Nivel` | Todas las oleadas derrotadas o `HP <= 0` | Nivel activo | Calcula puntuación/tiempo, desbloquea siguiente sector si hubo victoria y persiste en SQLite. | `Pantalla_ResumenSector` | `[CONFIRMADO Flujo Bloques B–C]` / `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| `Menu_Pausa` | `Reanudar` / `Ajustes` / `Salir` | Pausa activa | Reanuda simulación, abre configuración superpuesta o solicita confirmación antes de abandonar nivel. | `Pantalla_Nivel` \| `Pantalla_Configuracion` \| `Dialogo_ConfirmacionSalida` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Dialogo_ConfirmacionSalida` | `Confirmar` | Desde `Menu_Pausa` | Aborta la instancia de nivel sin sobrescribir sectores no completados y retorna al destino elegido. | `Pantalla_MapaMundial` \| `Pantalla_MenuPrincipal` | `[CONFIRMADO Flujo Bloques B–C]` |
| `Dialogo_Salida` | `Confirmar` o evento `QUIT` del SO | En menú principal | Ejecuta guardado final en SQLite, cierra logger y libera ventana/audio. | `Cierre_Limpio` | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |

---

## 3. Permisos del Sistema Operativo y Ciclo de Vida de Recursos

### 3.1 Permisos del Sistema Operativo (Windows)

| Recurso / Permiso | Requerimiento Especificado | Nivel de Evidencia |
| :--- | :--- | :--- |
| **Privilegios de ejecución (UAC)** | Ejecución en contexto de usuario estándar (`asInvoker`); **no** requiere elevación de administrador. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **Sistema de archivos** | Lectura/escritura únicamente dentro del directorio de datos local del proyecto (`data/`, `backups/`, `logs/`). Sin escritura en `System32` ni registro de Windows. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **Red / Firewall** | Modo local-first sin escucha de puertos entrantes por defecto. Cualquier consulta de red futura usa cliente saliente opcional con timeout estricto (`<= 3 s`). | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |
| **Dispositivos de entrada y audio** | Acceso estándar de usuario a teclado, controladores HID/XInput (`pygame.joystick`) y dispositivo predeterminado de salida de audio. | `[POR DEFECTO / PENDIENTE DE VERIFICACIÓN]` |

### 3.2 Ciclo de Vida de Recursos

1. **Proceso y Ventana:**
   - **Inicio:** `LAUNCHER.py` valida versión de Python, dependencias (`pygame`), crea directorios requeridos y ejecuta respaldo de configuración antes de instanciar la ventana.
   - **Foco (`ACTIVEEVENT` / `WINDOWFOCUSLOST`):** Al perder foco (`Alt+Tab`), si el usuario está en `Pantalla_Nivel`, el sistema transiciona automáticamente a `Menu_Pausa` y atenúa/pausa la pista de audio activa. Al recuperar foco, espera acción explícita (`Reanudar`) para evitar daño no intencionado al jugador.
   - **Terminación:** Al cerrar desde menú o botón de ventana, se garantiza la secuencia `flush_persistence()` → `audio.shutdown()` → `input.shutdown()` → `display.quit()` → `logger.close()`.

2. **Audio:**
   - **Inicialización:** Intento de apertura de mezclador (`44100 Hz`, 16-bit estéreo). Si el host carece de hardware de audio o falla la inicialización, se sustituye por un adaptador silencioso (`NullAudioAdapter`) sin abortar el programa.
   - **Operación:** Canales separados para `bgm` (música) y `sfx` (efectos), modulados por `master_volume * channel_volume` mediante pasos discretos de `10 %` (`[+]`/`[-]`).
   - **Recuperación de dispositivo:** Ante desconexión/error en runtime, el adaptador captura la excepción, registra advertencia en el log y mantiene la ejecución estable.

3. **Entrada (Teclado y Gamepad):**
   - Teclado siempre activo como dispositivo primario garantizado.
   - Detección en caliente (`JOYDEVICEADDED` / `JOYDEVICEREMOVED`): registra nuevos mandos automáticamente y, si un mando se desconecta en mitad de `Pantalla_Nivel`, pausa la partida y permite continuar con teclado u otro mando.

4. **Red:**
   - Máquina de estados desacoplada (`NetworkPort` en `domain/`, adaptador local/simulado en `infrastructure/`). Nunca realiza llamadas síncronas bloqueantes en el hilo de renderizado de 60 FPS.

5. **Almacenamiento:**
   - Base de datos SQLite en `data/nexus_brawler.db` con modo `WAL` o transacciones explícitas `BEGIN/COMMIT`.
   - Respaldo JSON automático en `backups/config_backup_YYYYMMDD_HHMMSS.json` generado en cada arranque desde `LAUNCHER.py`.
   - Bitácora de ejecución en `logs/nexus_YYYYMMDD_HHMMSS.log`.

---

## 4. Estructura de Datos y Formato de Salida Esperado

### 4.1 Esquema de Persistencia SQLite (`data/nexus_brawler.db`)

```sql
CREATE TABLE IF NOT EXISTS app_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    master_volume INTEGER NOT NULL DEFAULT 80,   -- 0..100 (pasos de 10)
    music_volume INTEGER NOT NULL DEFAULT 70,    -- 0..100 (pasos de 10)
    sfx_volume INTEGER NOT NULL DEFAULT 90,      -- 0..100 (pasos de 10)
    resolution_width INTEGER NOT NULL DEFAULT 1280,
    resolution_height INTEGER NOT NULL DEFAULT 720,
    fullscreen INTEGER NOT NULL DEFAULT 0,       -- 0 = ventana, 1 = fullscreen
    pause_on_focus_loss INTEGER NOT NULL DEFAULT 1,
    key_bindings_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS save_slots (
    slot_id INTEGER PRIMARY KEY CHECK (slot_id BETWEEN 1 AND 3),
    is_occupied INTEGER NOT NULL DEFAULT 0,
    archetype_id TEXT,
    level INTEGER NOT NULL DEFAULT 1,
    score INTEGER NOT NULL DEFAULT 0,
    credits INTEGER NOT NULL DEFAULT 0,
    playtime_seconds INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sector_progress (
    slot_id INTEGER NOT NULL,
    sector_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('LOCKED', 'UNLOCKED', 'CLEARED')),
    best_score INTEGER NOT NULL DEFAULT 0,
    best_time_ms INTEGER,
    PRIMARY KEY (slot_id, sector_id),
    FOREIGN KEY (slot_id) REFERENCES save_slots(slot_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS session_audit (
    session_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    exit_code INTEGER,
    notes TEXT
);
```

### 4.2 Formato de Respaldo Automático de Configuración (JSON)

Ruta: `backups/config_backup_YYYYMMDD_HHMMSS.json`

```json
{
  "schema_version": "1.0",
  "signature": "NEXUS_CALDERON // SYSTEM CORE",
  "backed_up_at": "2026-11-27T08:15:00-05:00",
  "source_db": "data/nexus_brawler.db",
  "config": {
    "master_volume": 80,
    "music_volume": 70,
    "sfx_volume": 90,
    "resolution": { "width": 1280, "height": 720, "fullscreen": false },
    "pause_on_focus_loss": true,
    "key_bindings": {
      "MOVE_UP": "W",
      "MOVE_DOWN": "S",
      "MOVE_LEFT": "A",
      "MOVE_RIGHT": "D",
      "ATTACK_LIGHT": "J",
      "ATTACK_HEAVY": "K",
      "JUMP": "SPACE",
      "GUARD": "L",
      "PAUSE": "ESCAPE",
      "CONFIRM": "RETURN",
      "CANCEL": "BACKSPACE"
    }
  }
}
```

### 4.3 Formato de Bitácora (`logs/nexus_YYYYMMDD_HHMMSS.log`)

Cada línea sigue formato estructurado ISO-8601 para auditoría de ciclo de vida:

```text
2026-11-27T08:15:00.120-05:00 | INFO | LAUNCHER | Backup creado: backups/config_backup_20261127_081500.json
2026-11-27T08:15:00.245-05:00 | INFO | STATE | Transicion: ARRANQUE -> PANTALLA_INTRO
2026-11-27T08:15:03.410-05:00 | WARN | AUDIO | Dispositivo no disponible; activado NullAudioAdapter
```

### 4.4 Entidades y Contratos de Dominio (`domain/`)

- `GameState` (Enum): `INTRO`, `MAIN_MENU`, `MODE_SELECT`, `ONLINE_CONNECTING`, `ONLINE_ERROR`, `SLOT_SELECT`, `CHARACTER_SELECT`, `WORLD_MAP`, `LEVEL`, `PAUSE_MENU`, `SETTINGS`, `VIDEO_CONFIRM`, `EXTRAS`, `SECTOR_SUMMARY`, `EXIT_CONFIRM_TO_MAP`, `EXIT_CONFIRM_APP`, `SHUTDOWN`.
- `InputAction` (Enum): `NAV_UP`, `NAV_DOWN`, `NAV_LEFT`, `NAV_RIGHT`, `CONFIRM`, `CANCEL`, `PAUSE`, `MOVE_UP`, `MOVE_DOWN`, `MOVE_LEFT`, `MOVE_RIGHT`, `ATTACK_LIGHT`, `ATTACK_HEAVY`, `JUMP`, `GUARD`.
- `AudioSettings`: `master_volume` (`0..100`, paso `10`), `music_volume` (`0..100`, paso `10`), `sfx_volume` (`0..100`, paso `10`).
- `VideoSettings`: `width`, `height`, `fullscreen`, `pending_confirmation_seconds` (`10.0` al cambiar, `0.0` estable).
- `SaveSlot`: `slot_id` (`1..3`), `is_occupied`, `archetype_id`, `level`, `score`, `credits`, `playtime_seconds`.
- `SectorNode`: `sector_id`, `order_index`, `status` (`LOCKED` | `UNLOCKED` | `CLEARED`), `best_score`, `best_time_ms`.

---

## 5. Matriz de Trazabilidad de Evidencia (`v0.1`)

| Área | Observación Real / Confirmada | Brechas / Supuestos por Defecto |
| :--- | :--- | :--- |
| **Entorno de referencia** | `[VERIFICADO REA MCP Fases 0–1]` Directorio nativo Windows con 2,994 entradas, sin marcadores .NET/Unity/Unreal/Godot/GameMaker/Electron. | No se inspeccionaron procesos vivos vía Frida ni tráfico vía TShark por ausencia de `frida_binding.node` y `tshark` en el host. |
| **Navegación de menús y partida** | `[CONFIRMADO Flujo Bloques B–C]` Jerarquía de menús (`Pantalla_Intro` → `Pantalla_MenuPrincipal` → modos/configuración/extras/salida) y flujo de campaña (`Pantalla_SeleccionRanura` → `Pantalla_SeleccionPersonaje` → `Pantalla_MapaMundial` → `Pantalla_Nivel` → `Menu_Pausa`). | Tiempos exactos de transición, cantidad exacta de ranuras (`3`) y sectores iniciales (`4`) definidos por defecto para `NEXUS_BRAWLER_CORE`. |
| **Audio, Video y Controles** | Subsecciones Audio, Video y Controles confirmadas en flujo. | Pasos discretos de `10 %`, timeout de confirmación de video de `10 s` y detección en caliente de gamepad especificados por defecto. |
| **Red, Permisos y Cierre** | Sin captura `.pcapng` ni registro de permisos UAC/Firewall en esta iteración. | Comportamiento local-first sin privilegios elevados, manejo de error de red no bloqueante y cierre limpio ACID especificados por defecto. |
