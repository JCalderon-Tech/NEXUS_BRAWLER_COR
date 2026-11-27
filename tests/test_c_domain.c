#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "asset_formats.h"
#include "game_logic.h"
#include "game_types.h"

static uint8_t *read_all_bytes(const char *path, size_t *out_len) {
    FILE *f = fopen(path, "rb");
    if (!f) return NULL;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return NULL; }
    long sz = ftell(f);
    if (sz <= 0) { fclose(f); return NULL; }
    rewind(f);
    uint8_t *buf = (uint8_t *)malloc((size_t)sz);
    if (!buf) { fclose(f); return NULL; }
    size_t got = fread(buf, 1, (size_t)sz, f);
    fclose(f);
    if (got != (size_t)sz) { free(buf); return NULL; }
    *out_len = got;
    return buf;
}

static void test_budgets_and_structs(void) {
    assert(PSP_SCREEN_W == 480);
    assert(PSP_SCREEN_H == 272);
    assert(TARGET_FPS == 60);
    assert(PSP_RAM_BUDGET_BYTES == 24u * 1024u * 1024u);
    assert(PSP_VRAM_BUDGET_BYTES == 2u * 1024u * 1024u);
    assert(sizeof(GameState) < 64u * 1024u);
}

static void test_synthetic_psptex_and_psploc(void) {
    /* Synthetic 16x16 CLUT4 swizzled PTEX (34-byte header + 64-byte CLUT + 128-byte pixels) */
    uint8_t tex_buf[PSPTEX_HEADER_BYTES + 64u + 128u];
    memset(tex_buf, 0, sizeof(tex_buf));
    tex_buf[0] = 'P'; tex_buf[1] = 'T'; tex_buf[2] = 'E'; tex_buf[3] = 'X';
    tex_buf[4] = 1; /* version = 1 */
    tex_buf[6] = 16; /* w = 16 */
    tex_buf[8] = 16; /* h = 16 */
    tex_buf[10] = 16; tex_buf[12] = 16;
    tex_buf[18] = 4; /* GU_PSM_T4 */
    tex_buf[19] = 1; /* swizzled */
    tex_buf[20] = 16; /* clut_count = 16 */
    tex_buf[26] = 64; /* clut_len = 64 */
    tex_buf[30] = 128; /* pixel_len = 128 */

    PspTexView tex;
    assert(psptex_parse(tex_buf, sizeof(tex_buf), &tex) == 1);
    assert(tex.width == 16 && tex.height == 16 && tex.swizzled == 1);

    /* Synthetic PLOC with Menu_Howtoplay_Title -> CÓMO SE JUEGA */
    const char *k = "Menu_Howtoplay_Title";
    const char *v = "CÓMO SE JUEGA";
    size_t klen = strlen(k), vlen = strlen(v);
    uint8_t loc_buf[256];
    memset(loc_buf, 0, sizeof(loc_buf));
    uint32_t blob_len = (uint32_t)(klen + 1u + vlen + 1u);
    loc_buf[0] = 'P'; loc_buf[1] = 'L'; loc_buf[2] = 'O'; loc_buf[3] = 'C';
    loc_buf[4] = 1; /* version = 1 */
    loc_buf[8] = 1; /* count = 1 */
    loc_buf[12] = (uint8_t)(blob_len & 0xFFu);
    loc_buf[13] = (uint8_t)((blob_len >> 8) & 0xFFu);
    /* record[0]: id=45, k_off=0, k_len, t_off=klen+1, t_len */
    loc_buf[16] = 45;
    loc_buf[20] = 0;
    loc_buf[24] = (uint8_t)klen;
    loc_buf[28] = (uint8_t)(klen + 1u);
    loc_buf[32] = (uint8_t)vlen;
    memcpy(loc_buf + 36, k, klen + 1u);
    memcpy(loc_buf + 36 + klen + 1u, v, vlen + 1u);

    PspLocTable loc;
    assert(psploc_parse(loc_buf, 36u + blob_len, &loc) == 1);
    char out[64];
    assert(psploc_find_key(&loc, "Menu_Howtoplay_Title", out, sizeof(out)) == 1);
    assert(strcmp(out, "CÓMO SE JUEGA") == 0);
}

