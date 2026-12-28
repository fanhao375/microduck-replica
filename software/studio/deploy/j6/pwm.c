#define _GNU_SOURCE
#include <errno.h>
#include <linux/gpio.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <time.h>

#ifndef J6_RATE
#define J6_RATE 400
#endif

#define NS_SECOND 1000000000ULL
#define PERIOD (NS_SECOND / J6_RATE)
#define CHUNK 6
#define EARLY_NS 45000ULL
#define SPIN_LIMIT 100000ULL
#define DIM_WINDOW_NS 210000ULL
#define FADE_NS 160000000ULL

enum { START_TIME, NEXT_FRAME, MASK, LOST_FRAMES, LATE_EDGES, WRITES, FRAMES, MAX_DELAY,
       LAST_R, LAST_G, LAST_B, FROM_R, FROM_G, FROM_B, FADE_START, STATE_WORDS };
_Static_assert(STATE_WORDS == 15, "Keep rgb.PwmState in sync");
enum { NEW_EFFECT = 1, LEVEL_ONLY = 2 };

static uint64_t now_ns(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * NS_SECOND + now.tv_nsec;
}

static int wait_until(uint64_t target, int dim) {
    uint64_t now = now_ns();
    if (target > now + (dim ? DIM_WINDOW_NS : SPIN_LIMIT)) {
        uint64_t wake = target - EARLY_NS;
        struct timespec ts = { .tv_sec = wake / NS_SECOND, .tv_nsec = wake % NS_SECOND };
        int code;
        do {
            code = clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &ts, NULL);
        } while (code == EINTR);
        if (code) return -code;
    }
    while (now_ns() < target) {}
    return 0;
}

static int output(int fd, unsigned bits) {
#ifdef J6_ZERO_TEST
    bits = 0;
#endif
    struct gpio_v2_line_values values = { .bits = bits, .mask = 3 };
    int code;
    do {
        code = ioctl(fd, GPIO_V2_LINE_SET_VALUES_IOCTL, &values);
    } while (code < 0 && errno == EINTR);
    return code < 0 ? -errno : 0;
}

static int shift_rgb(int fd, unsigned next, uint64_t *state) {
    /* This RGB v1 board uses QA..QC only. Shifting n bits retains the low
     * (3 - n) bits of last at the top of next. Send only the missing bits
     * to limit intermediate colors on this register without a latch.
     * session() clears the entire register before and after playback. */
    unsigned last = (unsigned)state[MASK];
    if (last == next) return 0;
    unsigned steps = 1;
    while (steps < 3 && (((last << steps) ^ next) & (7u << steps) & 7u)) ++steps;
    for (unsigned count = steps; count > 0; --count) {
        unsigned data = (next >> (count - 1)) & 1u;
        int code;
        if (count != steps || data) {
            code = output(fd, data);
            if (code) return code;
        }
        code = output(fd, data | 2u);
        if (code) return code;
    }
    int code = output(fd, 0);
    if (code) return code;
    state[MASK] = next;
    ++state[WRITES];
    return 0;
}

/* A command replaces only the waveform. The last effective channel duties
 * and actual QA..QC mask belong to the open GPIO session, not the command. */
static void blend(const unsigned char *color, int level, uint64_t base, uint64_t *state) {
    unsigned values[3], peak = 0;
    for (int i = 0; i < 3; ++i) {
        values[i] = color[i] * level;
        if (values[i] > peak) peak = values[i];
    }
    /* Avoid sub-microsecond highlights. Compress (0, 1%] to [0.5%, 1%]
     * without flattening a 1% breathing effect or lifting intentional black. */
    if (peak && peak < 255) {
        unsigned scaled = (255 + peak) / 2;
        for (int i = 0; i < 3; ++i) values[i] = values[i] * scaled / peak;
    }
    double mix = 1;
    if (state[FADE_START]) {
        uint64_t elapsed = base - state[FADE_START];
        if (elapsed < FADE_NS) {
            double t = elapsed / (double)FADE_NS;
            mix = t * t * (3 - 2 * t);
        } else {
            state[FADE_START] = 0;
        }
    }
    for (int i = 0; i < 3; ++i)
        state[LAST_R + i] = (uint64_t)(state[FROM_R + i] * (1 - mix) + values[i] * mix + .5);
}

