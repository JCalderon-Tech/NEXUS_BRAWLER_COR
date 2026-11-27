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
    sceGuEnable(GU_ALPHA_TEST);
    sceGuAlphaFunc(GU_GREATER, 0x10, 0xFF);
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
        sceGuClutLoad((int)(tex->clut_count / 8u), tex->clut);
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
                            float tx, float ty, float tw, float th,
                            int flip_h,
                            uint32_t tint_abgr) {
    if (!tex) {
        psp_render_draw_rect(dx, dy, dw, dh, tint_abgr);
        return;
    }
    sceGuEnable(GU_TEXTURE_2D);
    psp_render_bind_psptex(tex);
    TexVertex *v = (TexVertex *)sceGuGetMemory(2 * sizeof(TexVertex));
    float u0 = flip_h ? (tx + tw) : tx;
    float u1 = flip_h ? tx : (tx + tw);
    v[0].u = u0;
    v[0].v = ty;
    v[0].color = tint_abgr;
    v[0].x = dx;
    v[0].y = dy;
    v[0].z = 0.0f;
    v[1].u = u1;
    v[1].v = ty + th;
    v[1].color = tint_abgr;
    v[1].x = dx + dw;
    v[1].y = dy + dh;
    v[1].z = 0.0f;
    sceGuDrawArray(GU_SPRITES,
                   GU_TEXTURE_32BITF | GU_COLOR_8888 | GU_VERTEX_32BITF | GU_TRANSFORM_2D,
                   2, 0, v);
    sceGuDisable(GU_TEXTURE_2D);
}

void psp_render_draw_anim_frame(const PspTexView *tex,
                                const PspAnimClip *clip,
                                const PspAnimFrame *frame,
                                float world_sx, float world_sy,
                                int flip_h,
                                uint32_t tint_abgr) {
    if (!tex || !clip || !frame || frame->tex_w <= 0 || frame->tex_h <= 0) return;
    float fw = (float)frame->tex_w;
    float fh = (float)frame->tex_h;
    /* Anchor character feet at world_sy using Onyx offset/frame height */
    float dx = flip_h ? (world_sx - (fw * 0.5f)) : (world_sx - (fw * 0.5f));
    float dy = world_sy - fh;
    psp_render_draw_sprite(tex,
                           dx, dy, fw, fh,
                           (float)frame->tex_x, (float)frame->tex_y, fw, fh,
                           flip_h,
                           tint_abgr);
}

void psp_render_draw_text_debug(int col, int row, const char *text) {
    if (!text) return;
    pspDebugScreenSetXY(col, row);
    pspDebugScreenPuts(text);
}
