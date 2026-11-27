#ifndef NEXUS_PSP_PLATFORM_H
#define NEXUS_PSP_PLATFORM_H

#include <stddef.h>
#include <stdint.h>

#include "game_types.h"

#define PSP_GAME_ROOT_DIR "ms0:/PSP/GAME/NEXUS_BRAWLER/"
#define PSP_SAVEDATA_DIR  "ms0:/PSP/SAVEDATA/NXBR00001/"
#define PSP_SAVE_FILE     "ms0:/PSP/SAVEDATA/NXBR00001/SAVE.BIN"
#define PSP_SAVE_TMP_FILE "ms0:/PSP/SAVEDATA/NXBR00001/SAVE.TMP"

int psp_platform_init(void);
void psp_platform_shutdown(void);
int psp_platform_is_running(void);

void psp_input_poll(uint32_t *out_buttons, int8_t *out_analog_x, int8_t *out_analog_y);

void *psp_mem_alloc_tracked(size_t size, uint32_t *tracked_total);
void psp_mem_free_tracked(void *ptr, size_t size, uint32_t *tracked_total);

uint8_t *psp_io_read_file(const char *path, size_t *out_size, uint32_t *tracked_total);
int psp_save_write(const GameState *gs);
int psp_save_read(GameState *gs);

#endif /* NEXUS_PSP_PLATFORM_H */
