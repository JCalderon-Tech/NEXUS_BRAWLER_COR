#ifndef NEXUS_PSP_GAME_VIEW_H
#define NEXUS_PSP_GAME_VIEW_H

#include "asset_formats.h"
#include "game_types.h"

typedef struct {
    PspTexView tex;
    PspAnimClip anim;
    int has_tex;
    int has_anim;
} PspSpriteAsset;

typedef struct {
    PspTexView title_logo;
    PspTexView stage1_bg;
    PspTexView stage1_sky;
    PspTexView stage1_ground;
    int has_title_logo;
    int has_stage1_bg;
    int has_stage1_sky;
    int has_stage1_ground;

    PspSpriteAsset player_idle;
    PspSpriteAsset player_walk;
    PspSpriteAsset player_attack;
    PspSpriteAsset player_heavy;
    PspSpriteAsset player_jump;
    PspSpriteAsset player_hurt;

    PspSpriteAsset enemy_walk;
    PspSpriteAsset enemy_idle;
    PspSpriteAsset enemy_ko;

    PspSpriteAsset vfx_hit;
    PspSpriteAsset pickup_1up;

    PspLocTable loc_table;
    int has_loc;
} PspViewAssets;

void psp_game_view_render(const GameState *gs, const PspViewAssets *assets);

#endif /* NEXUS_PSP_GAME_VIEW_H */
