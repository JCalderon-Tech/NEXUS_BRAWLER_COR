#include "asset_formats.h"

#include <math.h>
#include <string.h>

static uint16_t rd_u16_le(const uint8_t *p) {
    return (uint16_t)p[0] | ((uint16_t)p[1] << 8);
}

static int16_t rd_i16_le(const uint8_t *p) {
    return (int16_t)rd_u16_le(p);
}

static uint32_t rd_u32_le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static float rd_f32_le(const uint8_t *p) {
    uint32_t bits = rd_u32_le(p);
    float val = 0.0f;
    memcpy(&val, &bits, sizeof(val));
    return val;
}

static int is_pot(uint16_t n) {
    return (n > 0u) && ((n & (n - 1u)) == 0u);
}

int psptex_parse(const uint8_t *buf, size_t len, PspTexView *out) {
    if (!buf || !out || len < PSPTEX_HEADER_BYTES) return 0;
    if (buf[0] != 'P' || buf[1] != 'T' || buf[2] != 'E' || buf[3] != 'X') return 0;

    uint16_t version = rd_u16_le(buf + 4);
    if (version != 1u) return 0;

    uint16_t w = rd_u16_le(buf + 6);
    uint16_t h = rd_u16_le(buf + 8);
    if (!is_pot(w) || !is_pot(h) || w > 512u || h > 512u) return 0;

    out->width = w;
    out->height = h;
    out->orig_w = rd_u16_le(buf + 10);
    out->orig_h = rd_u16_le(buf + 12);
    out->tile_col = rd_u16_le(buf + 14);
    out->tile_row = rd_u16_le(buf + 16);
    out->psm = buf[18];
    out->swizzled = buf[19];
    out->clut_count = rd_u16_le(buf + 20);
    out->resource_id = rd_u32_le(buf + 22);
    out->clut_len = rd_u32_le(buf + 26);
    out->pixel_len = rd_u32_le(buf + 30);

    size_t expected = (size_t)PSPTEX_HEADER_BYTES + out->clut_len + out->pixel_len;
    if (len != expected) return 0;

    out->clut = (out->clut_len > 0u) ? (buf + PSPTEX_HEADER_BYTES) : NULL;
    out->pixels = buf + PSPTEX_HEADER_BYTES + out->clut_len;
    return 1;
}

int pspanim_parse(const uint8_t *buf, size_t len, PspAnimClip *out) {
    if (!buf || !out || len < PSPANIM_HEADER_BYTES) return 0;
    if (buf[0] != 'P' || buf[1] != 'A' || buf[2] != 'N' || buf[3] != 'M') return 0;

    uint16_t version = rd_u16_le(buf + 4);
    if (version != 1u) return 0;

    uint16_t frame_count = rd_u16_le(buf + 6);
    if (frame_count == 0u) return 0;
    size_t expected = (size_t)PSPANIM_HEADER_BYTES + (size_t)frame_count * PSPANIM_FRAME_BYTES;
    if (len != expected) return 0;

    out->frame_count = frame_count;
    out->anim_id = rd_u32_le(buf + 8);
    out->texture_id = rd_u32_le(buf + 12);
    out->duration_s = rd_f32_le(buf + 16);
    out->pivot_x = rd_f32_le(buf + 20);
    out->pivot_y = rd_f32_le(buf + 24);
    out->frames_raw = buf + PSPANIM_HEADER_BYTES;
    return 1;
}

int pspanim_sample_frame(const PspAnimClip *clip, float time_s, PspAnimFrame *out_frame) {
    if (!clip || !out_frame || clip->frame_count == 0u || !clip->frames_raw) return 0;
    float dur = (clip->duration_s > 0.01f) ? clip->duration_s : ((float)clip->frame_count * 0.08f);
    float t = fmodf(time_s, dur);
    if (t < 0.0f) t += dur;

    uint16_t chosen = 0u;
    for (uint16_t i = 0u; i < clip->frame_count; ++i) {
        const uint8_t *rec = clip->frames_raw + (size_t)i * PSPANIM_FRAME_BYTES;
        float ft = rd_f32_le(rec);
        if (ft <= t) {
            chosen = i;
        } else {
            break;
        }
    }

    const uint8_t *f = clip->frames_raw + (size_t)chosen * PSPANIM_FRAME_BYTES;
    out_frame->time_s = rd_f32_le(f);
    out_frame->tex_x = rd_i16_le(f + 4);
    out_frame->tex_y = rd_i16_le(f + 6);
    out_frame->tex_w = rd_i16_le(f + 8);
    out_frame->tex_h = rd_i16_le(f + 10);
    out_frame->off_x = rd_i16_le(f + 12);
    out_frame->off_y = rd_i16_le(f + 14);
    return 1;
}

int psploc_parse(const uint8_t *buf, size_t len, PspLocTable *out) {
    if (!buf || !out || len < PSPLOC_HEADER_BYTES) return 0;
    if (buf[0] != 'P' || buf[1] != 'L' || buf[2] != 'O' || buf[3] != 'C') return 0;

    uint32_t version = rd_u32_le(buf + 4);
    if (version != 1u) return 0;

    uint32_t count = rd_u32_le(buf + 8);
    uint32_t blob_len = rd_u32_le(buf + 12);
    size_t table_bytes = (size_t)count * PSPLOC_RECORD_BYTES;
    if (len < PSPLOC_HEADER_BYTES + table_bytes + blob_len) return 0;

    out->entry_count = count;
    out->blob_len = blob_len;
    out->records = buf + PSPLOC_HEADER_BYTES;
    out->blob = (const char *)(buf + PSPLOC_HEADER_BYTES + table_bytes);
    return 1;
}

int psploc_find_key(const PspLocTable *tbl, const char *key, char *out_buf, size_t out_cap) {
    if (!tbl || !key || !out_buf || out_cap == 0u) return 0;
    size_t target_len = strlen(key);

    for (uint32_t i = 0; i < tbl->entry_count; ++i) {
        const uint8_t *rec = tbl->records + (size_t)i * PSPLOC_RECORD_BYTES;
        uint32_t k_off = rd_u32_le(rec + 4);
        uint32_t k_len = rd_u32_le(rec + 8);
        uint32_t t_off = rd_u32_le(rec + 12);
        uint32_t t_len = rd_u32_le(rec + 16);

        if (k_off + k_len > tbl->blob_len || t_off + t_len > tbl->blob_len) continue;
        if (k_len == target_len && memcmp(tbl->blob + k_off, key, target_len) == 0) {
            size_t copy_len = (t_len < out_cap - 1u) ? t_len : (out_cap - 1u);
            memcpy(out_buf, tbl->blob + t_off, copy_len);
            out_buf[copy_len] = '\0';
            return 1;
        }
    }
    return 0;
}
