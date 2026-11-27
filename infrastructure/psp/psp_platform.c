#include "psp_platform.h"

#include <pspctrl.h>
#include <pspiofilemgr.h>
#include <pspkernel.h>
#include <psputils.h>
#include <stdlib.h>
#include <string.h>

#include "game_logic.h"

static volatile int g_running = 1;

static int exit_callback(int arg1, int arg2, void *common) {
    (void)arg1;
    (void)arg2;
    (void)common;
    g_running = 0;
    return 0;
}

static int callback_thread(SceSize args, void *argp) {
    (void)args;
    (void)argp;
    int cbid = sceKernelCreateCallback("NexusExitCallback", exit_callback, NULL);
    if (cbid >= 0) {
        sceKernelRegisterExitCallback(cbid);
    }
    sceKernelSleepThreadCB();
    return 0;
}

int psp_platform_init(void) {
    int thid = sceKernelCreateThread("NexusCallbackThread", callback_thread, 0x11, 0xFA0, 0, 0);
    if (thid >= 0) {
        sceKernelStartThread(thid, 0, 0);
    }
    sceCtrlSetSamplingCycle(0);
    sceCtrlSetSamplingMode(PSP_CTRL_MODE_ANALOG);
    g_running = 1;
    return 1;
}

void psp_platform_shutdown(void) {
    g_running = 0;
    sceKernelExitGame();
}

int psp_platform_is_running(void) {
    return g_running;
}

void psp_input_poll(uint32_t *out_buttons, int8_t *out_analog_x, int8_t *out_analog_y) {
    SceCtrlData pad;
    memset(&pad, 0, sizeof(pad));
    sceCtrlReadBufferPositive(&pad, 1);

    uint32_t btn = 0u;
    if (pad.Buttons & PSP_CTRL_UP)       btn |= NEXUS_BTN_UP;
    if (pad.Buttons & PSP_CTRL_DOWN)     btn |= NEXUS_BTN_DOWN;
    if (pad.Buttons & PSP_CTRL_LEFT)     btn |= NEXUS_BTN_LEFT;
    if (pad.Buttons & PSP_CTRL_RIGHT)    btn |= NEXUS_BTN_RIGHT;
    if (pad.Buttons & PSP_CTRL_CROSS)    btn |= NEXUS_BTN_CROSS;
    if (pad.Buttons & PSP_CTRL_SQUARE)   btn |= NEXUS_BTN_SQUARE;
    if (pad.Buttons & PSP_CTRL_TRIANGLE) btn |= NEXUS_BTN_TRIANGLE;
    if (pad.Buttons & PSP_CTRL_CIRCLE)   btn |= NEXUS_BTN_CIRCLE;
    if (pad.Buttons & PSP_CTRL_LTRIGGER) btn |= NEXUS_BTN_L;
    if (pad.Buttons & PSP_CTRL_RTRIGGER) btn |= NEXUS_BTN_R;
    if (pad.Buttons & PSP_CTRL_START)    btn |= NEXUS_BTN_START;
    if (pad.Buttons & PSP_CTRL_SELECT)   btn |= NEXUS_BTN_SELECT;

    *out_buttons = btn;
    *out_analog_x = (int8_t)((int)pad.Lx - 128);
    *out_analog_y = (int8_t)((int)pad.Ly - 128);
}

void *psp_mem_alloc_tracked(size_t size, uint32_t *tracked_total) {
    if (size == 0u) return NULL;
    if (tracked_total && (*tracked_total + (uint32_t)size) > PSP_RAM_BUDGET_BYTES) {
        return NULL;
    }
    /* Portable C99 16-byte aligned allocation for PSP GE / DMA buffers */
    size_t extra = 16u + sizeof(void *);
    uintptr_t raw = (uintptr_t)malloc(size + extra);
    if (!raw) return NULL;
    uintptr_t aligned = (raw + sizeof(void *) + 15u) & ~(uintptr_t)15u;
    ((void **)aligned)[-1] = (void *)raw;
    if (tracked_total) {
        *tracked_total += (uint32_t)size;
    }
    return (void *)aligned;
}

void psp_mem_free_tracked(void *ptr, size_t size, uint32_t *tracked_total) {
    if (!ptr) return;
    void *raw = ((void **)ptr)[-1];
    free(raw);
    if (tracked_total && *tracked_total >= (uint32_t)size) {
        *tracked_total -= (uint32_t)size;
    }
}

uint8_t *psp_io_read_file(const char *path, size_t *out_size, uint32_t *tracked_total) {
    SceUID fd = sceIoOpen(path, PSP_O_RDONLY, 0777);
    if (fd < 0) return NULL;

    SceOff file_len = sceIoLseek(fd, 0, PSP_SEEK_END);
    sceIoLseek(fd, 0, PSP_SEEK_SET);
    if (file_len <= 0 || file_len > (SceOff)PSP_RAM_BUDGET_BYTES) {
        sceIoClose(fd);
        return NULL;
    }

    size_t sz = (size_t)file_len;
    uint8_t *buf = (uint8_t *)psp_mem_alloc_tracked(sz, tracked_total);
    if (!buf) {
        sceIoClose(fd);
        return NULL;
    }

    size_t total_read = 0;
    while (total_read < sz) {
        int r = sceIoRead(fd, buf + total_read, sz - total_read);
        if (r <= 0) break;
        total_read += (size_t)r;
    }
    sceIoClose(fd);

    if (total_read != sz) {
        psp_mem_free_tracked(buf, sz, tracked_total);
        return NULL;
    }
    sceKernelDcacheWritebackAll();
    if (out_size) *out_size = sz;
    return buf;
}

int psp_save_write(const GameState *gs) {
    sceIoMkdir("ms0:/PSP", 0777);
    sceIoMkdir("ms0:/PSP/SAVEDATA", 0777);
    sceIoMkdir(PSP_SAVEDATA_DIR, 0777);

    SaveDataBlob blob;
    game_serialize_save(gs, &blob);

    SceUID fd = sceIoOpen(PSP_SAVE_TMP_FILE, PSP_O_WRONLY | PSP_O_CREAT | PSP_O_TRUNC, 0777);
    if (fd < 0) return 0;
    int written = sceIoWrite(fd, &blob, sizeof(blob));
    sceIoClose(fd);
    if (written != (int)sizeof(blob)) {
        sceIoRemove(PSP_SAVE_TMP_FILE);
        return 0;
    }
    sceIoRemove(PSP_SAVE_FILE);
    if (sceIoRename(PSP_SAVE_TMP_FILE, PSP_SAVE_FILE) < 0) {
        /* Fallback copy if rename fails on host filesystem */
        SceUID dst = sceIoOpen(PSP_SAVE_FILE, PSP_O_WRONLY | PSP_O_CREAT | PSP_O_TRUNC, 0777);
        if (dst < 0) return 0;
        int w2 = sceIoWrite(dst, &blob, sizeof(blob));
        sceIoClose(dst);
        sceIoRemove(PSP_SAVE_TMP_FILE);
        return (w2 == (int)sizeof(blob)) ? 1 : 0;
    }
    return 1;
}

int psp_save_read(GameState *gs) {
    SceUID fd = sceIoOpen(PSP_SAVE_FILE, PSP_O_RDONLY, 0777);
    if (fd < 0) return 0;

    SaveDataBlob blob;
    int r = sceIoRead(fd, &blob, sizeof(blob));
    sceIoClose(fd);
    if (r != (int)sizeof(blob)) return 0;

    return game_deserialize_save(gs, &blob);
}