static void test_real_baked_psptex_and_psploc(void) {
    size_t tex_len = 0;
    uint8_t *tex_buf = read_all_bytes("baked/textures/0x00105050_c0_r0.psptex", &tex_len);
    if (tex_buf == NULL) {
        test_synthetic_psptex_and_psploc();
        return;
    }
    PspTexView tex;
    assert(psptex_parse(tex_buf, tex_len, &tex) == 1);
    assert(tex.width == 128 && tex.height == 128);
    assert(tex.swizzled == 1);
    assert(tex.resource_id == 0x00105050u);
    assert(tex.clut != NULL);
    assert(tex.pixels != NULL);
    free(tex_buf);

    size_t anim_len = 0;
    uint8_t *anim_buf = read_all_bytes("baked/animations/player_idle.pspanim", &anim_len);
    assert(anim_buf != NULL);
    PspAnimClip clip;
    assert(pspanim_parse(anim_buf, anim_len, &clip) == 1);
    assert(clip.frame_count == 8u);
    PspAnimFrame fr0;
    assert(pspanim_sample_frame(&clip, 0.0f, &fr0) == 1);
    assert(fr0.tex_x == 180 && fr0.tex_w == 36 && fr0.tex_h == 59);
    free(anim_buf);

    size_t loc_len = 0;
    uint8_t *loc_buf = read_all_bytes("baked/localization/Spanish.psploc", &loc_len);
    assert(loc_buf != NULL);
    assert(loc_len < 512u * 1024u);
    PspLocTable loc;
    assert(psploc_parse(loc_buf, loc_len, &loc) == 1);
    assert(loc.entry_count == 1121u);

    char buf[128];
    assert(psploc_find_key(&loc, "Menu_Howtoplay_Title", buf, sizeof(buf)) == 1);
    assert(strcmp(buf, "CÓMO SE JUEGA") == 0);
    assert(psploc_find_key(&loc, "AttractMode_04", buf, sizeof(buf)) == 1);
    assert(strcmp(buf, "¡A LUCHAR!") == 0);

    GameState loc_gs;
    game_init(&loc_gs);
    game_apply_localization(&loc_gs, &loc);
    assert(strcmp(loc_gs.shop_items[0].name, "Sopa de miso") == 0);
    free(loc_buf);
}

