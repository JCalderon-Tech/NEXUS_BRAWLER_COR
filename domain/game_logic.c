#include "game_logic.h"

#include <math.h>
#include <string.h>

#define GRAVITY_ACCEL (-680.0f)
#define JUMP_VELOCITY 265.0f
#define ANALOG_DEADZONE 24

static float clamp_f(float v, float lo, float hi) {
    if (v < lo) return lo;
    if (v > hi) return hi;
    return v;
}

static int is_pressed(uint32_t buttons, uint32_t prev_buttons, uint32_t mask) {
    return ((buttons & mask) != 0u) && ((prev_buttons & mask) == 0u);
}

static void init_shop_catalog(ShopItem items[MAX_SHOP_ITEMS]) {
    /* Real Scott Pilgrim vs The World shop items from Spanish.bof (Item_01..Item_06) */
    const ShopItem defaults[MAX_SHOP_ITEMS] = {
        {"Sopa de miso", 12, 0, 0, 0, 35, 0},
        {"Hosomaki de aguacate", 25, 4, 0, 0, 0, 0},
        {"Nigiri de salmon", 30, 0, 4, 0, 0, 0},
        {"Ikura don", 20, 0, 0, 5, 0, 0},
        {"Maki arcoiris", 18, 0, 0, 2, 50, 10},
        {"El recargo de Scott", 60, 8, 2, 2, 20, 15}
    };
    memcpy(items, defaults, sizeof(defaults));
}

void game_apply_localization(GameState *gs, const PspLocTable *loc) {
    if (!gs || !loc) return;
    static const char *const keys[MAX_SHOP_ITEMS] = {
        "Item_01", "Item_02", "Item_03", "Item_04", "Item_05", "Item_06"
    };
    for (uint8_t i = 0; i < MAX_SHOP_ITEMS; ++i) {
        char buf[32];
        if (psploc_find_key(loc, keys[i], buf, sizeof(buf))) {
            size_t len = strlen(buf);
            if (len >= sizeof(gs->shop_items[i].name)) {
                len = sizeof(gs->shop_items[i].name) - 1u;
            }
            memcpy(gs->shop_items[i].name, buf, len);
            gs->shop_items[i].name[len] = '\0';
        }
    }
}

static void spawn_wave(GameState *gs, uint8_t wave_idx) {
    memset(gs->enemies, 0, sizeof(gs->enemies));
    uint8_t count = (uint8_t)(3 + wave_idx * 2 + (gs->selected_stage % 2));
    if (count > MAX_ENEMIES) count = MAX_ENEMIES;

    for (uint8_t i = 0; i < count; ++i) {
        EnemyState *e = &gs->enemies[i];
        e->active = 1;
        e->kind = (uint8_t)(i % 3);
        e->facing = -1;
        e->ai_state = AI_APPROACH;
        e->x = gs->player.x + 150.0f + (float)(i * 38);
        if (e->x > gs->stage_width - 24.0f) {
            e->x = gs->stage_width - 24.0f - (float)(i * 18);
        }
        e->y = PLAYFIELD_MIN_Y + 20.0f + (float)((i * 23) % 85);
        e->z = 0.0f;
        e->max_hp = (int16_t)(36 + gs->selected_stage * 10 + wave_idx * 8);
        e->hp = e->max_hp;
        e->atk_power = (int16_t)(8 + gs->selected_stage * 2);
        e->coin_reward = (uint16_t)(8 + (i % 3) * 4);
        e->xp_reward = (uint16_t)(18 + wave_idx * 6);
        e->state_timer = 0.0f;
    }
}

static void grant_xp_and_coins(PlayerState *p, uint16_t coins, uint16_t xp) {
    p->stats.coins += coins;
    p->stats.xp += xp;
    while (p->stats.xp >= p->stats.xp_next) {
        p->stats.xp -= p->stats.xp_next;
        p->stats.level += 1;
        p->stats.xp_next = (uint32_t)(p->stats.xp_next + 60u + p->stats.level * 25u);
        p->stats.str += 2;
        p->stats.def += 1;
        p->stats.spd += 1;
        p->stats.max_hp += 12;
        p->stats.hp = p->stats.max_hp;
        p->stats.max_gp += 6;
        p->stats.gp = p->stats.max_gp;
    }
}

