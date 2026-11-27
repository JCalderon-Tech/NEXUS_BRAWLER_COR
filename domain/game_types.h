#ifndef NEXUS_GAME_TYPES_H
#define NEXUS_GAME_TYPES_H

#include <stddef.h>
#include <stdint.h>

#define PSP_SCREEN_W 480
#define PSP_SCREEN_H 272
#define TARGET_FPS 60
#define FIXED_DT (1.0f / 60.0f)
#define MAX_DT 0.05f

#define PSP_RAM_BUDGET_BYTES (24u * 1024u * 1024u)
#define PSP_VRAM_BUDGET_BYTES (2u * 1024u * 1024u)

#define DEPTH_TOLERANCE 18.0f
#define Z_HIT_TOLERANCE 28.0f
#define PLAYFIELD_MIN_Y 140.0f
#define PLAYFIELD_MAX_Y 256.0f
#define DEFAULT_STAGE_WIDTH 1440.0f

#define MAX_ENEMIES 16
#define MAX_SHOP_ITEMS 6
#define MAX_WAVES 3
#define MAX_STAGES 7

/* Portable input bitmasks matching PSP hardware controller mapping */
#define NEXUS_BTN_UP       (1u << 0)
#define NEXUS_BTN_DOWN     (1u << 1)
#define NEXUS_BTN_LEFT     (1u << 2)
#define NEXUS_BTN_RIGHT    (1u << 3)
#define NEXUS_BTN_CROSS    (1u << 4)
#define NEXUS_BTN_SQUARE   (1u << 5)
#define NEXUS_BTN_TRIANGLE (1u << 6)
#define NEXUS_BTN_CIRCLE   (1u << 7)
#define NEXUS_BTN_L        (1u << 8)
#define NEXUS_BTN_R        (1u << 9)
#define NEXUS_BTN_START    (1u << 10)
#define NEXUS_BTN_SELECT   (1u << 11)

typedef enum {
    SCREEN_TITLE = 0,
    SCREEN_CHAR_SELECT,
    SCREEN_WORLD_MAP,
    SCREEN_LEVEL,
    SCREEN_SHOP,
    SCREEN_PAUSE,
    SCREEN_VICTORY,
    SCREEN_GAMEOVER
} GameScreen;

typedef enum {
    MOVE_IDLE = 0,
    MOVE_WALK,
    MOVE_JUMP,
    MOVE_LIGHT_1,
    MOVE_LIGHT_2,
    MOVE_LIGHT_3,
    MOVE_HEAVY,
    MOVE_BLOCK,
    MOVE_HURT
} MoveState;

typedef enum {
    AI_PATROL = 0,
    AI_APPROACH,
    AI_WINDUP,
    AI_ATTACK,
    AI_HURT,
    AI_KO
} EnemyAiState;

typedef struct {
    float x;
    float y;
    float w;
    float h;
} Box2D;

typedef struct {
    uint16_t tex_x;
    uint16_t tex_y;
    uint16_t tex_w;
    uint16_t tex_h;
    Box2D hitbox;
    Box2D hurtbox;
    uint8_t duration_frames;
    uint8_t active_hit;
} AnimFrame;

typedef struct {
    uint16_t level;
    uint32_t xp;
    uint32_t xp_next;
    uint32_t coins;
    int16_t str;
    int16_t def;
    int16_t spd;
    int16_t wp;
    int16_t hp;
    int16_t max_hp;
    int16_t gp;
    int16_t max_gp;
    uint8_t lives;
} RpgStats;

typedef struct {
    float x;
    float y;
    float z;
    float vx;
    float vy;
    float vz;
    int8_t facing; /* +1 right, -1 left */
    uint8_t character_id;
    uint8_t combo_step; /* 0..3 */
    uint8_t hit_registered;
    uint8_t blocking;
    MoveState move_state;
    float state_timer;
    float anim_time;
    float invuln_timer;
    RpgStats stats;
} PlayerState;

typedef struct {
    uint8_t active;
    uint8_t kind;
    int8_t facing;
    EnemyAiState ai_state;
    float x;
    float y;
    float z;
    float vx;
    int16_t hp;
    int16_t max_hp;
    int16_t atk_power;
    float state_timer;
    float anim_time;
    uint16_t coin_reward;
    uint16_t xp_reward;
    uint8_t hit_registered;
} EnemyState;

typedef struct {
    char name[32];
    uint16_t cost;
    int16_t str_bonus;
    int16_t def_bonus;
    int16_t spd_bonus;
    int16_t hp_restore;
    int16_t max_hp_bonus;
} ShopItem;

typedef struct {
    GameScreen screen;
    uint8_t selected_char;
    uint8_t selected_stage;
    uint8_t unlocked_stage;
    uint8_t wave_index; /* 0 .. MAX_WAVES-1 */
    uint8_t shop_cursor;
    uint8_t pause_cursor;
    float stage_width;
    float camera_x;
    float shop_zone_x;
    float hit_vfx_timer;
    float hit_vfx_x;
    float hit_vfx_y;
    uint32_t frame_counter;
    PlayerState player;
    EnemyState enemies[MAX_ENEMIES];
    ShopItem shop_items[MAX_SHOP_ITEMS];
    uint32_t tracked_ram_bytes;
} GameState;

typedef struct {
    uint8_t magic[4]; /* "NXSV" */
    uint32_t version;
    uint8_t character_id;
    uint8_t unlocked_stage;
    uint16_t reserved;
    RpgStats stats;
    uint32_t crc32;
} SaveDataBlob;

#endif /* NEXUS_GAME_TYPES_H */
