#include "psp_game_view.h"

#include <stdio.h>

#include "game_logic.h"
#include "psp_render.h"

#define COL_BG_SKY    0xFF3A1E14u
#define COL_BG_FLOOR  0xFF383028u
#define COL_ROAD_LINE 0xFF60584Cu
#define COL_PLAYER    0xFF3890F8u
#define COL_PLAYER_SH 0x80000000u
#define COL_ENEMY     0xFF4048E8u
#define COL_HITBOX    0x9000E0FFu
#define COL_HP_BAR    0xFF30D040u
#define COL_HP_BG     0xFF202030u
#define COL_SHOP_ZONE 0xFFD0A020u
#define COL_OVERLAY   0xC0101018u

static void draw_hud(const GameState *gs, const PspViewAssets *assets) {
    char line[128];
    char title_buf[64] = "COMO SE JUEGA";
    if (assets && assets->has_loc) {
        (void)psploc_find_key(assets->loc_table, "Menu_Howtoplay_Title", title_buf, sizeof(title_buf));
    }

    float hp_ratio = (gs->player.stats.max_hp > 0)
        ? ((float)gs->player.stats.hp / (float)gs->player.stats.max_hp)
        : 0.0f;
    if (hp_ratio < 0.0f) hp_ratio = 0.0f;

    psp_render_draw_rect(12.0f, 10.0f, 140.0f, 10.0f, COL_HP_BG);
    psp_render_draw_rect(12.0f, 10.0f, 140.0f * hp_ratio, 10.0f, COL_HP_BAR);

    snprintf(line, sizeof(line),
             "LV:%u HP:%d/%d COINS:%lu WAVE:%u/%u RAM:%luKB [%s]",
             (unsigned)gs->player.stats.level,
             (int)gs->player.stats.hp,
             (int)gs->player.stats.max_hp,
             (unsigned long)gs->player.stats.coins,
             (unsigned)(gs->wave_index + 1u),
             (unsigned)MAX_WAVES,
             (unsigned long)(gs->tracked_ram_bytes / 1024u),
             title_buf);
    psp_render_draw_text_debug(1, 0, line);
}

void psp_game_view_render(const GameState *gs, const PspViewAssets *assets) {
    psp_render_begin_frame(COL_BG_SKY);

    /* Parallax background + 2.5D street lane */
    psp_render_draw_rect(0.0f, 130.0f, (float)PSP_SCREEN_W, 142.0f, COL_BG_FLOOR);
    psp_render_draw_rect(0.0f, 136.0f, (float)PSP_SCREEN_W, 3.0f, COL_ROAD_LINE);

    if (gs->screen == SCREEN_TITLE) {
        char start_txt[64] = "A LUCHAR! - PULSA START";
        if (assets && assets->has_loc) {
            (void)psploc_find_key(assets->loc_table, "AttractMode_04", start_txt, sizeof(start_txt));
        }
        if (assets && assets->has_sheet) {
            psp_render_draw_sprite(assets->sheet_tex, 176.0f, 44.0f, 128.0f, 128.0f,
                                   0.0f, 0.0f, 1.0f, 1.0f, 0xFFFFFFFFu);
        }
        psp_render_draw_text_debug(14, 15, "NEXUS BRAWLER CORE // PSP");
        psp_render_draw_text_debug(14, 17, start_txt);
        psp_render_end_frame();
        return;
    }

    if (gs->screen == SCREEN_CHAR_SELECT || gs->screen == SCREEN_WORLD_MAP) {
        char msg[80];
        snprintf(msg, sizeof(msg),
                 (gs->screen == SCREEN_CHAR_SELECT)
                     ? "SELECCION PERSONAJE #%u (< / > / X)"
                     : "MAPA DE NIVELES - STAGE %u (X PARA INICIAR)",
                 (unsigned)((gs->screen == SCREEN_CHAR_SELECT) ? (gs->selected_char + 1u)
                                                               : (gs->selected_stage + 1u)));
        psp_render_draw_text_debug(6, 14, msg);
        psp_render_end_frame();
        return;
    }

    /* Shop trigger marker in world coordinates */
    float shop_sx = gs->shop_zone_x - gs->camera_x;
    if (shop_sx > -40.0f && shop_sx < (float)PSP_SCREEN_W + 40.0f) {
        psp_render_draw_rect(shop_sx - 18.0f, 138.0f, 36.0f, 24.0f, COL_SHOP_ZONE);
    }

    /* Render enemies */
    for (uint8_t i = 0; i < MAX_ENEMIES; ++i) {
        const EnemyState *e = &gs->enemies[i];
        if (!e->active || e->ai_state == AI_KO) continue;
        float ex = e->x - gs->camera_x;
        float ey = e->y - e->z;
        psp_render_draw_rect(ex - 12.0f, e->y - 4.0f, 24.0f, 7.0f, COL_PLAYER_SH);
        psp_render_draw_rect(ex - 12.0f, ey - 40.0f, 24.0f, 40.0f, COL_ENEMY);
    }

    /* Render player + active hitbox */
    const PlayerState *p = &gs->player;
    float px = p->x - gs->camera_x;
    float py = p->y - p->z;
    psp_render_draw_rect(px - 14.0f, p->y - 4.0f, 28.0f, 8.0f, COL_PLAYER_SH);
    if (assets && assets->has_sheet) {
        psp_render_draw_sprite(assets->sheet_tex, px - 16.0f, py - 46.0f, 32.0f, 46.0f,
                               0.0f, 0.0f, 1.0f, 1.0f, COL_PLAYER);
    } else {
        psp_render_draw_rect(px - 14.0f, py - 44.0f, 28.0f, 44.0f, COL_PLAYER);
    }

    Box2D hb;
    int16_t pwr = 0;
    if (game_get_active_hitbox(p, &hb, &pwr)) {
        psp_render_draw_rect(hb.x - gs->camera_x, p->y - hb.y - hb.h, hb.w, hb.h, COL_HITBOX);
    }

    draw_hud(gs, assets);

    if (gs->screen == SCREEN_SHOP || gs->screen == SCREEN_PAUSE ||
        gs->screen == SCREEN_VICTORY || gs->screen == SCREEN_GAMEOVER) {
        psp_render_draw_rect(64.0f, 56.0f, 352.0f, 152.0f, COL_OVERLAY);
        if (gs->screen == SCREEN_SHOP) {
            char buf[96];
            const ShopItem *it = &gs->shop_items[gs->shop_cursor];
            snprintf(buf, sizeof(buf), "TIENDA: %s (%u COINS) [X=COMPRAR O=SALIR]",
                     it->name, (unsigned)it->cost);
            psp_render_draw_text_debug(8, 12, buf);
        } else if (gs->screen == SCREEN_PAUSE) {
            psp_render_draw_text_debug(16, 12,
                (gs->pause_cursor == 0) ? "PAUSA: > REANUDAR / SALIR AL MAPA"
                                        : "PAUSA: REANUDAR / > SALIR AL MAPA");
        } else {
            psp_render_draw_text_debug(14, 12,
                (gs->screen == SCREEN_VICTORY) ? "SECTOR COMPLETADO! PULSA X"
                                               : "GAME OVER - PULSA X");
        }
    }

    psp_render_end_frame();
}