void game_init(GameState *gs) {
    memset(gs, 0, sizeof(*gs));
    gs->screen = SCREEN_TITLE;
    gs->selected_char = 0;
    gs->selected_stage = 0;
    gs->unlocked_stage = 1;
    gs->stage_width = DEFAULT_STAGE_WIDTH;
    gs->shop_zone_x = 180.0f;

    PlayerState *p = &gs->player;
    p->x = 96.0f;
    p->y = 196.0f;
    p->z = 0.0f;
    p->facing = 1;
    p->move_state = MOVE_IDLE;
    p->stats.level = 1;
    p->stats.xp = 0;
    p->stats.xp_next = 100;
    p->stats.coins = 30;
    p->stats.str = 14;
    p->stats.def = 8;
    p->stats.spd = 12;
    p->stats.wp = 10;
    p->stats.max_hp = 120;
    p->stats.hp = 120;
    p->stats.max_gp = 60;
    p->stats.gp = 60;
    p->stats.lives = 3;

    init_shop_catalog(gs->shop_items);
}

void game_start_level(GameState *gs, uint8_t stage_id) {
    gs->selected_stage = stage_id;
    gs->wave_index = 0;
    gs->stage_width = DEFAULT_STAGE_WIDTH;
    gs->camera_x = 0.0f;
    gs->player.x = 96.0f;
    gs->player.y = 196.0f;
    gs->player.z = 0.0f;
    gs->player.vx = 0.0f;
    gs->player.vy = 0.0f;
    gs->player.vz = 0.0f;
    gs->player.facing = 1;
    gs->player.move_state = MOVE_IDLE;
    gs->player.combo_step = 0;
    gs->player.state_timer = 0.0f;
    gs->player.invuln_timer = 0.0f;
    if (gs->player.stats.hp <= 0) {
        gs->player.stats.hp = gs->player.stats.max_hp;
        gs->player.stats.lives = 3;
    }
    gs->screen = SCREEN_LEVEL;
    spawn_wave(gs, 0);
}

int game_boxes_overlap(Box2D a, Box2D b) {
    return (a.x < b.x + b.w) && (a.x + a.w > b.x) &&
           (a.y < b.y + b.h) && (a.y + a.h > b.y);
}

int game_get_active_hitbox(const PlayerState *p, Box2D *out_box, int16_t *out_power) {
    if (p->move_state == MOVE_LIGHT_1 || p->move_state == MOVE_LIGHT_2 ||
        p->move_state == MOVE_LIGHT_3 || p->move_state == MOVE_HEAVY) {
        /* Active window: startup 0.06s, active until 0.19s (heavy: 0.10..0.28s) */
        float start_t = (p->move_state == MOVE_HEAVY) ? 0.08f : 0.04f;
        float end_t = (p->move_state == MOVE_HEAVY) ? 0.26f : 0.18f;
        if (p->state_timer >= start_t && p->state_timer <= end_t) {
            float reach = (p->move_state == MOVE_HEAVY) ? 46.0f : 36.0f;
            float offset = (p->facing >= 0) ? 12.0f : -(12.0f + reach);
            out_box->x = p->x + offset;
            out_box->y = p->z;
            out_box->w = reach;
            out_box->h = 34.0f;
            int16_t bonus = 4;
            if (p->move_state == MOVE_LIGHT_2) bonus = 7;
            else if (p->move_state == MOVE_LIGHT_3) bonus = 11;
            else if (p->move_state == MOVE_HEAVY) bonus = 16;
            *out_power = bonus;
            return 1;
        }
    }
    return 0;
}

