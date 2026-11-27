#ifndef NEXUS_PSP_GAME_VIEW_H
#define NEXUS_PSP_GAME_VIEW_H

#include "asset_formats.h"
#include "game_types.h"

typedef struct {
    const PspTexView *sheet_tex;
    const PspLocTable *loc_table;
    int has_sheet;
    int has_loc;
} PspViewAssets;

void psp_game_view_render(const GameState *gs, const PspViewAssets *assets);

#endif /* NEXUS_PSP_GAME_VIEW_H */
