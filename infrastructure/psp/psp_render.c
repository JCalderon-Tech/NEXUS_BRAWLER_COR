#include "psp_render.h"

#include <pspdebug.h>
#include <pspdisplay.h>
#include <pspgu.h>
#include <pspkernel.h>
#include <stddef.h>

#include "game_types.h"

#define BUF_WIDTH 512
#define SCR_WIDTH PSP_SCREEN_W
#define SCR_HEIGHT PSP_SCREEN_H

static unsigned int __attribute__((aligned(16))) g_gu_list[262144];
static void *g_fbp0 = (void *)0;
static void *g_fbp1 = (void *)(BUF_WIDTH * SCR_HEIGHT * 2);
static void *g_zbp  = (void *)(BUF_WIDTH * SCR_HEIGHT * 4);

typedef struct {
    uint32_t color;
    float x, y, z;
} ColorVertex;

typedef struct {
    float u, v;
    uint32_t color;
    float x, y, z;
} TexVertex;

void psp_render_init(void) {
    sceGuInit();
    sceGuStart(GU_DIRECT, g_gu_list);
    sceGuDrawBuffer(GU_PSM_5650, g_fbp0, BUF_WIDTH);
    sceGuDispBuffer(SCR_WIDTH, SCR_HEIGHT, g_fbp1, BUF_WIDTH);
    sceGuDepthBuffer(g_zbp, BUF_WIDTH);
    sceGuOffset(2048 - (SCR_WIDTH / 2), 2048 - (SCR_HEIGHT / 2));
    sceGuViewport(2048, 2048, SCR_WIDTH, SCR_HEIGHT);
    sceGuDepthRange(65535, 0);
    sceGuScissor(0, 0, SCR_WIDTH, SCR_HEIGHT);
    sceGuEnable(GU_SCISSOR_TEST);
    sceGuFrontFace(GU_CW);
    sceGuShadeModel(GU_SMOOTH);
    sceGuEnable(GU_BLEND);
    sceGuBlendFunc(GU_ADD, GU_SRC_ALPHA, GU_ONE_MINUS_SRC_ALPHA, 0, 0);
    sceGuFinish();
    sceGuSync(0, 0);

    sceDisplayWaitVblankStart();
    sceGuDisplay(GU_TRUE);

    pspDebugScreenInitEx(NULL, PSP_DISPLAY_PIXEL_FORMAT_565, 0);
}

void psp_render_shutdown(void) {
    sceGuTerm();
}

void psp_render_begin_frame(uint32_t clear_abgr) {
    sceGuStart(GU_DIRECT, g_gu_list);
    sceGuClearColor(clear_abgr);
    sceGuClearDepth(0);
    sceGuClear(GU_COLOR_BUFFER_BIT | GU_DEPTH_BUFFER_BIT);
}

void psp_render_end_frame(void) {
    sceGuFinish();
    sceGuSync(0, 0);
    sceDisplayWaitVblankStart();
    sceGuSwapBuffers();
}

void psp_render_bind_psptex(const PspTexView *tex) {
    if (!tex) return;
    if (tex->clut && tex->clut_count > 0u) {
        sceGuClutMode(GU_PSM_8888, 0, 0xFF, 0);
        sceGuClutLoad(tex->clut_count / 8u, tex->clut);
    }
    sceGuTexMode(tex->psm, 0, 0, tex->swizzled ? GU_TRUE : GU_FALSE);
    sceGuTexImage(0, tex->width, tex->height, tex->width, tex->pixels);
    sceGuTexFunc(GU_TFX_MODULATE, GU_TCC_RGBA);
    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
    sceGuTexWrap(GU_CLAMP, GU_CLAMP);
}

void psp_render_draw_rect(float x, float y, float w, float h, uint32_t abgr) {
    sceGuDisable(GU_TEXTURE_2D);
    ColorVertex *v = (ColorVertex *)sceGuGetMemory(2 * sizeof(ColorVertex));
    v[0].color = abgr;
    v[0].x = x;
    v[0].y = y;
    v[0].z = 0.0f;
    v[1].color = abgr;
    v[1].x = x + w;
    v[1].y = y + h;
    v[1].z = 0.0f;
    sceGuDrawArray(GU_SPRITES, GU_COLOR_8888 | GU_VERTEX_32BITF | GU_TRANSFORM_2D, 2, 0, v);
}

void psp_render_draw_sprite(const PspTexView *tex,
                            float dx, float dy, float dw, float dh,
                            float u0, float v0, float u1, float v1,
                            uint32_t tint_abgr) {
    if (!tex) {
        psp_render_draw_rect(dx, dy, dw, dh, tint_abgr);
        return;
    }
    sceGuEnable(GU_TEXTURE_2D);
    psp_render_bind_psptex(tex);
    TexVertex *v = (TexVertex *)sceGuGetMemory(2 * sizeof(TexVertex));
    v[0].u = u0;
    v[0].v = v0;
    v[0].color = tint_abgr;
    v[0].x = dx;
    v[0].y = dy;
    v[0].z = 0.0f;
    v[1].u = u1;
    v[1].v = v1;
    v[1].color = tint_abgr;
    v[1].x = dx + dw;
    v[1].y = dy + dh;
    v[1].z = 0.0f;
    sceGuDrawArray(GU_SPRITES,
                   GU_TEXTURE_32BITF | GU_COLOR_8888 | GU_VERTEX_32BITF | GU_TRANSFORM_2D,
                   2, 0, v);
    sceGuDisable(GU_TEXTURE_2D);
}

void psp_render_draw_text_debug(int col, int row, const char *text) {
    if (!text) return;
    pspDebugScreenSetXY(col, row);
    pspDebugScreenPuts(text);
}