static void step_player_combat(GameState *gs,
                               uint32_t buttons,
                               uint32_t prev_buttons,
                               int8_t analog_x,
                               int8_t analog_y,
                               float dt) {
    PlayerState *p = &gs->player;
    p->anim_time += dt;
    if (p->invuln_timer > 0.0f) {
        p->invuln_timer = clamp_f(p->invuln_timer - dt, 0.0f, 10.0f);
    }
    if (gs->hit_vfx_timer > 0.0f) {
        gs->hit_vfx_timer = clamp_f(gs->hit_vfx_timer - dt, 0.0f, 1.0f);
    }

    p->blocking = ((buttons & (NEXUS_BTN_L | NEXUS_BTN_R)) != 0u) ? 1 : 0;

    int attacking = (p->move_state == MOVE_LIGHT_1 ||
                     p->move_state == MOVE_LIGHT_2 ||
                     p->move_state == MOVE_LIGHT_3 ||
                     p->move_state == MOVE_HEAVY);

    if (attacking) {
        p->state_timer += dt;
        float total_dur = (p->move_state == MOVE_HEAVY) ? 0.34f : 0.24f;
        if (is_pressed(buttons, prev_buttons, NEXUS_BTN_SQUARE) &&
            p->move_state != MOVE_HEAVY && p->combo_step < 3 && p->state_timer >= 0.10f) {
            p->combo_step += 1;
            p->move_state = (p->combo_step == 2) ? MOVE_LIGHT_2 : MOVE_LIGHT_3;
            p->state_timer = 0.0f;
            p->hit_registered = 0;
        } else if (p->state_timer >= total_dur) {
            p->move_state = (p->z > 0.0f) ? MOVE_JUMP : MOVE_IDLE;
            p->combo_step = 0;
            p->state_timer = 0.0f;
            p->hit_registered = 0;
        }
    } else if (p->move_state == MOVE_HURT) {
        p->state_timer += dt;
        if (p->state_timer >= 0.22f) {
            p->move_state = MOVE_IDLE;
            p->state_timer = 0.0f;
        }
    } else if (p->blocking) {
        p->move_state = MOVE_BLOCK;
    } else {
        if (is_pressed(buttons, prev_buttons, NEXUS_BTN_SQUARE)) {
            p->move_state = MOVE_LIGHT_1;
            p->combo_step = 1;
            p->state_timer = 0.0f;
            p->hit_registered = 0;
        } else if (is_pressed(buttons, prev_buttons, NEXUS_BTN_TRIANGLE)) {
            p->move_state = MOVE_HEAVY;
            p->combo_step = 0;
            p->state_timer = 0.0f;
            p->hit_registered = 0;
        } else {
            float mx = 0.0f;
            float my = 0.0f;
            if (buttons & NEXUS_BTN_LEFT) mx -= 1.0f;
            if (buttons & NEXUS_BTN_RIGHT) mx += 1.0f;
            if (buttons & NEXUS_BTN_UP) my -= 1.0f;
            if (buttons & NEXUS_BTN_DOWN) my += 1.0f;

            if (mx == 0.0f && (analog_x > ANALOG_DEADZONE || analog_x < -ANALOG_DEADZONE)) {
                mx = (float)analog_x / 127.0f;
            }
            if (my == 0.0f && (analog_y > ANALOG_DEADZONE || analog_y < -ANALOG_DEADZONE)) {
                my = (float)analog_y / 127.0f;
            }

            float move_speed = 110.0f + (float)p->stats.spd * 3.5f;
            p->vx = mx * move_speed;
            p->vy = my * (move_speed * 0.65f);
            p->x = clamp_f(p->x + p->vx * dt, 16.0f, gs->stage_width - 16.0f);
            p->y = clamp_f(p->y + p->vy * dt, PLAYFIELD_MIN_Y, PLAYFIELD_MAX_Y);
            if (mx > 0.05f) p->facing = 1;
            else if (mx < -0.05f) p->facing = -1;

            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS) && p->z <= 0.01f) {
                p->vz = JUMP_VELOCITY;
                p->move_state = MOVE_JUMP;
            } else if (p->z <= 0.01f) {
                p->move_state = (fabsf(mx) > 0.05f || fabsf(my) > 0.05f) ? MOVE_WALK : MOVE_IDLE;
            }
        }
    }

    /* Vertical Z physics */
    if (p->z > 0.0f || p->vz > 0.0f) {
        p->z += p->vz * dt;
        p->vz += GRAVITY_ACCEL * dt;
        if (p->z <= 0.0f) {
            p->z = 0.0f;
            p->vz = 0.0f;
            if (p->move_state == MOVE_JUMP) p->move_state = MOVE_IDLE;
        }
    }

    /* Evaluate player hitbox vs active enemies */
    Box2D atk_box;
    int16_t move_power = 0;
    if (!p->hit_registered && game_get_active_hitbox(p, &atk_box, &move_power)) {
        for (uint8_t i = 0; i < MAX_ENEMIES; ++i) {
            EnemyState *e = &gs->enemies[i];
            if (!e->active || e->ai_state == AI_KO) continue;
            if (fabsf(p->y - e->y) > DEPTH_TOLERANCE) continue;
            if (fabsf(p->z - e->z) > Z_HIT_TOLERANCE) continue;

            Box2D hurt = {e->x - 14.0f, e->z, 28.0f, 44.0f};
            if (game_boxes_overlap(atk_box, hurt)) {
                int16_t dmg = (int16_t)(p->stats.str + move_power);
                if (dmg < 1) dmg = 1;
                e->hp -= dmg;
                e->x = clamp_f(e->x + (float)p->facing * 14.0f, 16.0f, gs->stage_width - 16.0f);
                p->hit_registered = 1;
                gs->hit_vfx_timer = 0.28f;
                gs->hit_vfx_x = e->x;
                gs->hit_vfx_y = e->y - e->z - 24.0f;
                if (e->hp <= 0) {
                    e->hp = 0;
                    e->ai_state = AI_KO;
                    e->active = 0;
                    grant_xp_and_coins(p, e->coin_reward, e->xp_reward);
                } else {
                    e->ai_state = AI_HURT;
                    e->state_timer = 0.0f;
                }
            }
        }
    }
}

