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

/* Draw sprite quad using texel pixel coordinates (tx, ty, tw, th) inside tex */
void psp_render_draw_sprite(const PspTexView *tex,
                            float dx, float dy, float dw, float dh,
                            float tx, float ty, float tw, float th,
                            int flip_h,
                            uint32_t tint_abgr);

void psp_render_draw_anim_frame(const PspTexView *tex,
                                const PspAnimClip *clip,
                                const PspAnimFrame *frame,
                                float world_sx, float world_sy,
                                int flip_h,
                                uint32_t tint_abgr);

void psp_render_draw_text_debug(int col, int row, const char *text);

#endif /* NEXUS_PSP_RENDER_H */
