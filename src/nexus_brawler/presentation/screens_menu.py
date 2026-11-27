"""Menu, Settings, Network, Extras, and Exit screens for NEXUS_BRAWLER_CORE."""

import math
import pygame

from nexus_brawler import APP_NAME
from nexus_brawler.domain.entities import DEFAULT_KEY_BINDINGS, AppConfig, INTRO_AUTO_ADVANCE_SECONDS
from nexus_brawler.domain.states import GameState, NetworkStatus, SettingsTab
from nexus_brawler.presentation.theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GREEN,
    DANGER_RED,
    LOGICAL_HEIGHT,
    LOGICAL_WIDTH,
    SIGNATURE_TEXT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    FontRegistry,
)
from nexus_brawler.presentation.widgets import (
    UIButton,
    draw_button,
    draw_discrete_stepper,
    draw_footer,
    draw_grid_background,
    draw_modal_dialog,
    draw_panel,
)


def render_intro(surface: pygame.Surface, fonts: FontRegistry, elapsed: float) -> list[UIButton]:
    """Render Pantalla_Intro with original geometric NEXUS emblem."""
    draw_grid_background(surface)
    cx, cy = LOGICAL_WIDTH // 2, 260
    pulse = 68 + int(8 * math.sin(elapsed * 4.0))
    pygame.draw.polygon(
        surface,
        ACCENT_CYAN,
        [(cx, cy - pulse), (cx + pulse, cy), (cx, cy + pulse), (cx - pulse, cy)],
        3,
    )
    pygame.draw.circle(surface, ACCENT_GREEN, (cx, cy), 22, 2)

    title = fonts.title_lg.render(APP_NAME, True, ACCENT_GREEN)
    surface.blit(title, ((LOGICAL_WIDTH - title.get_width()) // 2, 370))

    sig = fonts.mono_md.render(SIGNATURE_TEXT, True, ACCENT_CYAN)
    surface.blit(sig, ((LOGICAL_WIDTH - sig.get_width()) // 2, 430))

    prompt = fonts.mono_md.render("PRESIONA [ENTER] / [ESPACIO] O CLIC PARA INICIAR", True, TEXT_PRIMARY)
    surface.blit(prompt, ((LOGICAL_WIDTH - prompt.get_width()) // 2, 510))

    pct = min(1.0, elapsed / INTRO_AUTO_ADVANCE_SECONDS)
    bar_rect = pygame.Rect((LOGICAL_WIDTH - 360) // 2, 558, 360, 8)
    pygame.draw.rect(surface, (30, 40, 50), bar_rect)
    pygame.draw.rect(surface, ACCENT_GREEN, (bar_rect.x, bar_rect.y, int(360 * pct), 8))

    btn_rect = pygame.Rect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT)
    draw_footer(surface, fonts, "BOOT SEQUENCE ACTIVE", 0, GameState.INTRO.value)
    return [UIButton(btn_rect, "INTRO_SKIP", "INICIAR")]


def render_main_menu(
    surface: pygame.Surface,
    fonts: FontRegistry,
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_MenuPrincipal."""
    draw_grid_background(surface)
    title = fonts.title_lg.render(APP_NAME, True, ACCENT_GREEN)
    surface.blit(title, (90, 90))
    sub = fonts.mono_md.render("MOTOR TACTICO 2.5D // ARQUITECTURA CLEAN ROOM", True, ACCENT_CYAN)
    surface.blit(sub, (92, 148))

    items = [
        ("MENU_MODES", "MODO DE JUEGO"),
        ("MENU_SETTINGS", "CONFIGURACION"),
        ("MENU_EXTRAS", "EXTRAS & TELEMETRIA"),
        ("MENU_EXIT", "SALIR DEL SISTEMA"),
    ]
    buttons: list[UIButton] = []
    panel_rect = pygame.Rect(90, 210, 440, 360)
    draw_panel(surface, panel_rect, title="PANEL PRINCIPAL", accent=ACCENT_GREEN, fonts=fonts)

    for idx, (action_id, label) in enumerate(items):
        rect = pygame.Rect(114, 266 + idx * 70, 392, 52)
        draw_button(
            surface,
            rect,
            label,
            selected=(idx == selected_idx),
            accent=ACCENT_AMBER if action_id == "MENU_EXIT" else ACCENT_GREEN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(rect, action_id, label))

    info_rect = pygame.Rect(580, 210, 610, 360)
    draw_panel(surface, info_rect, title="ESTADO DE SISTEMA", accent=ACCENT_CYAN, fonts=fonts)
    lines = [
        "ARQUITECTURA    : CLEAN ARCHITECTURE (4 CAPAS)",
        "RENDERIZADO     : 60 FPS DETERMINISTA (2.5D)",
        "PERSISTENCIA    : SQLITE WAL + BACKUP TIMESTAMP",
        "CONTROLADORES   : TECLADO + GAMEPAD HOT-PLUG",
        "RED             : LOCAL-FIRST NO BLOQUEANTE",
        "DISENO          : NEXUS_CALDERON HIGH-CONTRAST",
    ]
    for i, text in enumerate(lines):
        surf = fonts.mono_md.render(text, True, TEXT_PRIMARY if i % 2 == 0 else TEXT_MUTED)
        surface.blit(surf, (info_rect.x + 24, info_rect.y + 74 + i * 42))

    draw_footer(surface, fonts, "[W/S o FLECHAS] NAVEGAR | [ENTER] CONFIRMAR", gamepad_count, GameState.MAIN_MENU.value)
    return buttons


def render_mode_select(
    surface: pygame.Surface,
    fonts: FontRegistry,
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_SeleccionModo."""
    draw_grid_background(surface)
    panel = pygame.Rect(240, 140, 800, 430)
    draw_panel(surface, panel, title="SELECCION DE MODO OPERATIVO", accent=ACCENT_CYAN, fonts=fonts)

    options = [
        ("MODE_LOCAL", "MODO LOCAL // CAMPANA POR SECTORES (3 RANURAS)"),
        ("MODE_ONLINE", "MODO EN LINEA // CONECTIVIDAD & MARCADORES"),
        ("BACK", "VOLVER AL MENU PRINCIPAL"),
    ]
    buttons: list[UIButton] = []
    for idx, (action_id, label) in enumerate(options):
        rect = pygame.Rect(panel.x + 40, panel.y + 84 + idx * 92, 720, 64)
        accent = ACCENT_GREEN if idx == 0 else (ACCENT_CYAN if idx == 1 else ACCENT_AMBER)
        draw_button(surface, rect, label, selected=(idx == selected_idx), accent=accent, font=fonts.mono_md)
        buttons.append(UIButton(rect, action_id, label))

    draw_footer(surface, fonts, "[ENTER] SELECCIONAR | [BACKSPACE/ESC] VOLVER", gamepad_count, GameState.MODE_SELECT.value)
    return buttons


def render_online_status(
    surface: pygame.Surface,
    fonts: FontRegistry,
    state: GameState,
    net_status: NetworkStatus,
    message: str,
    gamepad_count: int,
) -> list[UIButton]:
    """Render ONLINE_CONNECTING or ONLINE_ERROR non-blocking modal screen."""
    draw_grid_background(surface)
    is_error = state == GameState.ONLINE_ERROR or net_status == NetworkStatus.ERROR_RETRY
    accent = ACCENT_AMBER if is_error else ACCENT_CYAN
    title = "ESTADO DE RED // ERROR RECUPERABLE" if is_error else "CONECTANDO AL NODO EN LINEA..."
    lines = [
        f"ESTADO: {net_status.value}",
        f"DETALLE: {message}",
        "LA INTERFAZ PERMANECE OPERATIVA A 60 FPS.",
    ]
    return_buttons = draw_modal_dialog(
        surface,
        fonts,
        title=title,
        body_lines=lines,
        buttons_spec=[("ONLINE_CANCEL", "VOLVER AL MENU")],
        selected_idx=0,
        accent=accent,
    )
    draw_footer(surface, fonts, "[ENTER / BACKSPACE] CANCELAR Y VOLVER", gamepad_count, state.value)
    return return_buttons


def render_settings(
    surface: pygame.Surface,
    fonts: FontRegistry,
    config: AppConfig,
    active_tab: SettingsTab,
    selected_row: int,
    capturing_bind: str | None,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_Configuracion with discrete [+]/[-] controls."""
    draw_grid_background(surface)
    panel = pygame.Rect(110, 66, 1060, 588)
    draw_panel(surface, panel, title="CONFIGURACION DEL SISTEMA", accent=ACCENT_CYAN, fonts=fonts)

    buttons: list[UIButton] = []
    tabs = [
        (SettingsTab.AUDIO, "TAB_AUDIO", "1. AUDIO"),
        (SettingsTab.VIDEO, "TAB_VIDEO", "2. VIDEO"),
        (SettingsTab.CONTROLS, "TAB_CONTROLS", "3. CONTROLES"),
    ]
    for idx, (tab, action_id, label) in enumerate(tabs):
        t_rect = pygame.Rect(panel.x + 24 + idx * 230, panel.y + 58, 210, 42)
        draw_button(
            surface,
            t_rect,
            label,
            selected=(tab == active_tab),
            accent=ACCENT_GREEN if tab == active_tab else ACCENT_CYAN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(t_rect, action_id, label))

    y0 = panel.y + 124
    w_row = 1012
    if active_tab == SettingsTab.AUDIO:
        rows = [
            ("VOLUMEN GENERAL", f"{config.audio.master_volume}%", config.audio.master_volume / 100.0, "AUDIO_MASTER_MINUS", "AUDIO_MASTER_PLUS"),
            ("VOLUMEN MUSICA", f"{config.audio.music_volume}%", config.audio.music_volume / 100.0, "AUDIO_MUSIC_MINUS", "AUDIO_MUSIC_PLUS"),
            ("VOLUMEN EFECTOS (SFX)", f"{config.audio.sfx_volume}%", config.audio.sfx_volume / 100.0, "AUDIO_SFX_MINUS", "AUDIO_SFX_PLUS"),
        ]
        for idx, (lbl, val, ratio, m_id, p_id) in enumerate(rows):
            buttons.extend(
                draw_discrete_stepper(
                    surface,
                    panel.x + 24,
                    y0 + idx * 72,
                    w_row,
                    lbl,
                    val,
                    ratio,
                    fonts,
                    selected=(selected_row == idx),
                    minus_id=m_id,
                    plus_id=p_id,
                )
            )
    elif active_tab == SettingsTab.VIDEO:
        res_text = f"{config.video.width}x{config.video.height}"
        buttons.extend(
            draw_discrete_stepper(
                surface,
                panel.x + 24,
                y0,
                w_row,
                "RESOLUCION DE PANTALLA",
                res_text,
                None,
                fonts,
                selected=(selected_row == 0),
                minus_id="VIDEO_RES_PREV",
                plus_id="VIDEO_RES_NEXT",
            )
        )
        fs_rect = pygame.Rect(panel.x + 24, y0 + 76, w_row, 54)
        draw_button(
            surface,
            fs_rect,
            f"MODO PANTALLA COMPLETA: {'ACTIVADO' if config.video.fullscreen else 'VENTANA'}",
            selected=(selected_row == 1),
            accent=ACCENT_CYAN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(fs_rect, "VIDEO_TOGGLE_FS", "FULLSCREEN"))

        focus_rect = pygame.Rect(panel.x + 24, y0 + 152, w_row, 54)
        draw_button(
            surface,
            focus_rect,
            f"PAUSA AUTOMATICA AL PERDER FOCO (ALT+TAB): {'SI' if config.video.pause_on_focus_loss else 'NO'}",
            selected=(selected_row == 2),
            accent=ACCENT_GREEN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(focus_rect, "VIDEO_TOGGLE_FOCUS", "FOCUS"))
    else:
        bind_keys = list(DEFAULT_KEY_BINDINGS.keys())
        for idx, action_key in enumerate(bind_keys):
            col = idx % 2
            row = idx // 2
            bx = panel.x + 24 + col * 512
            by = y0 + row * 56
            rect = pygame.Rect(bx, by, 496, 46)
            is_cap = capturing_bind == action_key
            cur_val = "PULSA UNA TECLA..." if is_cap else config.key_bindings.get(action_key, "-")
            draw_button(
                surface,
                rect,
                f"{action_key:<14} : {cur_val}",
                selected=(selected_row == idx or is_cap),
                accent=ACCENT_AMBER if is_cap else ACCENT_CYAN,
                font=fonts.mono_sm,
            )
            buttons.append(UIButton(rect, f"REBIND:{action_key}", action_key))

        pad_info = fonts.mono_sm.render(
            f"MANDOS DETECTADOS EN CALIENTE: {gamepad_count} (PLUG & PLAY ACTIVO)",
            True,
            ACCENT_GREEN if gamepad_count > 0 else TEXT_MUTED,
        )
        surface.blit(pad_info, (panel.x + 24, panel.bottom - 102))

    back_rect = pygame.Rect(panel.x + 24, panel.bottom - 64, 240, 44)
    draw_button(surface, back_rect, "GUARDAR Y VOLVER", selected=False, accent=ACCENT_AMBER, font=fonts.mono_md)
    buttons.append(UIButton(back_rect, "BACK", "VOLVER"))

    draw_footer(surface, fonts, "[A/D o -/+] AJUSTAR | [TAB] CAMBIAR PESTAÑA | [ESC/BACKSPACE] VOLVER", gamepad_count, GameState.SETTINGS.value)
    return buttons


def render_video_confirm_overlay(
    surface: pygame.Surface,
    fonts: FontRegistry,
    remaining_seconds: float,
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render 10-second video confirmation modal."""
    lines = [
        "SE APLICO LA NUEVA CONFIGURACION DE VIDEO.",
        f"REVERSION AUTOMATICA EN: {remaining_seconds:04.1f} SEGUNDOS",
        "CONFIRMA SI LA IMAGEN ES CORRECTA.",
    ]
    buttons = draw_modal_dialog(
        surface,
        fonts,
        title="CONFIRMAR MODO DE VIDEO",
        body_lines=lines,
        buttons_spec=[("VIDEO_CONFIRM_YES", "CONFIRMAR"), ("VIDEO_CONFIRM_NO", "REVERTIR")],
        selected_idx=selected_idx,
        accent=ACCENT_AMBER,
    )
    draw_footer(surface, fonts, "[ENTER] CONFIRMAR | [BACKSPACE] REVERTIR", gamepad_count, GameState.VIDEO_CONFIRM.value)
    return buttons


def render_extras(surface: pygame.Surface, fonts: FontRegistry, gamepad_count: int) -> list[UIButton]:
    """Render Pantalla_Extras with original NEXUS technical documentation."""
    draw_grid_background(surface)
    panel = pygame.Rect(140, 90, 1000, 530)
    draw_panel(surface, panel, title="EXTRAS // MANUAL DE SISTEMA NEXUS", accent=ACCENT_GREEN, fonts=fonts)

    rows = [
        "SISTEMA DE COMBATE 2.5D:",
        "  - MOVIMIENTO EN PLANO X/Y: W A S D o FLECHAS",
        "  - ATAQUE LIGERO / FUERTE : J / K",
        "  - SALTO (EJE Z) / GUARDIA: ESPACIO / L",
        "  - PAUSA TACTICA          : ESC",
        "",
        "RESILIENCIA DE RECURSOS:",
        "  - RESPALDO JSON AUTOMATICO AL ARRANCAR EN backups/",
        "  - BITACORA ISO-8601 EN logs/",
        "  - PERSISTENCIA ACID SQLITE EN data/nexus_brawler.db",
    ]
    for i, text in enumerate(rows):
        color = ACCENT_CYAN if text.endswith(":") else TEXT_PRIMARY
        surface.blit(fonts.mono_md.render(text, True, color), (panel.x + 30, panel.y + 74 + i * 34))

    back_rect = pygame.Rect(panel.x + 30, panel.bottom - 68, 220, 44)
    draw_button(surface, back_rect, "VOLVER", selected=True, accent=ACCENT_AMBER, font=fonts.mono_md)
    draw_footer(surface, fonts, "[ENTER / BACKSPACE] VOLVER", gamepad_count, GameState.EXTRAS.value)
    return [UIButton(back_rect, "BACK", "VOLVER")]


def render_exit_app_confirm(
    surface: pygame.Surface,
    fonts: FontRegistry,
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Dialogo_Salida before clean application teardown."""
    buttons = draw_modal_dialog(
        surface,
        fonts,
        title="CONFIRMAR SALIDA DEL SISTEMA",
        body_lines=[
            "SE GUARDARA LA CONFIGURACION Y SE CERRARA LA SESION.",
            "DESEAS FINALIZAR NEXUS_BRAWLER_CORE?",
        ],
        buttons_spec=[("APP_EXIT_YES", "CONFIRMAR SALIDA"), ("APP_EXIT_NO", "CANCELAR")],
        selected_idx=selected_idx,
        accent=DANGER_RED,
    )
    draw_footer(surface, fonts, "[A/D] CAMBIAR | [ENTER] CONFIRMAR", gamepad_count, GameState.EXIT_CONFIRM_APP.value)
    return buttons
