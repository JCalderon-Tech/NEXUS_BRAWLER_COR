"""Reusable NEXUS_CALDERON UI widgets (panels, buttons, discrete [+]/[-] steppers, modals)."""

from dataclasses import dataclass
import pygame

from nexus_brawler.presentation.theme import (
    ACCENT_AMBER,
    ACCENT_CYAN,
    ACCENT_GREEN,
    BG_BLACK,
    BG_DARK,
    BG_PANEL,
    BG_PANEL_ALT,
    BORDER_DIM,
    GRID_LINE,
    LOGICAL_HEIGHT,
    LOGICAL_WIDTH,
    SIGNATURE_TEXT,
    TEXT_MUTED,
    TEXT_PRIMARY,
    FontRegistry,
)


@dataclass(frozen=True)
class UIButton:
    """Clickable logical UI target mapped to an action identifier."""

    rect: pygame.Rect
    action_id: str
    label: str


def draw_grid_background(surface: pygame.Surface) -> None:
    """Render dark high-contrast tactical background grid."""
    surface.fill(BG_DARK)
    for x in range(0, LOGICAL_WIDTH, 40):
        pygame.draw.line(surface, GRID_LINE, (x, 0), (x, LOGICAL_HEIGHT), 1)
    for y in range(0, LOGICAL_HEIGHT, 40):
        pygame.draw.line(surface, GRID_LINE, (0, y), (LOGICAL_WIDTH, y), 1)


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    title: str = "",
    accent: tuple[int, int, int] = ACCENT_CYAN,
    fonts: FontRegistry | None = None,
) -> None:
    """Draw a sharp-edged dark panel with neon accent top rail."""
    pygame.draw.rect(surface, BG_PANEL, rect)
    pygame.draw.rect(surface, BORDER_DIM, rect, 1)
    pygame.draw.rect(surface, accent, (rect.x, rect.y, rect.width, 3))
    if title and fonts is not None:
        txt = fonts.title_sm.render(title, True, accent)
        surface.blit(txt, (rect.x + 16, rect.y + 12))


def draw_button(
    surface: pygame.Surface,
    rect: pygame.Rect,
    label: str,
    selected: bool = False,
    accent: tuple[int, int, int] = ACCENT_GREEN,
    font: pygame.font.Font | None = None,
    disabled: bool = False,
) -> None:
    """Draw a high-contrast tactical button."""
    if disabled:
        fill = BG_BLACK
        border = BORDER_DIM
        fg = TEXT_MUTED
    elif selected:
        fill = BG_PANEL_ALT
        border = accent
        fg = accent
    else:
        fill = BG_PANEL
        border = BORDER_DIM
        fg = TEXT_PRIMARY

    pygame.draw.rect(surface, fill, rect)
    pygame.draw.rect(surface, border, rect, 2 if selected else 1)
    if selected and not disabled:
        pygame.draw.rect(surface, accent, (rect.x, rect.y, 5, rect.height))

    if font is not None:
        txt = font.render(label, True, fg)
        tx = rect.x + (rect.width - txt.get_width()) // 2
        ty = rect.y + (rect.height - txt.get_height()) // 2
        surface.blit(txt, (tx, ty))


