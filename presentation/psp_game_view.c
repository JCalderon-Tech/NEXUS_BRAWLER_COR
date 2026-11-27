#include "psp_game_view.h"

#include <stdio.h>

#include "game_logic.h"
#include "psp_render.h"

#define COL_FALLBACK_BG 0xFF382018u
#define COL_SHADOW      0x88000000u
#define COL_HP_BAR      0xFF30D040u
#define COL_HP_BG       0xFF202030u
#define COL_OVERLAY     0xC8101018u

static void draw_sprite_asset(const PspSpriteAsset *sa,
                              float sx, float sy,
                              float anim_time,
                              int flip_h,
                              uint32_t tint) {
    if (!sa || !sa->has_tex) return;
    if (sa->has_anim) {
        PspAnimFrame fr;
        if (pspanim_sample_frame(&sa->anim, anim_time, &fr)) {
            psp_render_draw_anim_frame(&sa->tex, &sa->anim, &fr, sx, sy, flip_h, tint);
            return;
        }
    }
    psp_render_draw_sprite(&sa->tex,
                           sx - 24.0f, sy - 48.0f, 48.0f, 48.0f,
                           0.0f, 0.0f, (float)sa->tex.orig_w, (float)sa->tex.orig_h,
                           flip_h, tint);
}

static const PspSpriteAsset *select_player_asset(const PlayerState *p, const PspViewAssets *a) {
    switch (p->move_state) {
        case MOVE_WALK:
            return a->player_walk.has_tex ? &a->player_walk : &a->player_idle;
        case MOVE_JUMP:
            return a->player_jump.has_tex ? &a->player_jump : &a->player_idle;
        case MOVE_LIGHT_1:
        case MOVE_LIGHT_2:
        case MOVE_LIGHT_3:
            return a->player_attack.has_tex ? &a->player_attack : &a->player_idle;
        case MOVE_HEAVY:
            return a->player_heavy.has_tex ? &a->player_heavy : &a->player_attack;
        case MOVE_HURT:
            return a->player_hurt.has_tex ? &a->player_hurt : &a->player_idle;
        default:
            return &a->player_idle;
    }
}

static void draw_hud(const GameState *gs, const PspViewAssets *assets) {
    char line[128];
    char stage_name[48] = "Periferia helada";
    if (assets && assets->has_loc) {
        (void)psploc_find_key(&assets->loc_table, "Stage_World01_01", stage_name, sizeof(stage_name));
    }

    float hp_ratio = (gs->player.stats.max_hp > 0)
        ? ((float)gs->player.stats.hp / (float)gs->player.stats.max_hp)
        : 0.0f;
    if (hp_ratio < 0.0f) hp_ratio = 0.0f;

    psp_render_draw_rect(10.0f, 12.0f, 132.0f, 9.0f, COL_HP_BG);
    psp_render_draw_rect(10.0f, 12.0f, 132.0f * hp_ratio, 9.0f, COL_HP_BAR);

    snprintf(line, sizeof(line),
             "SCOTT NV.%u HP:%d/%d $%lu OL:%u/%u RAM:%luKB [%s]",
             (unsigned)gs->player.stats.level,
             (int)gs->player.stats.hp,
             (int)gs->player.stats.max_hp,
             (unsigned long)gs->player.stats.coins,
             (unsigned)(gs->wave_index + 1u),
             (unsigned)MAX_WAVES,
             (unsigned long)(gs->tracked_ram_bytes / 1024u),
             stage_name);
    psp_render_draw_text_debug(1, 0, line);
}