int j6_pwm_step(int fd, const unsigned char *colors, int count, double hz,
                int level, int change, uint64_t *state) {
    if (fd < 0 || !colors || !state || count < 1 || count > 2048 ||
        !(hz >= 0 && hz <= 2) || level < 1 || level > 100 ||
        change < 0 || change > LEVEL_ONLY) return -EINVAL;
    if (!state[START_TIME] || change) {
        uint64_t now = now_ns();
        if (state[START_TIME]) {
            for (int i = 0; i < 3; ++i) state[FROM_R + i] = state[LAST_R + i];
            state[FADE_START] = now;
        } else {
            prctl(PR_SET_TIMERSLACK, 1000UL, 0UL, 0UL, 0UL);
        }
        if (!state[START_TIME] || change == NEW_EFFECT) state[START_TIME] = now;
        state[NEXT_FRAME] = now;
    }
    for (int cycle = 0; cycle < CHUNK; ++cycle) {
        uint64_t now = now_ns();
        uint64_t base = state[NEXT_FRAME];
        /* Keep effect time and carrier time aligned even after a preemption. */
        if (now >= base + PERIOD) {
            uint64_t skipped = (now - base) / PERIOD;
            state[LOST_FRAMES] += skipped;
            base += skipped * PERIOD;
        }
        uint64_t end = base + PERIOD;
        double phase = (base - state[START_TIME]) * hz / (double)NS_SECOND;
        unsigned index = (uint64_t)(phase * count) % (unsigned)count;
        blend(colors + 3 * index, level, base, state);
        if (!hz && !state[FADE_START] && level == 100) {
            unsigned solid = 0;
            int binary = 1;
            for (int i = 0; i < 3; ++i) {
                if (state[LAST_R + i] == 25500) solid |= 1u << i;
                else if (state[LAST_R + i]) binary = 0;
            }
            if (binary) {
                int code = shift_rgb(fd, solid, state);
                return code ? code : 1;
            }
        }
        /* Budget each pulse from the actual wake time but keep the next
         * deadline absolute. A late wake must not drop a dim leading edge. */
        uint64_t rise = now_ns();
        uint64_t off[3];
        for (int i = 0; i < 3; ++i)
            off[i] = rise + (PERIOD * state[LAST_R + i]) / 25500;
        ++state[FRAMES];
        uint64_t due = base;
        now = rise;
        while (now < end) {
            uint64_t delay = now > due ? now - due : 0;
            if (delay > state[MAX_DELAY]) state[MAX_DELAY] = delay;
            if (delay > PERIOD / 10) ++state[LATE_EDGES];
            unsigned mask = 0;
            uint64_t target = end;
            for (int channel = 0; channel < 3; ++channel) {
                if (now < off[channel]) {
                    mask |= 1u << channel;
                    if (off[channel] < target) target = off[channel];
                }
            }
            int rising = due == base && !state[MASK] && mask && target - rise <= DIM_WINDOW_NS;
            int code = shift_rgb(fd, mask, state);
            if (code) return code;
            /* GPIO writes themselves may be delayed. Start short pulses at
             * the completed shift, not before acquiring the output pins. */
            if (rising) {
                uint64_t written = now_ns();
                if (written >= end) break;
                uint64_t spent = written - rise;
                for (int i = 0; i < 3; ++i)
                    if (mask & (1u << i)) off[i] += spent;
                rise = written;
                target = target + spent < end ? target + spent : end;
            }
            /* For a dim frame keep its entire leading pulse out of the
             * scheduler. Limit this to one short window per period, not
             * three independent busy waits for mixed-color edges. */
            code = wait_until(target, target - rise <= DIM_WINDOW_NS);
            if (code) return code;
            due = target;
            now = now_ns();
        }
        state[NEXT_FRAME] = end;
    }
    return 0;
}