static void step_enemies_ai(GameState *gs, float dt) {
    PlayerState *p = &gs->player;
    uint8_t alive_count = 0;

    for (uint8_t i = 0; i < MAX_ENEMIES; ++i) {
        EnemyState *e = &gs->enemies[i];
        if (!e->active || e->ai_state == AI_KO) continue;
        alive_count++;
        e->anim_time += dt;

        float dx = p->x - e->x;
        float dy = p->y - e->y;
        e->facing = (dx >= 0.0f) ? 1 : -1;

        if (e->ai_state == AI_HURT) {
            e->state_timer += dt;
            if (e->state_timer >= 0.25f) {
                e->ai_state = AI_APPROACH;
                e->state_timer = 0.0f;
            }
        } else if (e->ai_state == AI_WINDUP) {
            e->state_timer += dt;
            if (e->state_timer >= 0.28f) {
                e->ai_state = AI_ATTACK;
                e->state_timer = 0.0f;
                e->hit_registered = 0;
            }
        } else if (e->ai_state == AI_ATTACK) {
            e->state_timer += dt;
            if (!e->hit_registered && e->state_timer >= 0.05f && e->state_timer <= 0.16f) {
                if (fabsf(dx) <= 42.0f && fabsf(dy) <= DEPTH_TOLERANCE &&
                    fabsf(p->z - e->z) <= Z_HIT_TOLERANCE && p->invuln_timer <= 0.0f) {
                    int16_t raw = (int16_t)(e->atk_power - p->stats.def / 2);
                    if (raw < 1) raw = 1;
                    if (p->blocking) raw = (int16_t)((raw + 1) / 4);
                    p->stats.hp -= raw;
                    p->invuln_timer = 0.45f;
                    e->hit_registered = 1;
                    if (!p->blocking) {
                        p->move_state = MOVE_HURT;
                        p->state_timer = 0.0f;
                    }
                    if (p->stats.hp <= 0) {
                        if (p->stats.lives > 1) {
                            p->stats.lives -= 1;
                            p->stats.hp = p->stats.max_hp;
                        } else {
                            p->stats.hp = 0;
                            p->stats.lives = 0;
                            gs->screen = SCREEN_GAMEOVER;
                            return;
                        }
                    }
                }
            }
            if (e->state_timer >= 0.25f) {
                e->ai_state = AI_APPROACH;
                e->state_timer = 0.0f;
            }
        } else {
            /* APPROACH / PATROL */
            float target_dx = (dx >= 0.0f) ? (dx - 32.0f) : (dx + 32.0f);
            float spd = 58.0f + (float)e->kind * 10.0f;
            if (fabsf(target_dx) > 6.0f) {
                e->x += ((target_dx > 0.0f) ? 1.0f : -1.0f) * spd * dt;
            }
            if (fabsf(dy) > 4.0f) {
                e->y += ((dy > 0.0f) ? 1.0f : -1.0f) * (spd * 0.65f) * dt;
            }
            e->x = clamp_f(e->x, 16.0f, gs->stage_width - 16.0f);
            e->y = clamp_f(e->y, PLAYFIELD_MIN_Y, PLAYFIELD_MAX_Y);

            if (fabsf(dx) <= 40.0f && fabsf(dy) <= DEPTH_TOLERANCE) {
                e->ai_state = AI_WINDUP;
                e->state_timer = 0.0f;
            }
        }
    }

    if (alive_count == 0) {
        if (gs->wave_index + 1 < MAX_WAVES) {
            gs->wave_index += 1;
            spawn_wave(gs, gs->wave_index);
        } else {
            if (gs->selected_stage + 1 >= gs->unlocked_stage && gs->unlocked_stage < MAX_STAGES) {
                gs->unlocked_stage = (uint8_t)(gs->selected_stage + 2);
                if (gs->unlocked_stage > MAX_STAGES) gs->unlocked_stage = MAX_STAGES;
            }
            gs->screen = SCREEN_VICTORY;
        }
    }
}

