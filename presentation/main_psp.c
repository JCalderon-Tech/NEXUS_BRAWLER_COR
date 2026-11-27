#include <pspkernel.h>
#include <stddef.h>
#include <stdint.h>

#include "asset_formats.h"
#include "game_logic.h"
#include "game_types.h"
#include "psp_audio.h"
#include "psp_game_view.h"
#include "psp_platform.h"
#include "psp_render.h"

PSP_MODULE_INFO("NEXUS_BRAWLER", 0, 1, 0);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER | THREAD_ATTR_VFPU);
PSP_HEAP_SIZE_KB(20480); /* Cap user heap below 24 MB budget */

int main(void) {
    psp_platform_init();
    psp_render_init();
    psp_audio_init();

    GameState gs;
    game_init(&gs);
    (void)psp_save_read(&gs);

    size_t tex_size = 0;
    uint8_t *tex_buf = psp_io_read_file(
        PSP_GAME_ROOT_DIR "textures/0x00105050_c0_r0.psptex",
        &tex_size,
        &gs.tracked_ram_bytes);
    PspTexView sheet_tex;
    int has_sheet = (tex_buf != NULL) && psptex_parse(tex_buf, tex_size, &sheet_tex);

    size_t loc_size = 0;
    uint8_t *loc_buf = psp_io_read_file(
        PSP_GAME_ROOT_DIR "localization/Spanish.psploc",
        &loc_size,
        &gs.tracked_ram_bytes);
    PspLocTable loc_table;
    int has_loc = (loc_buf != NULL) && psploc_parse(loc_buf, loc_size, &loc_table);

    PspViewAssets view_assets = {
        .sheet_tex = &sheet_tex,
        .loc_table = &loc_table,
        .has_sheet = has_sheet,
        .has_loc = has_loc
    };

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
    psp_mem_free_tracked(tex_buf, tex_size, &gs.tracked_ram_bytes);
    psp_mem_free_tracked(loc_buf, loc_size, &gs.tracked_ram_bytes);
    psp_platform_shutdown();
    return 0;
}
