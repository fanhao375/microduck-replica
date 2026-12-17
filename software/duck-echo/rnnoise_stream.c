/* Microduck stereo PCM adapter; RNNoise remains a separately built BSD library. */
#include <errno.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "rnnoise.h"

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error "This PCM adapter requires a little-endian host"
#endif

int main(int argc, char **argv) {
    int channel = 1, result = 0;
    if (argc != 3 || strcmp(argv[1], "--channel") ||
        (strcmp(argv[2], "0") && strcmp(argv[2], "1"))) {
        fprintf(stderr, "usage: rnnoise-stream --channel 0|1\n");
        return 64;
    }
    channel = argv[2][0] - '0';
    if (rnnoise_get_frame_size() != 480) return 65;
    DenoiseState *state = rnnoise_create(NULL);
    if (!state) return 70;
    int16_t input[960], output[960];
    float samples[480], clean[480];
    for (;;) {
        size_t bytes = fread(input, 1, sizeof(input), stdin);
        if (ferror(stdin)) { result = 74; break; }
        if (!bytes) break;
        if (bytes % 4) { result = 65; break; }
        size_t frames = bytes / 4;
        for (size_t i = 0; i < 480; ++i)
            samples[i] = i < frames ? input[2*i + channel] : 0;
        rnnoise_process_frame(state, clean, samples);
        for (size_t i = 0; i < frames; ++i) {
            if (!isfinite(clean[i])) { result = 65; goto done; }
            output[2*i] = input[2*i + channel];
            float value = fmaxf(-32768.f, fminf(32767.f, clean[i]));
            output[2*i+1] = (int16_t)lrintf(value);
        }
        if (fwrite(output, 4, frames, stdout) != frames || fflush(stdout)) {
            result = 74; break;
        }
    }
done:
    rnnoise_destroy(state);
    return result;
}
