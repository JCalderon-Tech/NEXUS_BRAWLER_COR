"""2.5D combat arena renderer and Pause / Exit confirmation overlays."""

import pygame

from nexus_brawler.domain.entities import LevelSnapshot
from nexus_brawler.domain.states import GameState
from nexus_brawler.presentation.theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GREEN,
    BG_BLACK,
    BG_PANEL,
    BORDER_DIM,
    DANGER_RED,
    LOGICAL_HEIGHT,
    LOGICAL_WIDTH,
    TEXT_MUTED,
    TEXT_PRIMARY,
    FontRegistry,
)
from nexus_brawler.presentation.widgets import (
    UIButton,
    draw_button,
    draw_footer,
    draw_modal_dialog,
    draw_panel,
)


def render_level(
    surface: pygame.Surface,
    fonts: FontRegistry,
    snapshot: LevelSnapshot,
    fps: float,
    state: GameState,
    pause_selected_idx: int,
    modal_selected_idx: int,
    gamepad_count: int,
) -> list[UIButton]:
    """Render 60 FPS 2.5D arena, depth-sorted entities, HUD, and pause modals."""
    surface.fill(BG_BLACK)

    # Upper cyber skyline backdrop
    pygame.draw.rect(surface, (8, 12, 18), (0, 0, LOGICAL_WIDTH, int(snapshot.arena_y_min)))
    for bx in range(40, LOGICAL_WIDTH, 140):
        bh = 90 + ((bx * 17) % 80)
        pygame.draw.rect(surface, (14, 22, 32), (bx, int(snapshot.arena_y_min) - bh, 86, bh))
        pygame.draw.rect(surface, (0, 90, 120), (bx, int(snapshot.arena_y_min) - bh, 86, 2))

    # Walkable 2.5D floor lane with perspective grid
    floor_rect = pygame.Rect(
        0,
        int(snapshot.arena_y_min),
        LOGICAL_WIDTH,
        int(snapshot.arena_y_max - snapshot.arena_y_min) + 120,
    )
    pygame.draw.rect(surface, (13, 17, 23), floor_rect)
    pygame.draw.line(surface, ACCENT_CYAN, (0, int(snapshot.arena_y_min)), (LOGICAL_WIDTH, int(snapshot.arena_y_min)), 2)
    for gx in range(0, LOGICAL_WIDTH, 64):
        pygame.draw.line(surface, (24, 34, 46), (gx, int(snapshot.arena_y_min)), (gx, floor_rect.bottom), 1)
    for gy in range(int(snapshot.arena_y_min), floor_rect.bottom, 42):
        pygame.draw.line(surface, (24, 34, 46), (0, gy), (LOGICAL_WIDTH, gy), 1)

    # Scale X from arena_width to logical canvas width
    scale_x = LOGICAL_WIDTH / snapshot.arena_width

    # Depth-sort fighter + enemies by ground Y
    draw_queue: list[tuple[float, str, object]] = [(snapshot.fighter.y, "FIGHTER", snapshot.fighter)]
    for enemy in snapshot.enemies:
        draw_queue.append((enemy.y, "ENEMY", enemy))
    draw_queue.sort(key=lambda item: item[0])

    for _, kind, obj in draw_queue:
        if kind == "FIGHTER":
            f = snapshot.fighter
            px = int(f.x * scale_x)
            py = int(f.y)
            pz = int(f.z)
            pygame.draw.ellipse(surface, (0, 0, 0), (px - 24, py - 8, 48, 16))
            body_rect = pygame.Rect(px - 20, py - 74 - pz, 40, 70)
            body_color = ACCENT_AMBER if f.invuln_timer > 0 else ACCENT_GREEN
            pygame.draw.rect(surface, BG_PANEL, body_rect)
            pygame.draw.rect(surface, body_color, body_rect, 3)
            # Visor indicating facing direction
            visor_x = px + (6 if f.facing > 0 else -16)
            pygame.draw.rect(surface, ACCENT_CYAN, (visor_x, py - 62 - pz, 12, 8))
            if f.guarding:
                pygame.draw.circle(surface, ACCENT_CYAN, (px, py - 40 - pz), 44, 2)
            if f.active_attack_timer > 0 and f.active_attack_kind:
                arc_x = px + f.facing * 38
                arc_w = 56 if f.active_attack_kind == "HEAVY" else 38
                arc_color = ACCENT_AMBER if f.active_attack_kind == "HEAVY" else ACCENT_GREEN
                pygame.draw.rect(surface, arc_color, (arc_x - arc_w // 2, py - 56 - pz, arc_w, 20), 2)
        else:
            e = obj
            ex = int(e.x * scale_x)
            ey = int(e.y)
            pygame.draw.ellipse(surface, (0, 0, 0), (ex - 20, ey - 7, 40, 14))
            e_rect = pygame.Rect(ex - 18, ey - 62, 36, 58)
            color = (255, 255, 255) if e.hit_flash_timer > 0 else (DANGER_RED if e.kind == "STRIKER-BOT" else ACCENT_AMBER)
            pygame.draw.rect(surface, (28, 16, 20), e_rect)
            pygame.draw.rect(surface, color, e_rect, 2)
            # Mini enemy HP bar
            hp_ratio = max(0.0, e.hp / max(1, e.max_hp))
            pygame.draw.rect(surface, BORDER_DIM, (ex - 20, ey - 72, 40, 5))
            pygame.draw.rect(surface, DANGER_RED, (ex - 20, ey - 72, int(40 * hp_ratio), 5))

    # Top Tactical HUD
    hud_rect = pygame.Rect(16, 12, LOGICAL_WIDTH - 32, 66)
    draw_panel(surface, hud_rect, accent=ACCENT_GREEN)
    f = snapshot.fighter
    hp_ratio = max(0.0, f.hp / max(1, f.max_hp))
    surface.blit(fonts.title_sm.render(f"{f.archetype_id}  HP {f.hp}/{f.max_hp}", True, ACCENT_GREEN), (32, 22))
    pygame.draw.rect(surface, BORDER_DIM, (32, 50, 260, 14))
    pygame.draw.rect(surface, ACCENT_GREEN if hp_ratio > 0.35 else DANGER_RED, (32, 50, int(260 * hp_ratio), 14))

    hud_mid = fonts.mono_md.render(
        f"SECTOR {snapshot.sector_id} | OLEADA {snapshot.current_wave}/{snapshot.total_waves} | COMBO x{f.combo_count}",
        True,
        ACCENT_CYAN,
    )
    surface.blit(hud_mid, ((LOGICAL_WIDTH - hud_mid.get_width()) // 2, 32))

    hud_right = fonts.mono_md.render(
        f"SCORE {snapshot.score} | {snapshot.elapsed_seconds:05.1f}s | {fps:04.1f} FPS",
        True,
        TEXT_PRIMARY,
    )
    surface.blit(hud_right, (LOGICAL_WIDTH - hud_right.get_width() - 32, 32))

    buttons: list[UIButton] = []
    if state == GameState.PAUSE_MENU:
        overlay = pygame.Surface((LOGICAL_WIDTH, LOGICAL_HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 180))
        surface.blit(overlay, (0, 0))
        p_rect = pygame.Rect((LOGICAL_WIDTH - 440) // 2, 160, 440, 380)
        draw_panel(surface, p_rect, title="MENU DE PAUSA", accent=ACCENT_AMBER, fonts=fonts)
        options = [
            ("PAUSE_RESUME", "REANUDAR"),
            ("PAUSE_SETTINGS", "AJUSTES"),
            ("PAUSE_EXIT_MAP", "SALIR AL MAPA"),
            ("PAUSE_EXIT_MENU", "SALIR AL MENU PRINCIPAL"),
        ]
        for idx, (action_id, label) in enumerate(options):
            b_rect = pygame.Rect(p_rect.x + 36, p_rect.y + 74 + idx * 70, p_rect.width - 72, 50)
            draw_button(
                surface,
                b_rect,
                label,
                selected=(idx == pause_selected_idx),
                accent=ACCENT_GREEN if idx == 0 else ACCENT_AMBER,
                font=fonts.mono_md,
            )
            buttons.append(UIButton(b_rect, action_id, label))
    elif state in (GameState.EXIT_CONFIRM_TO_MAP, GameState.EXIT_CONFIRM_TO_MENU):
        dest_label = "AL MAPA DE SECTORES" if state == GameState.EXIT_CONFIRM_TO_MAP else "AL MENU PRINCIPAL"
        buttons = draw_modal_dialog(
            surface,
            fonts,
            title="CONFIRMAR SALIDA DEL SECTOR",
            body_lines=[
                "EL PROGRESO DE LA OLEADA ACTUAL SE DESCARTARA.",
                f"DESEAS SALIR {dest_label}?",
            ],
            buttons_spec=[("LEVEL_EXIT_YES", "CONFIRMAR"), ("LEVEL_EXIT_NO", "CANCELAR")],
            selected_idx=modal_selected_idx,
            accent=DANGER_RED,
        )

    draw_footer(
        surface,
        fonts,
        "[WASD] MOVER | [J/K] ATACAR | [ESPACIO] SALTAR | [L] GUARDIA | [ESC] PAUSA",
        gamepad_count,
        state.value,
    )
    return buttons
