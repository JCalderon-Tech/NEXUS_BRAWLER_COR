"""NEXUS_CALDERON high-contrast visual theme and typography registry."""

import pygame

SIGNATURE_TEXT = "NEXUS_CALDERON // SYSTEM CORE"
LOGICAL_WIDTH = 1280
LOGICAL_HEIGHT = 720

BG_BLACK = (0, 0, 0)
BG_DARK = (10, 10, 10)
BG_PANEL = (13, 17, 23)
BG_PANEL_ALT = (18, 24, 33)
GRID_LINE = (22, 30, 40)
BORDER_DIM = (42, 56, 72)

ACCENT_GREEN = (0, 255, 65)
ACCENT_CYAN = (0, 212, 255)
ACCENT_AMBER = (255, 149, 64)
TEXT_PRIMARY = (232, 238, 245)
TEXT_MUTED = (136, 150, 166)
DANGER_RED = (255, 72, 92)


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    """Convert #RRGGBB string into an RGB tuple."""
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


class FontRegistry:
    """Loads Orbitron and JetBrains Mono with clean monospace system fallbacks."""

    def __init__(self) -> None:
        self.title_lg = pygame.font.SysFont("Orbitron,Consolas,Arial", 42, bold=True)
        self.title_md = pygame.font.SysFont("Orbitron,Consolas,Arial", 26, bold=True)
        self.title_sm = pygame.font.SysFont("Orbitron,Consolas,Arial", 19, bold=True)
        self.mono_md = pygame.font.SysFont("JetBrains Mono,Consolas,Courier New", 18)
        self.mono_sm = pygame.font.SysFont("JetBrains Mono,Consolas,Courier New", 14)
        self.mono_xs = pygame.font.SysFont("JetBrains Mono,Consolas,Courier New", 12)