static void draw_stage_background(const GameState *gs, const PspViewAssets *assets) {
    if (assets && assets->has_stage1_sky) {
        psp_render_draw_sprite(&assets->stage1_sky,
                               0.0f, 0.0f, (float)PSP_SCREEN_W, 148.0f,
                               0.0f, 0.0f,
                               (float)assets->stage1_sky.orig_w,
                               (float)assets->stage1_sky.orig_h,
                               0, 0xFFFFFFFFu);
    }

    if (assets && assets->has_stage1_bg) {
        float parallax_x = -(gs->camera_x * 0.45f);
        while (parallax_x <= -(float)PSP_SCREEN_W) parallax_x += (float)PSP_SCREEN_W;
        for (int tile = 0; tile < 2; ++tile) {
            float bx = parallax_x + (float)tile * (float)PSP_SCREEN_W;
            psp_render_draw_sprite(&assets->stage1_bg,
                                   bx, 0.0f, (float)PSP_SCREEN_W, 188.0f,
                                   0.0f, 0.0f,
                                   (float)assets->stage1_bg.orig_w,
                                   (float)assets->stage1_bg.orig_h,
                                   0, 0xFFFFFFFFu);
        }
    }

    if (assets && assets->has_stage1_ground) {
        float ground_x = -(gs->camera_x);
        while (ground_x <= -(float)PSP_SCREEN_W) ground_x += (float)PSP_SCREEN_W;
        for (int tile = 0; tile < 2; ++tile) {
            float gx = ground_x + (float)tile * (float)PSP_SCREEN_W;
            psp_render_draw_sprite(&assets->stage1_ground,
                                   gx, 140.0f, (float)PSP_SCREEN_W, 132.0f,
                                   0.0f, 0.0f,
                                   (float)assets->stage1_ground.orig_w,
                                   (float)assets->stage1_ground.orig_h,
                                   0, 0xFFFFFFFFu);
        }
    } else {
        psp_render_draw_rect(0.0f, 140.0f, (float)PSP_SCREEN_W, 132.0f, 0xFFD8D0C8u);
    }
}

