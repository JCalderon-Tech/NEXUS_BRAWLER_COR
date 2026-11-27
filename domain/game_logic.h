#ifndef NEXUS_GAME_LOGIC_H
#define NEXUS_GAME_LOGIC_H

#include "asset_formats.h"
#include "game_types.h"

void game_init(GameState *gs);
void game_apply_localization(GameState *gs, const PspLocTable *loc);
void game_start_level(GameState *gs, uint8_t stage_id);
void game_step(GameState *gs,
               uint32_t buttons,
               uint32_t prev_buttons,
               int8_t analog_x,
               int8_t analog_y,
               float dt);

int game_shop_buy(GameState *gs, uint8_t item_idx);
int game_get_active_hitbox(const PlayerState *p, Box2D *out_box, int16_t *out_power);
int game_boxes_overlap(Box2D a, Box2D b);

uint32_t game_crc32(const uint8_t *data, size_t len);
void game_serialize_save(const GameState *gs, SaveDataBlob *out);
int game_deserialize_save(GameState *gs, const SaveDataBlob *in);

#endif /* NEXUS_GAME_LOGIC_H */
