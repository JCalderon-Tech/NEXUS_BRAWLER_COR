#ifndef NEXUS_PSP_AUDIO_H
#define NEXUS_PSP_AUDIO_H

#include <stdint.h>

#define PSP_AUDIO_RING_HALF_BYTES (64u * 1024u)
#define PSP_AUDIO_SAMPLES_PER_CHUNK 1024

int psp_audio_init(void);
int psp_audio_start_bgm_stream(const char *wav_path);
void psp_audio_stop_bgm(void);
void psp_audio_shutdown(void);

#endif /* NEXUS_PSP_AUDIO_H */
