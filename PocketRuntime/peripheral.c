#include "peripheral.h"
#include <stddef.h>

_Static_assert(sizeof(PocketInputState) == 16, "XINPUT_STATE size");
_Static_assert(offsetof(PocketInputState, lx) == 8, "XINPUT_GAMEPAD layout");
_Static_assert(offsetof(PocketPeripheralPacket, data) == 8, "guest bridge layout");

static int16_t axis(float value) {
    if (value >= 1.0f) return 32767;
    if (value <= -1.0f) return -32768;
    if (value != value) return 0;
    return (int16_t)(value * (value < 0 ? 32768.0f : 32767.0f));
}

void pocket_input_update(PocketPeripheral *state, unsigned connected, uint16_t buttons,
                         float lx, float ly, float rx, float ry) {
    PocketInputState next = {0};
    if (connected) {
        next.buttons = buttons & 0xF00F;
        next.lx = axis(lx);
        next.ly = axis(ly);
        next.rx = axis(rx);
        next.ry = axis(ry);
    }
    PocketInputState old = state->input;
    next.packet = old.packet;
    if (state->connected != !!connected || next.buttons != old.buttons ||
        next.lx != old.lx || next.ly != old.ly || next.rx != old.rx || next.ry != old.ry)
        ++next.packet;
    state->connected = !!connected;
    state->input = next;
}

void pocket_pcm_fixture(int16_t samples[POCKET_PCM_FRAMES], unsigned second) {
    const unsigned period = second ? 80 : 120;
    for (unsigned i = 0; i < POCKET_PCM_FRAMES; ++i) {
        const unsigned phase = i % period;
        const unsigned triangle = phase < period / 2 ? phase : period - phase;
        const int amplitude = (int)(12000 * triangle / period) - 3000;
        const unsigned remaining = POCKET_PCM_FRAMES - 1 - i;
        const unsigned edge = i < remaining ? i : remaining;
        samples[i] = (int16_t)(amplitude * (int)(edge < 480 ? edge : 480) / 480);
    }
}

uint32_t pocket_peripheral_bridge(void *context, uint32_t operation, uint32_t argument,
                                 uint32_t marker, uint8_t *packet) {
    PocketPeripheral *state = context;
    if (!state || marker != 0x50455249 || packet != (uint8_t *)&state->request)
        return POCKET_INVALID;
    ++state->calls;
    switch (operation) {
    case POCKET_INPUT:
        if (argument > 3) return POCKET_INVALID;
        if (argument || !state->connected) return POCKET_DISCONNECTED;
        state->request.data.input = state->input;
        return POCKET_OK;
    case POCKET_AUDIO_INIT:
        if (state->open) return POCKET_BAD_STATE;
        if (argument != POCKET_PCM_RATE || state->request.data.format != POCKET_PCM_S16_MONO)
            return POCKET_INVALID;
        state->open = 1;
        state->count = state->submissions = state->underruns = 0;
        return POCKET_OK;
    case POCKET_AUDIO_SUBMIT:
        if (!state->open || state->playing) return POCKET_BAD_STATE;
        if (argument != POCKET_PCM_FRAMES) return POCKET_INVALID;
        if (state->count == 2) return POCKET_QUEUE_FULL;
        for (unsigned i = 0; i < argument; ++i)
            state->queued[state->count * POCKET_PCM_FRAMES + i] = state->request.data.pcm[i];
        ++state->count;
        ++state->submissions;
        return POCKET_OK;
    case POCKET_AUDIO_START:
        if (!state->open || state->playing) return POCKET_BAD_STATE;
        if (state->count != 2) {
            ++state->underruns;
            return POCKET_UNDERRUN;
        }
        state->playing = 1;
        return POCKET_OK;
    case POCKET_AUDIO_STOP:
        if (!state->open) return POCKET_BAD_STATE;
        state->playing = state->count = 0;
        return POCKET_OK;
    case POCKET_AUDIO_CLOSE:
        state->playing = state->open = state->count = 0;
        return POCKET_OK;
    default:
        return POCKET_INVALID;
    }
}

uint32_t pocket_peripheral_call(PocketPeripheral *state, uint32_t operation, uint32_t argument) {
    state->request.operation = operation;
    state->request.argument = argument;
    return pocket_peripheral_execute(state, (uint8_t *)&state->request);
}
