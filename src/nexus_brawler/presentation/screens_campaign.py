"""Campaign screens: SlotSelect, CharacterSelect, WorldMap, and SectorSummary."""

import pygame

from nexus_brawler.domain.entities import (
    ARCHETYPE_CATALOG,
    SECTOR_CATALOG,
    LevelSnapshot,
    SaveSlot,
    SectorProgress,
)
from nexus_brawler.domain.states import GameState, LevelOutcome, SectorStatus
from nexus_brawler.presentation.theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GREEN,
    BORDER_DIM,
    DANGER_RED,
    LOGICAL_WIDTH,
    TEXT_MUTED,
    TEXT_PRIMARY,
    FontRegistry,
    hex_to_rgb,
)
from nexus_brawler.presentation.widgets import (
    UIButton,
    draw_button,
    draw_footer,
    draw_grid_background,
    draw_panel,
)


def render_slot_select(
    surface: pygame.Surface,
    fonts: FontRegistry,
    slots: list[SaveSlot],
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_SeleccionRanura (3 persistent SQLite slots)."""
    draw_grid_background(surface)
    title = fonts.title_md.render("SELECCION DE RANURA DE CAMPANA", True, ACCENT_CYAN)
    surface.blit(title, (90, 58))

    buttons: list[UIButton] = []
    card_w = 340
    gap = 40
    start_x = 90
    for idx, slot in enumerate(slots):
        cx = start_x + idx * (card_w + gap)
        rect = pygame.Rect(cx, 125, card_w, 430)
        is_sel = idx == selected_idx
        accent = ACCENT_GREEN if is_sel else (ACCENT_CYAN if slot.is_occupied else BORDER_DIM)
        draw_panel(surface, rect, title=f"RANURA 0{slot.slot_id}", accent=accent, fonts=fonts)

        if slot.is_occupied:
            lines = [
                f"ESTADO   : ACTIVA",
                f"UNIDAD   : {slot.archetype_id or 'SIN ASIGNAR'}",
                f"NIVEL    : {slot.level}",
                f"SCORE    : {slot.score}",
                f"CREDITOS : {slot.credits}",
                f"TIEMPO   : {slot.playtime_seconds}s",
            ]
        else:
            lines = [
                "ESTADO   : RANURA VACIA",
                "LISTA PARA NUEVA CAMPANA",
                "SECTOR INICIAL: SEC-01",
            ]

        for l_idx, txt in enumerate(lines):
            surf = fonts.mono_sm.render(txt, True, TEXT_PRIMARY if l_idx == 0 else TEXT_MUTED)
            surface.blit(surf, (rect.x + 18, rect.y + 72 + l_idx * 34))

        sel_rect = pygame.Rect(rect.x + 18, rect.bottom - 122, rect.width - 36, 44)
        draw_button(
            surface,
            sel_rect,
            "CARGAR RANURA" if slot.is_occupied else "INICIAR RANURA",
            selected=is_sel,
            accent=ACCENT_GREEN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(sel_rect, f"SLOT_PICK:{slot.slot_id}", "SELECCIONAR"))

        rst_rect = pygame.Rect(rect.x + 18, rect.bottom - 66, rect.width - 36, 40)
        draw_button(
            surface,
            rst_rect,
            "REINICIAR RANURA",
            selected=False,
            accent=DANGER_RED,
            font=fonts.mono_sm,
            disabled=not slot.is_occupied,
        )
        if slot.is_occupied:
            buttons.append(UIButton(rst_rect, f"SLOT_RESET:{slot.slot_id}", "REINICIAR"))

    back_rect = pygame.Rect(90, 590, 220, 44)
    draw_button(surface, back_rect, "VOLVER", selected=False, accent=ACCENT_AMBER, font=fonts.mono_md)
    buttons.append(UIButton(back_rect, "BACK", "VOLVER"))

    draw_footer(surface, fonts, "[A/D] CAMBIAR RANURA | [ENTER] CARGAR | [BACKSPACE] VOLVER", gamepad_count, GameState.SLOT_SELECT.value)
    return buttons


def render_character_select(
    surface: pygame.Surface,
    fonts: FontRegistry,
    selected_idx: int,
    slot_id: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_SeleccionPersonaje with 4 original synthetic archetypes."""
    draw_grid_background(surface)
    title = fonts.title_md.render(f"SELECCION DE ARQUETIPO // RANURA 0{slot_id}", True, ACCENT_GREEN)
    surface.blit(title, (70, 52))

    buttons: list[UIButton] = []
    card_w = 266
    gap = 24
    start_x = 70
    for idx, arch in enumerate(ARCHETYPE_CATALOG):
        cx = start_x + idx * (card_w + gap)
        rect = pygame.Rect(cx, 114, card_w, 456)
        is_sel = idx == selected_idx
        accent = hex_to_rgb(arch.accent_hex)
        draw_panel(surface, rect, title=arch.archetype_id, accent=accent if is_sel else BORDER_DIM, fonts=fonts)

        # Original geometric unit silhouette
        emblem_cx = rect.x + rect.width // 2
        emblem_cy = rect.y + 115
        pygame.draw.polygon(
            surface,
            accent,
            [
                (emblem_cx, emblem_cy - 38),
                (emblem_cx + 34, emblem_cy + 8),
                (emblem_cx + 16, emblem_cy + 40),
                (emblem_cx - 16, emblem_cy + 40),
                (emblem_cx - 34, emblem_cy + 8),
            ],
            2 if not is_sel else 0,
        )
        if is_sel:
            pygame.draw.circle(surface, (10, 10, 10), (emblem_cx, emblem_cy), 14)

        surface.blit(fonts.title_sm.render(arch.codename.split()[-1], True, TEXT_PRIMARY), (rect.x + 18, rect.y + 182))
        surface.blit(fonts.mono_xs.render(arch.role, True, accent), (rect.x + 18, rect.y + 212))

        stats = [
            ("HP ", arch.max_hp / 160.0, str(arch.max_hp)),
            ("SPD", arch.move_speed / 320.0, str(int(arch.move_speed))),
            ("ATK", arch.heavy_damage / 42.0, f"{arch.light_damage}/{arch.heavy_damage}"),
        ]
        for s_idx, (s_lbl, ratio, s_val) in enumerate(stats):
            sy = rect.y + 252 + s_idx * 40
            surface.blit(fonts.mono_sm.render(f"{s_lbl} {s_val}", True, TEXT_PRIMARY), (rect.x + 18, sy))
            pygame.draw.rect(surface, BORDER_DIM, (rect.x + 18, sy + 20, rect.width - 36, 8))
            pygame.draw.rect(surface, accent, (rect.x + 18, sy + 20, int((rect.width - 36) * min(1.0, ratio)), 8))

        pick_rect = pygame.Rect(rect.x + 18, rect.bottom - 62, rect.width - 36, 42)
        draw_button(surface, pick_rect, "DESPLEGAR", selected=is_sel, accent=accent, font=fonts.mono_md)
        buttons.append(UIButton(pick_rect, f"ARCH_PICK:{arch.archetype_id}", "DESPLEGAR"))

    back_rect = pygame.Rect(70, 594, 220, 44)
    draw_button(surface, back_rect, "VOLVER", selected=False, accent=ACCENT_AMBER, font=fonts.mono_md)
    buttons.append(UIButton(back_rect, "BACK", "VOLVER"))

    draw_footer(surface, fonts, "[A/D] ELEGIR UNIDAD | [ENTER] CONFIRMAR | [BACKSPACE] VOLVER", gamepad_count, GameState.CHARACTER_SELECT.value)
    return buttons


def render_world_map(
    surface: pygame.Surface,
    fonts: FontRegistry,
    slot: SaveSlot,
    sectors: list[SectorProgress],
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_MapaMundial tactical sector graph."""
    draw_grid_background(surface)
    header = fonts.title_md.render(
        f"MAPA TACTICO DE SECTORES // RANURA 0{slot.slot_id} ({slot.archetype_id or 'N/A'})",
        True,
        ACCENT_CYAN,
    )
    surface.blit(header, (70, 52))

    sector_map = {s.sector_id: s for s in sectors}
    buttons: list[UIButton] = []
    node_w = 250
    gap = 46
    start_x = 70
    node_y = 200

    # Connection lines between sector nodes
    for i in range(len(SECTOR_CATALOG) - 1):
        x1 = start_x + i * (node_w + gap) + node_w
        x2 = x1 + gap
        cy = node_y + 100
        pygame.draw.line(surface, ACCENT_CYAN, (x1, cy), (x2, cy), 3)

    for idx, sdef in enumerate(SECTOR_CATALOG):
        prog = sector_map.get(sdef.sector_id)
        status = prog.status if prog else SectorStatus.LOCKED
        nx = start_x + idx * (node_w + gap)
        rect = pygame.Rect(nx, node_y, node_w, 230)
        is_sel = idx == selected_idx

        if status == SectorStatus.CLEARED:
            accent = ACCENT_GREEN
        elif status == SectorStatus.UNLOCKED:
            accent = ACCENT_CYAN
        else:
            accent = BORDER_DIM

        draw_panel(surface, rect, title=sdef.sector_id, accent=ACCENT_AMBER if is_sel else accent, fonts=fonts)
        surface.blit(fonts.mono_sm.render(sdef.title.split("//")[-1].strip(), True, TEXT_PRIMARY), (nx + 16, node_y + 52))
        surface.blit(fonts.mono_sm.render(f"ESTADO : {status.value}", True, accent), (nx + 16, node_y + 88))
        surface.blit(fonts.mono_sm.render(f"OLEADAS: {sdef.wave_count}", True, TEXT_MUTED), (nx + 16, node_y + 118))
        best_score = prog.best_score if prog else 0
        surface.blit(fonts.mono_sm.render(f"RECORD : {best_score}", True, TEXT_MUTED), (nx + 16, node_y + 146))

        enter_rect = pygame.Rect(nx + 16, rect.bottom - 52, node_w - 32, 36)
        draw_button(
            surface,
            enter_rect,
            "BLOQUEADO" if status == SectorStatus.LOCKED else "INICIAR",
            selected=is_sel,
            accent=accent,
            font=fonts.mono_sm,
            disabled=(status == SectorStatus.LOCKED),
        )
        if status != SectorStatus.LOCKED:
            buttons.append(UIButton(enter_rect, f"SECTOR_START:{sdef.sector_id}", "INICIAR"))

    change_rect = pygame.Rect(70, 510, 280, 46)
    draw_button(surface, change_rect, "CAMBIAR ARQUETIPO", selected=False, accent=ACCENT_CYAN, font=fonts.mono_md)
    buttons.append(UIButton(change_rect, "MAP_CHANGE_ARCH", "CAMBIAR ARQUETIPO"))

    menu_rect = pygame.Rect(374, 510, 260, 46)
    draw_button(surface, menu_rect, "MENU PRINCIPAL", selected=False, accent=ACCENT_AMBER, font=fonts.mono_md)
    buttons.append(UIButton(menu_rect, "MAP_TO_MENU", "MENU PRINCIPAL"))

    draw_footer(surface, fonts, "[A/D] ELEGIR SECTOR | [ENTER] DESPLEGAR | [BACKSPACE] MENU", gamepad_count, GameState.WORLD_MAP.value)
    return buttons


def render_sector_summary(
    surface: pygame.Surface,
    fonts: FontRegistry,
    snapshot: LevelSnapshot | None,
    selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render Pantalla_ResumenSector after victory or defeat."""
    draw_grid_background(surface)
    victory = snapshot is not None and snapshot.outcome == LevelOutcome.VICTORY
    accent = ACCENT_GREEN if victory else DANGER_RED
    title = "SECTOR COMPLETADO // VICTORIA" if victory else "DESPLIEGUE INTERRUMPIDO // DERROTA"

    panel = pygame.Rect((LOGICAL_WIDTH - 680) // 2, 140, 680, 390)
    draw_panel(surface, panel, title=title, accent=accent, fonts=fonts)

    score = snapshot.score if snapshot else 0
    elapsed = snapshot.elapsed_seconds if snapshot else 0.0
    sector_id = snapshot.sector_id if snapshot else "-"
    lines = [
        f"SECTOR          : {sector_id}",
        f"PUNTUACION      : {score}",
        f"TIEMPO          : {elapsed:05.2f} s",
        f"PROGRESO        : {'GUARDADO Y SIGUIENTE SECTOR DESBLOQUEADO' if victory else 'SIN DESBLOQUEO NUEVO'}",
    ]
    for i, txt in enumerate(lines):
        surface.blit(fonts.mono_md.render(txt, True, TEXT_PRIMARY), (panel.x + 34, panel.y + 84 + i * 44))

    cont_rect = pygame.Rect(panel.x + 40, panel.bottom - 76, 280, 48)
    retry_rect = pygame.Rect(panel.right - 320, panel.bottom - 76, 280, 48)
    draw_button(surface, cont_rect, "CONTINUAR AL MAPA", selected=(selected_idx == 0), accent=ACCENT_GREEN, font=fonts.mono_md)
    draw_button(surface, retry_rect, "REINTENTAR SECTOR", selected=(selected_idx == 1), accent=ACCENT_AMBER, font=fonts.mono_md)

    draw_footer(surface, fonts, "[A/D] ELEGIR | [ENTER] CONFIRMAR", gamepad_count, GameState.SECTOR_SUMMARY.value)
    return [
        UIButton(cont_rect, "SUMMARY_MAP", "CONTINUAR"),
        UIButton(retry_rect, "SUMMARY_RETRY", "REINTENTAR"),
    ]
