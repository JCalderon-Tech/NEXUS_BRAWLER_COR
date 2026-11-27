#ifndef NEXUS_PSP_RENDER_H
#define NEXUS_PSP_RENDER_H

#include <stdint.h>

#include "asset_formats.h"

void psp_render_init(void);
void psp_render_shutdown(void);

void psp_render_begin_frame(uint32_t clear_abgr);
void psp_render_end_frame(void);

void psp_render_bind_psptex(const PspTexView *tex);
void psp_render_draw_rect(float x, float y, float w, float h, uint32_t abgr);
void psp_render_draw_sprite(const PspTexView *tex,
                            float dx, float dy, float dw, float dh,
                            float u0, float v0, float u1, float v1,
                            uint32_t tint_abgr);
void psp_render_draw_text_debug(int col, int row, const char *text);

#endif /* NEXUS_PSP_RENDER_H */