void game_step(GameState *gs,
               uint32_t buttons,
               uint32_t prev_buttons,
               int8_t analog_x,
               int8_t analog_y,
               float dt) {
    if (dt < 0.0f) dt = 0.0f;
    if (dt > MAX_DT) dt = MAX_DT;
    gs->frame_counter += 1;

    switch (gs->screen) {
        case SCREEN_TITLE:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_START | NEXUS_BTN_CROSS)) {
                gs->screen = SCREEN_CHAR_SELECT;
            }
            break;

        case SCREEN_CHAR_SELECT:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_LEFT)) {
                gs->selected_char = (uint8_t)((gs->selected_char + 3) % 4);
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_RIGHT)) {
                gs->selected_char = (uint8_t)((gs->selected_char + 1) % 4);
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS | NEXUS_BTN_START)) {
                gs->player.character_id = gs->selected_char;
                gs->screen = SCREEN_WORLD_MAP;
            }
            break;

        case SCREEN_WORLD_MAP:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_LEFT) && gs->selected_stage > 0) {
                gs->selected_stage -= 1;
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_RIGHT) &&
                gs->selected_stage + 1 < gs->unlocked_stage) {
                gs->selected_stage += 1;
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS | NEXUS_BTN_START)) {
                game_start_level(gs, gs->selected_stage);
            }
            break;

        case SCREEN_LEVEL:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_START)) {
                gs->pause_cursor = 0;
                gs->screen = SCREEN_PAUSE;
                break;
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CIRCLE) &&
                fabsf(gs->player.x - gs->shop_zone_x) <= 48.0f) {
                gs->shop_cursor = 0;
                gs->screen = SCREEN_SHOP;
                break;
            }
            step_player_combat(gs, buttons, prev_buttons, analog_x, analog_y, dt);
            if (gs->screen == SCREEN_LEVEL) {
                step_enemies_ai(gs, dt);
                gs->camera_x = clamp_f(gs->player.x - (float)(PSP_SCREEN_W / 2),
                                       0.0f,
                                       gs->stage_width - (float)PSP_SCREEN_W);
            }
            break;

        case SCREEN_SHOP:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_UP)) {
                gs->shop_cursor = (uint8_t)((gs->shop_cursor + MAX_SHOP_ITEMS - 1) % MAX_SHOP_ITEMS);
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_DOWN)) {
                gs->shop_cursor = (uint8_t)((gs->shop_cursor + 1) % MAX_SHOP_ITEMS);
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS)) {
                (void)game_shop_buy(gs, gs->shop_cursor);
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CIRCLE | NEXUS_BTN_START)) {
                gs->screen = SCREEN_LEVEL;
            }
            break;

        case SCREEN_PAUSE:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_UP | NEXUS_BTN_DOWN)) {
                gs->pause_cursor ^= 1u;
            }
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_START | NEXUS_BTN_CIRCLE)) {
                gs->screen = SCREEN_LEVEL;
            } else if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS)) {
                gs->screen = (gs->pause_cursor == 0) ? SCREEN_LEVEL : SCREEN_WORLD_MAP;
            }
            break;

        case SCREEN_VICTORY:
        case SCREEN_GAMEOVER:
            if (is_pressed(buttons, prev_buttons, NEXUS_BTN_CROSS | NEXUS_BTN_START)) {
                gs->screen = SCREEN_WORLD_MAP;
            }
            break;
    }
}