void psp_game_view_render(const GameState *gs, const PspViewAssets *assets) {
    psp_render_begin_frame(COL_FALLBACK_BG);

    if (gs->screen == SCREEN_TITLE) {
        if (assets && assets->has_title_logo) {
            psp_render_draw_sprite(&assets->title_logo,
                                   0.0f, 8.0f, (float)PSP_SCREEN_W, 240.0f,
                                   0.0f, 0.0f,
                                   (float)assets->title_logo.orig_w,
                                   (float)assets->title_logo.orig_h,
                                   0, 0xFFFFFFFFu);
        }
        draw_sprite_asset(&assets->player_idle, 240.0f, 232.0f,
                          (float)gs->frame_counter * FIXED_DT, 0, 0xFFFFFFFFu);

        char press_txt[64] = "PULSA START";
        if (assets && assets->has_loc) {
            (void)psploc_find_key(&assets->loc_table, "Menu_Titlescreen_01", press_txt, sizeof(press_txt));
        }
        psp_render_draw_text_debug(22, 31, press_txt);
        psp_render_end_frame();
        return;
    }

    if (gs->screen == SCREEN_CHAR_SELECT || gs->screen == SCREEN_WORLD_MAP) {
        draw_stage_background(gs, assets);
        draw_sprite_asset(&assets->player_idle, 240.0f, 212.0f,
                          (float)gs->frame_counter * FIXED_DT, 0, 0xFFFFFFFFu);
        char msg[96];
        if (gs->screen == SCREEN_CHAR_SELECT) {
            char sel_hdr[64] = "ELIGE UN PERSONAJE";
            if (assets && assets->has_loc) {
                (void)psploc_find_key(&assets->loc_table, "Menu_Characterselection_Title", sel_hdr, sizeof(sel_hdr));
            }
            snprintf(msg, sizeof(msg), "%s (#%u) [PULSA X]", sel_hdr, (unsigned)(gs->selected_char + 1u));
        } else {
            char st_hdr[64] = "Periferia helada";
            if (assets && assets->has_loc) {
                (void)psploc_find_key(&assets->loc_table, "Stage_World01_01", st_hdr, sizeof(st_hdr));
            }
            snprintf(msg, sizeof(msg), "ZONA %u: %s [PULSA X]", (unsigned)(gs->selected_stage + 1u), st_hdr);
        }
        psp_render_draw_text_debug(8, 12, msg);
        psp_render_end_frame();
        return;
    }

    draw_stage_background(gs, assets);

    /* Shop trigger 1-Up icon in world space */
    float shop_sx = gs->shop_zone_x - gs->camera_x;
    if (shop_sx > -40.0f && shop_sx < (float)PSP_SCREEN_W + 40.0f) {
        draw_sprite_asset(&assets->pickup_1up, shop_sx, 164.0f,
                          (float)gs->frame_counter * FIXED_DT, 0, 0xFFFFFFFFu);
    }

    /* Render active enemies with real sprites & animations */
    for (uint8_t i = 0; i < MAX_ENEMIES; ++i) {
        const EnemyState *e = &gs->enemies[i];
        if (!e->active || e->ai_state == AI_KO) continue;
        float ex = e->x - gs->camera_x;
        float ey = e->y - e->z;
        psp_render_draw_rect(ex - 12.0f, e->y - 4.0f, 24.0f, 6.0f, COL_SHADOW);
        const PspSpriteAsset *ea = (e->ai_state == AI_HURT && assets->enemy_ko.has_tex)
            ? &assets->enemy_ko
            : ((e->ai_state == AI_WINDUP || e->ai_state == AI_ATTACK) && assets->enemy_idle.has_tex)
                ? &assets->enemy_idle
                : &assets->enemy_walk;
        uint32_t tint = (e->ai_state == AI_HURT) ? 0xFF8080FFu : 0xFFFFFFFFu;
        draw_sprite_asset(ea, ex, ey, e->anim_time, (e->facing < 0), tint);
    }

    /* Render Scott Pilgrim with real animation frames */
    const PlayerState *p = &gs->player;
    float px = p->x - gs->camera_x;
    float py = p->y - p->z;
    psp_render_draw_rect(px - 14.0f, p->y - 4.0f, 28.0f, 7.0f, COL_SHADOW);
    const PspSpriteAsset *pa = select_player_asset(p, assets);
    uint32_t p_tint = (p->invuln_timer > 0.0f && ((gs->frame_counter & 2u) != 0u)) ? 0x80FFFFFFu : 0xFFFFFFFFu;
    draw_sprite_asset(pa, px, py, p->anim_time, (p->facing < 0), p_tint);

    /* Hit spark VFX */
    if (gs->hit_vfx_timer > 0.0f && assets->vfx_hit.has_tex) {
        draw_sprite_asset(&assets->vfx_hit,
                          gs->hit_vfx_x - gs->camera_x, gs->hit_vfx_y,
                          0.28f - gs->hit_vfx_timer, 0, 0xFFFFFFFFu);
    }

    draw_hud(gs, assets);

    if (gs->screen == SCREEN_SHOP || gs->screen == SCREEN_PAUSE ||
        gs->screen == SCREEN_VICTORY || gs->screen == SCREEN_GAMEOVER) {
        psp_render_draw_rect(48.0f, 56.0f, 384.0f, 152.0f, COL_OVERLAY);
        if (gs->screen == SCREEN_SHOP) {
            char shop_hdr[48] = "BAR DE SUSHI";
            if (assets && assets->has_loc) {
                (void)psploc_find_key(&assets->loc_table, "Shop_01", shop_hdr, sizeof(shop_hdr));
            }
            char buf[96];
            const ShopItem *it = &gs->shop_items[gs->shop_cursor];
            snprintf(buf, sizeof(buf), "%s: %s ($%u) [X=COMPRAR O=SALIR]",
                     shop_hdr, it->name, (unsigned)it->cost);
            psp_render_draw_text_debug(6, 12, buf);
        } else if (gs->screen == SCREEN_PAUSE) {
            psp_render_draw_text_debug(14, 12,
                (gs->pause_cursor == 0) ? "PAUSA: > REANUDAR JUEGO / VOLVER AL MAPA"
                                        : "PAUSA: REANUDAR JUEGO / > VOLVER AL MAPA");
        } else {
            char win_txt[48] = "ZONA SUPERADA!!";
            if (assets && assets->has_loc && gs->screen == SCREEN_VICTORY) {
                (void)psploc_find_key(&assets->loc_table, "Menu_Stagecompletionscreen_Title", win_txt, sizeof(win_txt));
            }
            psp_render_draw_text_debug(14, 12,
                (gs->screen == SCREEN_VICTORY) ? win_txt : "FIN DEL JUEGO - PULSA X");
        }
    }

    psp_render_end_frame();
}
