#include "scene_peripherals.h"
#include "peripheral.h"
#include "runtime/hle/hle.h"

#include <algorithm>
#include <chrono>
#include <cstring>
#include <mutex>

namespace recomp {
namespace {

constexpr uint32_t wave_handle = 0x504c0001;
constexpr uint32_t mm_error = 1, mm_allocated = 4, mm_invalid_handle = 5, mm_invalid = 11;
constexpr uint32_t wave_bad_format = 32, wave_playing = 33, wave_unprepared = 34;
constexpr uint32_t done = 1, prepared = 2, queued = 16;
constexpr size_t wave_header_size = 48;
constexpr uint64_t max_sample_bytes = 128 * 1024;

uint64_t time_us() {
    using namespace std::chrono;
    return duration_cast<microseconds>(steady_clock::now().time_since_epoch()).count();
}

bool access(gaddr address, size_t size, Prot permission) {
    const auto& memory = g_proc->mem;
    if (!address || !size || address >= memory.size() || size > memory.size() - address) return false;
    for (gaddr page = address & ~(GuestMemory::kPageSize - 1); page < address + size; page += GuestMemory::kPageSize)
        if (!(unsigned(memory.QueryProt(page)) & unsigned(permission))) return false;
    return true;
}

struct Controller {
    PocketInputState state{};
    unsigned connected{};
    uint64_t arrival{}, last_poll{}, pending_present{};
    uint32_t observed_packet{};
    uint16_t observed_buttons{};
    bool active{}, guest_connected{};
    SceneInputMetrics metrics{};
};

struct Audio {
    SceneAudioHost host{};
    SceneAudioMetrics metrics{};
    unsigned rate{};
    gaddr header{};
    uint64_t pending{}, submitted_at{};
    bool completed{};
};

std::mutex guard;
Controller controller;
Audio audio;
uint64_t ticket_sequence;

void apply_completion() {
    if (!audio.completed) return;
    if (access(audio.header, wave_header_size, Prot::W)) Wr32(audio.header + 24, done | prepared);
    audio.pending = 0;
    audio.completed = false;
}

void cancel_locked() {
    apply_completion();
    if (audio.pending) {
        ++audio.metrics.interrupted;
        audio.completed = true;
        apply_completion();
    }
    if (audio.host.stop) audio.host.stop(audio.host.context);
}

} // namespace

void SceneUpdateController(bool connected, uint16_t buttons, uint8_t lt, uint8_t rt,
                           float lx, float ly, float rx, float ry) {
    const uint64_t now = time_us();
    std::lock_guard lock(guard);
    const auto old = controller.state;
    const bool was_connected = controller.connected;
    pocket_input_sample(&controller.state, &controller.connected, connected, buttons, lt, rt, lx, ly, rx, ry);
    if (controller.state.packet == old.packet) return;
    controller.arrival = now;
    if (!controller.active) return;
    auto& metrics = controller.metrics;
    ++metrics.native_events;
    metrics.native_pressed |= controller.state.buttons & ~old.buttons;
    metrics.native_released |= old.buttons & ~controller.state.buttons;
    if (connected && !was_connected) {
        ++metrics.connects;
        if (metrics.disconnects) ++metrics.reconnects;
    }
    if (!connected && was_connected) ++metrics.disconnects;
}

void ScenePreparePeripherals(SceneAudioHost host) {
    std::lock_guard lock(guard);
    controller.metrics = {};
    controller.metrics.connects = controller.connected;
    controller.active = true;
    controller.observed_packet = controller.state.packet;
    controller.observed_buttons = 0;
    controller.guest_connected = false;
    controller.last_poll = controller.pending_present = 0;
    audio = {};
    audio.host = host;
}

void SceneFinishPeripherals() {
    std::lock_guard lock(guard);
    controller.active = false;
    if (audio.rate) cancel_locked();
    audio.rate = 0;
    audio.header = 0;
    audio.host = {};
}

void SceneAudioStarted(uint64_t ticket) {
    std::lock_guard lock(guard);
    if (ticket != audio.pending) return;
    ++audio.metrics.started;
    audio.metrics.max_submit_to_start_us = std::max(audio.metrics.max_submit_to_start_us, time_us() - audio.submitted_at);
}

void SceneAudioFinished(uint64_t ticket, bool success, bool interrupted) {
    std::lock_guard lock(guard);
    if (ticket != audio.pending || audio.completed) return;
    audio.completed = true;
    if (success) ++audio.metrics.completed;
    else if (interrupted) ++audio.metrics.interrupted;
    else ++audio.metrics.errors;
}

void SceneInputPresented() {
    std::lock_guard lock(guard);
    if (!controller.pending_present) return;
    auto& latency = controller.metrics.max_poll_to_present_us;
    latency = std::max(latency, time_us() - controller.pending_present);
    controller.pending_present = 0;
}

SceneInputMetrics SceneInputSnapshot() { std::lock_guard lock(guard); return controller.metrics; }
SceneAudioMetrics SceneAudioSnapshot() { std::lock_guard lock(guard); return audio.metrics; }

namespace hle {

HLE64("xinput9_1_0.dll", XInputGetState, 2) {
    const auto index = Arg(c, 0), output = Arg(c, 1);
    if (index >= 4 || !access(output, sizeof(PocketInputState), Prot::W)) return POCKET_INVALID;
    if (index) return POCKET_DISCONNECTED;
    std::lock_guard lock(guard);
    apply_completion();
    const uint64_t now = time_us();
    auto& metrics = controller.metrics;
    ++metrics.polls;
    if (controller.last_poll) metrics.max_poll_gap_us = std::max(metrics.max_poll_gap_us, now - controller.last_poll);
    controller.last_poll = now;
    const auto& state = controller.state;
    const uint32_t packets = state.packet - controller.observed_packet;
    if (packets || controller.guest_connected != bool(controller.connected)) {
        ++metrics.changed_packets;
        if (packets > 1) metrics.skipped_packets += packets - 1;
        if (packets && controller.arrival) metrics.max_native_to_poll_us = std::max(metrics.max_native_to_poll_us, now - controller.arrival);
        controller.observed_packet = state.packet;
        controller.pending_present = now;
        controller.guest_connected = controller.connected;
        metrics.pressed |= state.buttons & ~controller.observed_buttons;
        metrics.released |= controller.observed_buttons & ~state.buttons;
        controller.observed_buttons = state.buttons;
    }
    if (!controller.connected) return POCKET_DISCONNECTED;
    metrics.axes |= unsigned(bool(state.lx)) | (unsigned(bool(state.ly)) << 1) |
                    (unsigned(bool(state.rx)) << 2) | (unsigned(bool(state.ry)) << 3);
    metrics.triggers |= unsigned(bool(state.left_trigger)) | (unsigned(bool(state.right_trigger)) << 1);
    std::memcpy(GPtr(output), &state, sizeof state);
    return POCKET_OK;
}

HLE64("xinput9_1_0.dll", XInputGetCapabilities, 3) {
    const auto index = Arg(c, 0), flags = Arg(c, 1), output = Arg(c, 2);
    if (index >= 4 || (flags && flags != 1) || !access(output, 20, Prot::W)) return POCKET_INVALID;
    std::lock_guard lock(guard);
    if (index || !controller.connected) return POCKET_DISCONNECTED;
    std::memset(GPtr(output), 0, 20);
    Wr16(output, 0x0101); // XINPUT_DEVTYPE_GAMEPAD and XINPUT_DEVSUBTYPE_GAMEPAD.
    Wr16(output + 4, 0xF3FF);
    Wr16(output + 6, 0xFFFF);
    for (unsigned offset = 8; offset != 16; offset += 2) Wr16(output + offset, 0x7FFF);
    return POCKET_OK;
}

HLE64("winmm.dll", waveOutOpen, 6) {
    const gaddr output = Arg(c, 0), format = Arg(c, 2);
    if (!access(output, 8, Prot::W) || !access(format, 18, Prot::R) || Arg(c, 3) || Arg(c, 4) || Arg(c, 5)) return mm_invalid;
    Wr64(output, 0);
    const auto rate = Rd32(format + 4);
    if (uint32_t(Arg(c, 1)) != UINT32_MAX || Rd16(format) != 1 || Rd16(format + 2) != 1 ||
        (rate != 16000 && rate != 48000) || Rd32(format + 8) != 2 * rate || Rd16(format + 12) != 2 ||
        Rd16(format + 14) != 16 || Rd16(format + 16)) return wave_bad_format;
    std::lock_guard lock(guard);
    if (audio.rate) return mm_allocated;
    if (!audio.host.play) return mm_error;
    audio.rate = rate;
    ++audio.metrics.opened;
    Wr64(output, wave_handle);
    return 0;
}

HLE64("winmm.dll", waveOutPrepareHeader, 3) {
    std::lock_guard lock(guard);
    if (Arg(c, 0) != wave_handle || !audio.rate) return mm_invalid_handle;
    const auto header = Arg(c, 1);
    if (Arg(c, 2) != wave_header_size || !access(header, wave_header_size, Prot::W) ||
        !access(header, wave_header_size, Prot::R)) return mm_invalid;
    if (audio.header && audio.header != header) return mm_allocated;
    if (Rd32(header + 24) & (4 | 8 | queued)) return mm_invalid;
    audio.header = header;
    Wr32(header + 24, prepared);
    return 0;
}

HLE64("winmm.dll", waveOutWrite, 3) {
    const uint64_t entered = time_us();
    std::lock_guard lock(guard);
    apply_completion();
    if (Arg(c, 0) != wave_handle || !audio.rate) return mm_invalid_handle;
    if (!audio.header || Arg(c, 1) != audio.header || Arg(c, 2) != wave_header_size) return wave_unprepared;
    if (audio.pending) return wave_playing;
    const auto header = audio.header;
    if (!access(header, wave_header_size, Prot::R) || !access(header, wave_header_size, Prot::W)) return mm_invalid;
    const auto bytes = Rd32(header + 8);
    const auto source = Rd64(header);
    if (!bytes || bytes % 2 || bytes > max_sample_bytes || !access(source, bytes, Prot::R)) return mm_invalid;
    Wr32(header + 24, prepared | queued);
    audio.pending = ++ticket_sequence;
    audio.submitted_at = entered;
    ++audio.metrics.submitted;
    audio.metrics.peak_queue = 1;
    audio.host.play(audio.host.context, audio.pending, GPtr(source), bytes, audio.rate);
    audio.metrics.max_enqueue_us = std::max(audio.metrics.max_enqueue_us, time_us() - entered);
    return 0;
}

HLE64("winmm.dll", waveOutReset, 1) {
    std::lock_guard lock(guard);
    if (Arg(c, 0) != wave_handle || !audio.rate) return mm_invalid_handle;
    cancel_locked();
    return 0;
}

HLE64("winmm.dll", waveOutUnprepareHeader, 3) {
    std::lock_guard lock(guard);
    apply_completion();
    if (Arg(c, 0) != wave_handle || !audio.rate) return mm_invalid_handle;
    if (Arg(c, 1) != audio.header || Arg(c, 2) != wave_header_size || !access(audio.header, wave_header_size, Prot::W)) return mm_invalid;
    if (audio.pending) return wave_playing;
    Wr32(audio.header + 24, 0);
    audio.header = 0;
    return 0;
}

HLE64("winmm.dll", waveOutClose, 1) {
    std::lock_guard lock(guard);
    apply_completion();
    if (Arg(c, 0) != wave_handle || !audio.rate) return mm_invalid_handle;
    if (audio.pending) return wave_playing;
    audio.rate = 0;
    audio.header = 0;
    return 0;
}

} // namespace hle
} // namespace recomp
