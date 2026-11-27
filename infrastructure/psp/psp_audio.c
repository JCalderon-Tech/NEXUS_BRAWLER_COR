#include "psp_audio.h"

#include <pspaudio.h>
#include <pspiofilemgr.h>
#include <pspkernel.h>
#include <string.h>

static int g_channel = -1;
static int g_thread_id = -1;
static volatile int g_audio_running = 0;
static char g_bgm_path[256];

/* Double-buffered 2 x 64 KB streaming ring buffer: total 128 KB static footprint */
static uint8_t __attribute__((aligned(64))) g_ring_buf[2][PSP_AUDIO_RING_HALF_BYTES];

static uint32_t find_wav_data_offset(SceUID fd, uint32_t *out_data_size) {
    uint8_t hdr[44];
    sceIoLseek(fd, 0, PSP_SEEK_SET);
    if (sceIoRead(fd, hdr, sizeof(hdr)) < 44) return 0u;
    if (memcmp(hdr, "RIFF", 4) != 0 || memcmp(hdr + 8, "WAVE", 4) != 0) return 0u;
    *out_data_size = (uint32_t)hdr[40] | ((uint32_t)hdr[41] << 8) |
                     ((uint32_t)hdr[42] << 16) | ((uint32_t)hdr[43] << 24);
    return 44u;
}

static int audio_stream_thread(SceSize args, void *argp) {
    (void)args;
    (void)argp;
    SceUID fd = sceIoOpen(g_bgm_path, PSP_O_RDONLY, 0777);
    if (fd < 0) {
        g_audio_running = 0;
        return 0;
    }

    uint32_t data_size = 0;
    uint32_t data_start = find_wav_data_offset(fd, &data_size);
    if (data_start == 0u) {
        sceIoClose(fd);
        g_audio_running = 0;
        return 0;
    }

    sceIoLseek(fd, (SceOff)data_start, PSP_SEEK_SET);
    int active_half = 0;
    const size_t step_bytes = (size_t)PSP_AUDIO_SAMPLES_PER_CHUNK * 4u;

    while (g_audio_running) {
        int bytes_read = sceIoRead(fd, g_ring_buf[active_half], PSP_AUDIO_RING_HALF_BYTES);
        if (bytes_read <= 0) {
            sceIoLseek(fd, (SceOff)data_start, PSP_SEEK_SET);
            continue;
        }
        size_t pos = 0;
        while (pos + step_bytes <= (size_t)bytes_read && g_audio_running) {
            sceAudioOutputBlocking(g_channel, PSP_AUDIO_VOLUME_MAX,
                                   g_ring_buf[active_half] + pos);
            pos += step_bytes;
        }
        active_half ^= 1;
    }

    sceIoClose(fd);
    return 0;
}

int psp_audio_init(void) {
    g_channel = sceAudioChReserve(PSP_AUDIO_NEXT_CHANNEL,
                                  PSP_AUDIO_SAMPLES_PER_CHUNK,
                                  PSP_AUDIO_FORMAT_STEREO);
    return (g_channel >= 0) ? 1 : 0;
}

int psp_audio_start_bgm_stream(const char *wav_path) {
    if (g_channel < 0 || !wav_path) return 0;
    psp_audio_stop_bgm();

    size_t len = strlen(wav_path);
    if (len >= sizeof(g_bgm_path)) len = sizeof(g_bgm_path) - 1u;
    memcpy(g_bgm_path, wav_path, len);
    g_bgm_path[len] = '\0';
    g_audio_running = 1;

    g_thread_id = sceKernelCreateThread("NexusAudioStream",
                                        audio_stream_thread,
                                        0x12,
                                        0x4000,
                                        PSP_THREAD_ATTR_USER,
                                        NULL);
    if (g_thread_id < 0) {
        g_audio_running = 0;
        return 0;
    }
    sceKernelStartThread(g_thread_id, 0, NULL);
    return 1;
}

void psp_audio_stop_bgm(void) {
    g_audio_running = 0;
    if (g_thread_id >= 0) {
        sceKernelWaitThreadEnd(g_thread_id, NULL);
        sceKernelDeleteThread(g_thread_id);
        g_thread_id = -1;
    }
}

void psp_audio_shutdown(void) {
    psp_audio_stop_bgm();
    if (g_channel >= 0) {
        sceAudioChRelease(g_channel);
        g_channel = -1;
    }
}
