/* Deterministic timing and GPIO simulation, no hardware access. */
#define _GNU_SOURCE
// Some optimized toolchains define NDEBUG. These assertions exercise the worker.
#undef NDEBUG
#include <assert.h>
#include <stdint.h>
#include <sys/ioctl.h>
#include <time.h>
#include <linux/gpio.h>

static uint64_t ticks = 1000000, oversleep;
static unsigned reg, clock_high;
static uint64_t stall, first_high, first_low;

static int read_clock(clockid_t id, struct timespec *ts) {
    assert(id == CLOCK_MONOTONIC);
    ticks += 100;
    ts->tv_sec = ticks / 1000000000;
    ts->tv_nsec = ticks % 1000000000;
    return 0;
}

static int nap(clockid_t id, int flags, const struct timespec *ts, struct timespec *rest) {
    assert(id == CLOCK_MONOTONIC && flags == TIMER_ABSTIME && !rest);
    ticks = ts->tv_sec * 1000000000ULL + ts->tv_nsec + oversleep;
    oversleep = 0;
    return 0;
}

static int write_pins(int fd, unsigned long op, struct gpio_v2_line_values *val) {
    assert(fd == 9 && op == GPIO_V2_LINE_SET_VALUES_IOCTL && val->mask == 3);
    if (!clock_high && (val->bits & 2))
        reg = ((reg << 1) | (val->bits & 1)) & 7;
    clock_high = val->bits & 2;
    if (stall && reg == 2) {
        ticks += stall;
        stall = 0;
        first_high = ticks;
    }
    if (first_high && !first_low && reg == 0) first_low = ticks;
    return 0;
}

#define clock_gettime read_clock
#define clock_nanosleep nap
#define ioctl write_pins
#include "../deploy/j6/pwm.c"

int main(void) {
    const unsigned char red[] = {255,0,0}, green[] = {0,255,0}, blue[] = {0,0,255};
    const unsigned char dim[] = {2,4,0}, black[] = {0,0,0};
    uint64_t state[STATE_WORDS] = {0};
    assert(j6_pwm_step(9, red, 1, 0, 100, NEW_EFFECT, state) == 1 && reg == 1);
    ticks += 5000000000ULL; // constant output slept with no scheduled PWM
    assert(j6_pwm_step(9, green, 1, 0, 100, NEW_EFFECT, state) == 0);
    assert(state[LOST_FRAMES] == 0 && state[LAST_R] > 0 && state[LAST_G] > 0);
    for (int i = 0; i < 4; ++i) {
        assert(j6_pwm_step(9, green, 1, 0, 100, 0, state) == 0);
        assert(state[LAST_R] + state[LAST_G] >= 25499);
    }
    // Interrupt the blend. Resume from the mixed duty, not a stale target.
    uint64_t r = state[LAST_R], g = state[LAST_G];
    assert(j6_pwm_step(9, blue, 1, 0, 100, NEW_EFFECT, state) == 0);
    assert(state[LAST_R] <= r && state[LAST_R] > r * 9 / 10);
    assert(state[LAST_G] <= g && state[LAST_G] > g * 9 / 10);
    for (int i = 0; i < 30; ++i)
        j6_pwm_step(9, blue, 1, 0, 100, 0, state);
    assert(reg == 4 && state[LAST_B] == 25500);
    uint64_t start = state[START_TIME];
    assert(j6_pwm_step(9, blue, 1, 0, 8, LEVEL_ONLY, state) == 0);
    assert(start == state[START_TIME] && state[LAST_B] < 25500 && state[LAST_B] > 2040);
    for (int i = 0; i < 30; ++i)
        j6_pwm_step(9, blue, 1, 0, 8, 0, state);
    assert(state[LAST_B] == 2040);
    oversleep = PERIOD * 5;
    assert(j6_pwm_step(9, blue, 1, 0, 8, 0, state) == 0);
    assert(state[LOST_FRAMES] >= 4);
    uint64_t low[STATE_WORDS] = {0};
    assert(j6_pwm_step(9, dim, 1, .3, 5, NEW_EFFECT, low) == 0);
    // Keep the dim end visible but preserve motion even at 1% brightness.
    assert(low[LAST_G] >= 128 && low[LAST_G] < 255 && low[LAST_R] == low[LAST_G]/2);
    uint64_t minimum = low[LAST_G];
    assert(j6_pwm_step(9, green, 1, .3, 1, 0, low) == 0);
    assert(low[LAST_G] == 255 && low[LAST_G] > minimum);
    assert(j6_pwm_step(9, black, 1, .3, 5, 0, low) == 0);
    assert(!low[LAST_G] && !low[LAST_R] && !reg);
    // Preemption inside the leading write must not eat the entire dim pulse.
    stall = PERIOD / 5;
    assert(j6_pwm_step(9, green, 1, .3, 8, 0, low) == 0);
    assert(first_high && first_low > first_high + PERIOD * 7 / 100);
    return 0;
}
