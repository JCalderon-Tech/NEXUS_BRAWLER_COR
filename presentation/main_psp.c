#include <pspkernel.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "asset_formats.h"
#include "game_logic.h"
#include "game_types.h"
#include "psp_audio.h"
#include "psp_game_view.h"
#include "psp_platform.h"
#include "psp_render.h"

PSP_MODULE_INFO("SCOTT_PILGRIM_PSP", 0, 1, 0);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER | THREAD_ATTR_VFPU);
PSP_HEAP_SIZE_KB(20480); /* Cap user heap below 24 MB budget */

typedef struct {
    uint8_t *buf;
    size_t sz;
} TrackedBlob;

static TrackedBlob g_allocs[32];
static size_t g_alloc_count = 0;

static uint8_t *load_tracked_asset(const char *rel_path, size_t *out_sz, uint32_t *tracked_ram) {
    char full_path[256];
    snprintf(full_path, sizeof(full_path), "%s%s", PSP_GAME_ROOT_DIR, rel_path);
    size_t sz = 0;
    uint8_t *buf = psp_io_read_file(full_path, &sz, tracked_ram);
    if (buf && g_alloc_count < 32u) {
        g_allocs[g_alloc_count].buf = buf;
        g_allocs[g_alloc_count].sz = sz;
        g_alloc_count++;
    }
    if (out_sz) *out_sz = sz;
    return buf;
}

static int load_tex_role(const char *rel_path, PspTexView *out_tex, uint32_t *tracked_ram) {
    size_t sz = 0;
    uint8_t *buf = load_tracked_asset(rel_path, &sz, tracked_ram);
    return (buf != NULL) && psptex_parse(buf, sz, out_tex);
}

static void load_sprite_role(const char *role, PspSpriteAsset *out, uint32_t *tracked_ram) {
    char tex_rel[96];
    char anim_rel[96];
    snprintf(tex_rel, sizeof(tex_rel), "textures/%s.psptex", role);
    snprintf(anim_rel, sizeof(anim_rel), "animations/%s.pspanim", role);

    out->has_tex = load_tex_role(tex_rel, &out->tex, tracked_ram);
    size_t asz = 0;
    uint8_t *abuf = load_tracked_asset(anim_rel, &asz, tracked_ram);
    out->has_anim = (abuf != NULL) && pspanim_parse(abuf, asz, &out->anim);
}

int main(void) {
    psp_platform_init();
    psp_render_init();
    psp_audio_init();

    GameState gs;
    game_init(&gs);
    (void)psp_save_read(&gs);

    PspViewAssets view_assets;
    memset(&view_assets, 0, sizeof(view_assets));

    view_assets.has_title_logo = load_tex_role("textures/title_logo.psptex", &view_assets.title_logo, &gs.tracked_ram_bytes);
    view_assets.has_stage1_bg = load_tex_role("textures/stage1_bg.psptex", &view_assets.stage1_bg, &gs.tracked_ram_bytes);
    view_assets.has_stage1_sky = load_tex_role("textures/stage1_sky.psptex", &view_assets.stage1_sky, &gs.tracked_ram_bytes);
    view_assets.has_stage1_ground = load_tex_role("textures/stage1_ground.psptex", &view_assets.stage1_ground, &gs.tracked_ram_bytes);

    load_sprite_role("player_idle", &view_assets.player_idle, &gs.tracked_ram_bytes);
    load_sprite_role("player_walk", &view_assets.player_walk, &gs.tracked_ram_bytes);
    load_sprite_role("player_attack", &view_assets.player_attack, &gs.tracked_ram_bytes);
    load_sprite_role("player_heavy", &view_assets.player_heavy, &gs.tracked_ram_bytes);
    load_sprite_role("player_jump", &view_assets.player_jump, &gs.tracked_ram_bytes);
    load_sprite_role("player_hurt", &view_assets.player_hurt, &gs.tracked_ram_bytes);

    load_sprite_role("enemy_walk", &view_assets.enemy_walk, &gs.tracked_ram_bytes);
    load_sprite_role("enemy_idle", &view_assets.enemy_idle, &gs.tracked_ram_bytes);
    load_sprite_role("enemy_ko", &view_assets.enemy_ko, &gs.tracked_ram_bytes);

    load_sprite_role("vfx_hit", &view_assets.vfx_hit, &gs.tracked_ram_bytes);
    load_sprite_role("pickup_1up", &view_assets.pickup_1up, &gs.tracked_ram_bytes);

    size_t loc_size = 0;
    uint8_t *loc_buf = load_tracked_asset("localization/Spanish.psploc", &loc_size, &gs.tracked_ram_bytes);
    view_assets.has_loc = (loc_buf != NULL) && psploc_parse(loc_buf, loc_size, &view_assets.loc_table);
    if (view_assets.has_loc) {
        game_apply_localization(&gs, &view_assets.loc_table);
    }

    (void)psp_audio_start_bgm_stream(PSP_GAME_ROOT_DIR "audio/09accf306da6cbf61d5c1013_00_0x0000125C.wav");

    uint32_t prev_buttons = 0u;
    GameScreen last_screen = gs.screen;

    while (psp_platform_is_running()) {
        uint32_t buttons = 0u;
        int8_t ax = 0;
        int8_t ay = 0;
        psp_input_poll(&buttons, &ax, &ay);

        game_step(&gs, buttons, prev_buttons, ax, ay, FIXED_DT);
        if (gs.screen == SCREEN_VICTORY && last_screen != SCREEN_VICTORY) {
            (void)psp_save_write(&gs);
        }
        last_screen = gs.screen;
        prev_buttons = buttons;

        psp_game_view_render(&gs, &view_assets);
    }

    (void)psp_save_write(&gs);
    psp_audio_shutdown();
    psp_render_shutdown();
    for (size_t i = 0; i < g_alloc_count; ++i) {
        psp_mem_free_tracked(g_allocs[i].buf, g_allocs[i].sz, &gs.tracked_ram_bytes);
    }
    psp_platform_shutdown();
    return 0;
}
