#include "peripheral.h"

static PocketPeripheral state;

unsigned pocket_peripheral_selftest(void) {
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0) != POCKET_DISCONNECTED) return 1;
    pocket_input_update(&state, 1, POCKET_A | POCKET_UP | POCKET_LEFT | 0x0100, -2, 2, 0.5f, -0.5f);
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0)) return 2;
    PocketInputState first = state.request.data.input;
    if (first.buttons != (POCKET_A | POCKET_UP | POCKET_LEFT) || first.lx != -32768 ||
        first.ly != 32767 || first.rx != 16383 || first.ry != -16384 ||
        first.left_trigger || first.right_trigger) return 3;
    pocket_input_update(&state, 1, POCKET_A | POCKET_UP | POCKET_LEFT, -2, 2, 0.5f, -0.5f);
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0) ||
        state.request.data.input.packet != first.packet) return 4;
    pocket_input_update(&state, 1, POCKET_B | POCKET_X | POCKET_Y | POCKET_DOWN | POCKET_RIGHT, 0, 0, 0, 0);
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0) ||
        state.request.data.input.buttons != 0xe00a || state.request.data.input.lx ||
        state.request.data.input.ly || state.request.data.input.rx || state.request.data.input.ry ||
        state.request.data.input.packet != first.packet + 1) return 5;
    if (pocket_peripheral_call(&state, POCKET_INPUT, 1) != POCKET_DISCONNECTED ||
        pocket_peripheral_call(&state, POCKET_INPUT, 4) != POCKET_INVALID ||
        state.request.data.input.buttons != 0xe00a) return 6;
    pocket_input_update(&state, 0, 0, 0, 0, 0, 0);
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0) != POCKET_DISCONNECTED) return 7;
    pocket_input_update(&state, 1, 0, 0, 0, 0, 0);
    if (pocket_peripheral_call(&state, POCKET_INPUT, 0) ||
        state.request.data.input.packet != first.packet + 3 || state.request.data.input.buttons) return 8;

    state.request.data.format = POCKET_PCM_S16_MONO;
    if (pocket_peripheral_call(&state, POCKET_AUDIO_INIT, 44100) != POCKET_INVALID) return 9;
    state.request.data.format = 0;
    if (pocket_peripheral_call(&state, POCKET_AUDIO_INIT, POCKET_PCM_RATE) != POCKET_INVALID) return 10;
    state.request.data.format = POCKET_PCM_S16_MONO;
    if (pocket_peripheral_call(&state, POCKET_AUDIO_INIT, POCKET_PCM_RATE) ||
        pocket_peripheral_call(&state, POCKET_AUDIO_START, 0) != POCKET_UNDERRUN) return 11;
    if (pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, POCKET_PCM_FRAMES + 1) != POCKET_INVALID ||
        pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, 0) != POCKET_INVALID || state.count) return 12;
    pocket_pcm_fixture(state.request.data.pcm, 0);
    if (pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, POCKET_PCM_FRAMES)) return 13;
    pocket_pcm_fixture(state.request.data.pcm, 1);
    if (pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, POCKET_PCM_FRAMES)) return 14;
    if (state.queued[120] != -750 || state.queued[POCKET_PCM_FRAMES + 120] != 750 ||
        pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, POCKET_PCM_FRAMES) != POCKET_QUEUE_FULL ||
        state.underruns != 1 || state.submissions != 2) return 15;
    if (pocket_peripheral_call(&state, POCKET_AUDIO_START, 0) ||
        pocket_peripheral_call(&state, POCKET_AUDIO_SUBMIT, POCKET_PCM_FRAMES) != POCKET_BAD_STATE ||
        !state.playing || pocket_peripheral_call(&state, POCKET_AUDIO_STOP, 0) ||
        state.playing || state.count || pocket_peripheral_call(&state, POCKET_AUDIO_CLOSE, 0) ||
        state.open || pocket_peripheral_call(&state, POCKET_AUDIO_START, 0) != POCKET_BAD_STATE) return 16;
    return 0;
}

#if POCKET_PERIPHERAL_MAIN
int main(void) { return pocket_peripheral_selftest(); }
#endif
