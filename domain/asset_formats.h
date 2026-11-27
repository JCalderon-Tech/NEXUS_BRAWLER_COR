#ifndef NEXUS_ASSET_FORMATS_H
#define NEXUS_ASSET_FORMATS_H

#include <stddef.h>
#include <stdint.h>

#define PSPTEX_HEADER_BYTES 34u
#define PSPLOC_HEADER_BYTES 16u
#define PSPLOC_RECORD_BYTES 20u

typedef struct {
    uint16_t width;
    uint16_t height;
    uint16_t orig_w;
    uint16_t orig_h;
    uint16_t tile_col;
    uint16_t tile_row;
    uint8_t psm;
    uint8_t swizzled;
    uint16_t clut_count;
    uint32_t resource_id;
    uint32_t clut_len;
    uint32_t pixel_len;
    const uint8_t *clut;
    const uint8_t *pixels;
} PspTexView;

typedef struct {
    uint32_t entry_count;
    uint32_t blob_len;
    const uint8_t *records;
    const char *blob;
} PspLocTable;

int psptex_parse(const uint8_t *buf, size_t len, PspTexView *out);
int psploc_parse(const uint8_t *buf, size_t len, PspLocTable *out);
int psploc_find_key(const PspLocTable *tbl, const char *key, char *out_buf, size_t out_cap);

#endif /* NEXUS_ASSET_FORMATS_H */
