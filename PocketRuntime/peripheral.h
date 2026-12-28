#ifndef POCKET_PERIPHERAL_H
#define POCKET_PERIPHERAL_H
#include <stdint.h>

enum {
    POCKET_INPUT = 1, POCKET_AUDIO_INIT, POCKET_AUDIO_SUBMIT, POCKET_AUDIO_START,
    POCKET_AUDIO_STOP, POCKET_AUDIO_CLOSE,
    POCKET_OK = 0, POCKET_INVALID = 87, POCKET_DISCONNECTED = 1167,
    POCKET_BAD_STATE = 20001, POCKET_UNDERRUN, POCKET_QUEUE_FULL,
    POCKET_PCM_RATE = 48000, POCKET_PCM_FRAMES = 12000,
    POCKET_PCM_S16_MONO = 0x00010010,
    POCKET_UP = 0x0001, POCKET_DOWN = 0x0002, POCKET_LEFT = 0x0004, POCKET_RIGHT = 0x0008,
    POCKET_A = 0x1000, POCKET_B = 0x2000, POCKET_X = 0x4000, POCKET_Y = 0x8000
};

typedef struct {
    uint32_t packet;
    uint16_t buttons;
    uint8_t left_trigger, right_trigger;
    int16_t lx, ly, rx, ry;
} PocketInputState;

static inline int16_t pocket_input_axis(float value) {
    if (value >= 1.0f) return 32767;
    if (value <= -1.0f) return -32768;
    if (value != value) return 0;
    return (int16_t)(value * (value < 0 ? 32768.0f : 32767.0f));
}

static inline void pocket_input_sample(PocketInputState *state, unsigned *connected, unsigned present,
                                       uint16_t buttons, uint8_t lt, uint8_t rt,
                                       float lx, float ly, float rx, float ry) {
    PocketInputState next = {0};
    if (present) {
        next.buttons = buttons & 0xF3FF;
        next.left_trigger = lt;
        next.right_trigger = rt;
        next.lx = pocket_input_axis(lx);
        next.ly = pocket_input_axis(ly);
        next.rx = pocket_input_axis(rx);
        next.ry = pocket_input_axis(ry);
    }
    next.packet = state->packet;
    if (*connected != !!present || next.buttons != state->buttons ||
        next.lx != state->lx || next.ly != state->ly || next.rx != state->rx || next.ry != state->ry ||
        next.left_trigger != state->left_trigger || next.right_trigger != state->right_trigger)
        ++next.packet;
    *state = next;
    *connected = !!present;
}

typedef struct {
    uint32_t operation, argument;
    union {
        PocketInputState input;
        uint32_t format;
        int16_t pcm[POCKET_PCM_FRAMES];
    } data;
} PocketPeripheralPacket;

typedef struct {
    PocketPeripheralPacket request;
    PocketInputState input;
    unsigned connected, open, playing, count, underruns, submissions, calls;
    int16_t queued[2 * POCKET_PCM_FRAMES];
} PocketPeripheral;

extern const char pocket_peripheral_identity[];
uint32_t pocket_peripheral_execute(void *context, uint8_t packet[24]);
uint32_t pocket_peripheral_bridge(void *context, uint32_t operation, uint32_t argument,
                                uint32_t marker, uint8_t *packet);
uint32_t pocket_peripheral_call(PocketPeripheral *state, uint32_t operation, uint32_t argument);
void pocket_input_update(PocketPeripheral *state, unsigned connected, uint16_t buttons,
                         float lx, float ly, float rx, float ry);
void pocket_pcm_fixture(int16_t samples[POCKET_PCM_FRAMES], unsigned second);
#endif