static void test_25d_combat_depth_combo_shop_and_save(void) {
    GameState gs;
    game_init(&gs);
    assert(gs.screen == SCREEN_TITLE);

    /* Title -> Char Select -> World Map -> Level */
    game_step(&gs, NEXUS_BTN_START, 0u, 0, 0, FIXED_DT);
    assert(gs.screen == SCREEN_CHAR_SELECT);
    game_step(&gs, NEXUS_BTN_CROSS, 0u, 0, 0, FIXED_DT);
    assert(gs.screen == SCREEN_WORLD_MAP);
    game_step(&gs, NEXUS_BTN_CROSS, 0u, 0, 0, FIXED_DT);
    assert(gs.screen == SCREEN_LEVEL);

    /* Depth clamping and 2.5D movement */
    for (int f = 0; f < 120; ++f) {
        game_step(&gs, NEXUS_BTN_DOWN, 0u, 0, 0, FIXED_DT);
    }
    assert(gs.player.y <= PLAYFIELD_MAX_Y + 0.001f);
    for (int f = 0; f < 120; ++f) {
        game_step(&gs, NEXUS_BTN_UP, 0u, 0, 0, FIXED_DT);
    }
    assert(gs.player.y >= PLAYFIELD_MIN_Y - 0.001f);

    /* Jump physics on Z */
    game_step(&gs, NEXUS_BTN_CROSS, 0u, 0, 0, FIXED_DT);
    assert(gs.player.z > 0.0f);
    for (int f = 0; f < 60; ++f) {
        game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);
    }
    assert(fabsf(gs.player.z) < 0.01f);

    /* Z-depth separation must prevent hits outside DEPTH_TOLERANCE */
    memset(gs.enemies, 0, sizeof(gs.enemies));
    gs.enemies[0].active = 1;
    gs.enemies[0].ai_state = AI_PATROL;
    gs.enemies[0].x = gs.player.x + 24.0f;
    gs.enemies[0].y = gs.player.y + 40.0f; /* Outside DEPTH_TOLERANCE=18 */
    gs.enemies[0].z = 0.0f;
    gs.enemies[0].hp = 40;
    gs.enemies[0].max_hp = 40;
    gs.enemies[0].coin_reward = 15;
    gs.enemies[0].xp_reward = 120;

    gs.player.facing = 1;
    game_step(&gs, NEXUS_BTN_SQUARE, 0u, 0, 0, FIXED_DT);
    for (int f = 0; f < 5; ++f) game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);
    assert(gs.enemies[0].hp == 40); /* Missed due to Y depth */

    /* Keep a second enemy far away so Wave 1 stays active after enemies[0] KO */
    gs.enemies[1].active = 1;
    gs.enemies[1].ai_state = AI_PATROL;
    gs.enemies[1].x = 900.0f;
    gs.enemies[1].y = PLAYFIELD_MIN_Y;
    gs.enemies[1].hp = 40;
    gs.enemies[1].max_hp = 40;

    /* Move enemy onto same depth plane, execute 3-hit combo and KO -> coins + XP level up */
    for (int f = 0; f < 20; ++f) game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);
    gs.enemies[0].x = gs.player.x + 24.0f;
    gs.enemies[0].y = gs.player.y;
    uint32_t coins_before = gs.player.stats.coins;
    uint16_t level_before = gs.player.stats.level;

    /* Hit 1 (str 14 + 4 = 18 -> 22 HP) */
    game_step(&gs, NEXUS_BTN_SQUARE, 0u, 0, 0, FIXED_DT);
    for (int f = 0; f < 7; ++f) game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);
    assert(gs.enemies[0].hp == 22);

    /* Hit 2 (str 14 + 7 = 21 -> 1 HP) */
    game_step(&gs, NEXUS_BTN_SQUARE, 0u, 0, 0, FIXED_DT);
    for (int f = 0; f < 7; ++f) game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);
    assert(gs.enemies[0].hp == 1);

    /* Hit 3 (str 14 + 11 = 25 -> 0 HP KO) */
    game_step(&gs, NEXUS_BTN_SQUARE, 0u, 0, 0, FIXED_DT);
    for (int f = 0; f < 8; ++f) game_step(&gs, 0u, 0u, 0, 0, FIXED_DT);

    assert(gs.enemies[0].hp == 0);
    assert(gs.enemies[0].ai_state == AI_KO);
    assert(gs.player.stats.coins == coins_before + 15u);
    assert(gs.player.stats.level > level_before);

    /* Shop purchase */
    int str_before = gs.player.stats.str;
    assert(game_shop_buy(&gs, 1) == 1); /* Bate de Vinilo cost=25, +4 STR */
    assert(gs.player.stats.str == str_before + 4);

    /* SaveData CRC32 serialization & corruption rejection */
    SaveDataBlob blob;
    game_serialize_save(&gs, &blob);

    GameState loaded;
    game_init(&loaded);
    assert(game_deserialize_save(&loaded, &blob) == 1);
    assert(loaded.player.stats.level == gs.player.stats.level);
    assert(loaded.player.stats.str == gs.player.stats.str);
    assert(loaded.player.stats.coins == gs.player.stats.coins);

    blob.stats.coins ^= 0x1234u;
    assert(game_deserialize_save(&loaded, &blob) == 0);
}

int main(void) {
    test_budgets_and_structs();
    test_real_baked_psptex_and_psploc();
    test_25d_combat_depth_combo_shop_and_save();
    printf("ALL C99 DOMAIN TESTS PASSED!\n");
    return 0;
}