int game_shop_buy(GameState *gs, uint8_t item_idx) {
    if (item_idx >= MAX_SHOP_ITEMS) return 0;
    const ShopItem *it = &gs->shop_items[item_idx];
    PlayerState *p = &gs->player;
    if (p->stats.coins < it->cost) return 0;

    p->stats.coins -= it->cost;
    p->stats.str += it->str_bonus;
    p->stats.def += it->def_bonus;
    p->stats.spd += it->spd_bonus;
    p->stats.max_hp += it->max_hp_bonus;
    p->stats.hp += it->hp_restore;
    if (p->stats.hp > p->stats.max_hp) p->stats.hp = p->stats.max_hp;
    return 1;
}

uint32_t game_crc32(const uint8_t *data, size_t len) {
    uint32_t crc = 0xFFFFFFFFu;
    for (size_t i = 0; i < len; ++i) {
        crc ^= data[i];
        for (int b = 0; b < 8; ++b) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1u));
            crc = (crc >> 1) ^ (0xEDB88320u & mask);
        }
    }
    return ~crc;
}

void game_serialize_save(const GameState *gs, SaveDataBlob *out) {
    memset(out, 0, sizeof(*out));
    out->magic[0] = 'N';
    out->magic[1] = 'X';
    out->magic[2] = 'S';
    out->magic[3] = 'V';
    out->version = 1u;
    out->character_id = gs->player.character_id;
    out->unlocked_stage = gs->unlocked_stage;
    out->stats = gs->player.stats;
    out->crc32 = game_crc32((const uint8_t *)out, sizeof(*out) - sizeof(uint32_t));
}

int game_deserialize_save(GameState *gs, const SaveDataBlob *in) {
    if (in->magic[0] != 'N' || in->magic[1] != 'X' ||
        in->magic[2] != 'S' || in->magic[3] != 'V') {
        return 0;
    }
    if (in->version != 1u) return 0;
    uint32_t expected = game_crc32((const uint8_t *)in, sizeof(*in) - sizeof(uint32_t));
    if (in->crc32 != expected) return 0;

    gs->player.character_id = in->character_id;
    gs->selected_char = in->character_id;
    gs->unlocked_stage = in->unlocked_stage;
    gs->player.stats = in->stats;
    return 1;
}