def draw_discrete_stepper(
    surface: pygame.Surface,
    x: int,
    y: int,
    width: int,
    label: str,
    value_text: str,
    ratio: float | None,
    fonts: FontRegistry,
    selected: bool,
    minus_id: str,
    plus_id: str,
) -> list[UIButton]:
    """Render a numeric setting with discrete [-] and [+] buttons (no sliders)."""
    row_rect = pygame.Rect(x, y, width, 54)
    pygame.draw.rect(surface, BG_PANEL_ALT if selected else BG_PANEL, row_rect)
    pygame.draw.rect(surface, ACCENT_CYAN if selected else BORDER_DIM, row_rect, 2 if selected else 1)

    lbl = fonts.mono_md.render(label, True, ACCENT_CYAN if selected else TEXT_PRIMARY)
    surface.blit(lbl, (x + 16, y + 15))

    if ratio is not None:
        bar_x = x + 280
        bar_w = 220
        bar_y = y + 19
        segments = 10
        filled = round(max(0.0, min(1.0, ratio)) * segments)
        seg_w = (bar_w - (segments - 1) * 4) // segments
        for i in range(segments):
            color = ACCENT_GREEN if i < filled else BORDER_DIM
            pygame.draw.rect(surface, color, (bar_x + i * (seg_w + 4), bar_y, seg_w, 16))

    minus_rect = pygame.Rect(x + width - 220, y + 9, 44, 36)
    plus_rect = pygame.Rect(x + width - 64, y + 9, 44, 36)
    draw_button(surface, minus_rect, "[-]", selected=selected, accent=ACCENT_AMBER, font=fonts.mono_md)
    draw_button(surface, plus_rect, "[+]", selected=selected, accent=ACCENT_GREEN, font=fonts.mono_md)

    val_surf = fonts.mono_md.render(value_text, True, TEXT_PRIMARY)
    val_x = minus_rect.right + ((plus_rect.left - minus_rect.right - val_surf.get_width()) // 2)
    surface.blit(val_surf, (val_x, y + 15))

    return [
        UIButton(minus_rect, minus_id, "[-]"),
        UIButton(plus_rect, plus_id, "[+]"),
    ]


def draw_footer(
    surface: pygame.Surface,
    fonts: FontRegistry,
    hint_text: str,
    gamepad_count: int,
    state_name: str,
) -> None:
    """Render persistent NEXUS_CALDERON footer with branding, state, and gamepad telemetry."""
    bar = pygame.Rect(0, LOGICAL_HEIGHT - 36, LOGICAL_WIDTH, 36)
    pygame.draw.rect(surface, BG_BLACK, bar)
    pygame.draw.line(surface, BORDER_DIM, (0, bar.y), (LOGICAL_WIDTH, bar.y), 1)

    brand = fonts.mono_xs.render(SIGNATURE_TEXT, True, ACCENT_GREEN)
    surface.blit(brand, (18, bar.y + 10))

    hint = fonts.mono_xs.render(hint_text, True, TEXT_MUTED)
    surface.blit(hint, ((LOGICAL_WIDTH - hint.get_width()) // 2, bar.y + 10))

    pad_color = ACCENT_CYAN if gamepad_count > 0 else TEXT_MUTED
    status_txt = fonts.mono_xs.render(
        f"STATE:{state_name} | PAD:{gamepad_count}",
        True,
        pad_color,
    )
    surface.blit(status_txt, (LOGICAL_WIDTH - status_txt.get_width() - 18, bar.y + 10))


def draw_modal_dialog(
    surface: pygame.Surface,
    fonts: FontRegistry,
    title: str,
    body_lines: list[str],
    buttons_spec: list[tuple[str, str]],
    selected_idx: int,
    accent: tuple[int, int, int] = ACCENT_AMBER,
) -> list[UIButton]:
    """Render a centered modal dialog and return clickable button regions."""
    overlay = pygame.Surface((LOGICAL_WIDTH, LOGICAL_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 190))
    surface.blit(overlay, (0, 0))

    modal_rect = pygame.Rect((LOGICAL_WIDTH - 560) // 2, (LOGICAL_HEIGHT - 270) // 2, 560, 270)
    draw_panel(surface, modal_rect, title=title, accent=accent, fonts=fonts)

    y_cursor = modal_rect.y + 64
    for line in body_lines:
        txt = fonts.mono_md.render(line, True, TEXT_PRIMARY)
        surface.blit(txt, (modal_rect.x + 24, y_cursor))
        y_cursor += 28

    buttons: list[UIButton] = []
    btn_w = 210
    spacing = 24
    total_w = len(buttons_spec) * btn_w + max(0, len(buttons_spec) - 1) * spacing
    start_x = modal_rect.x + (modal_rect.width - total_w) // 2
    btn_y = modal_rect.bottom - 68

    for idx, (action_id, label) in enumerate(buttons_spec):
        rect = pygame.Rect(start_x + idx * (btn_w + spacing), btn_y, btn_w, 44)
        draw_button(
            surface,
            rect,
            label,
            selected=(idx == selected_idx),
            accent=accent if idx == 0 else ACCENT_CYAN,
            font=fonts.mono_md,
        )
        buttons.append(UIButton(rect, action_id, label))
    return buttons
