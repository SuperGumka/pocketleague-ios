#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cwchar>
#include <map>
#include <string>
#include <vector>

namespace {

struct Target {
    bool dll;
    bool entry;
    uintptr_t rva;
    BYTE original = 0;
};

struct Trace {
    HANDLE process = nullptr;
    std::map<DWORD, HANDLE> threads;
    std::vector<Target> targets;
    DWORD stepping_thread = 0;
    uintptr_t stepping_address = 0;
    uintptr_t exe_base = 0;
    uintptr_t dll_base = 0;
    DWORD exe_size = 0;
    DWORD dll_size = 0;
    bool initial_breakpoint = false;
};

[[noreturn]] void fail(const char* operation) {
    std::fprintf(stderr, "PL_TRACE_ERROR %s (%lu)\n", operation, GetLastError());
    std::exit(2);
}

void write_byte(HANDLE process, uintptr_t address, BYTE value) {
    auto* pointer = reinterpret_cast<void*>(address);
    if (!WriteProcessMemory(process, pointer, &value, sizeof(value), nullptr) ||
        !FlushInstructionCache(process, pointer, sizeof(value))) fail("write trace breakpoint");
}

template <typename T>
T read_value(HANDLE process, uintptr_t address) {
    T value{};
    if (!ReadProcessMemory(process, reinterpret_cast<void*>(address), &value, sizeof(value), nullptr))
        fail("read traced guest memory");
    return value;
}

DWORD image_size(HANDLE process, uintptr_t base) {
    auto dos = read_value<IMAGE_DOS_HEADER>(process, base);
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew < sizeof(dos)) fail("read fixture DOS header");
    auto pe = read_value<IMAGE_NT_HEADERS64>(process, base + dos.e_lfanew);
    if (pe.Signature != IMAGE_NT_SIGNATURE || pe.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        fail("read fixture PE32+ header");
    return pe.OptionalHeader.SizeOfImage;
}

bool is_fixture_dll(HANDLE file) {
    if (!file) return false;
    wchar_t path[32768];
    DWORD length = GetFinalPathNameByHandleW(file, path, ARRAYSIZE(path), FILE_NAME_OPENED);
    if (!length || length >= ARRAYSIZE(path)) return false;
    const wchar_t* name = std::wcsrchr(path, L'\\');
    return name && _wcsicmp(name + 1, L"fixture.dll") == 0;
}

void set_breakpoints(Trace& trace, uintptr_t base, bool dll) {
    for (Target& target : trace.targets) {
        if (target.dll != dll) continue;
        const uintptr_t address = base + target.rva;
        target.original = read_value<BYTE>(trace.process, address);
        write_byte(trace.process, address, 0xcc);
    }
}

DWORD exception(Trace& trace, const DEBUG_EVENT& event) {
    const auto& record = event.u.Exception.ExceptionRecord;
    const DWORD thread_id = event.dwThreadId;
    if (record.ExceptionCode == EXCEPTION_SINGLE_STEP && thread_id == trace.stepping_thread) {
        write_byte(trace.process, trace.stepping_address, 0xcc);
        trace.stepping_thread = 0;
        for (const auto& [id, thread] : trace.threads)
            if (id != thread_id && ResumeThread(thread) == DWORD(-1)) fail("resume guest thread");
        return DBG_CONTINUE;
    }
    if (record.ExceptionCode != EXCEPTION_BREAKPOINT) return DBG_EXCEPTION_NOT_HANDLED;
    const auto address = reinterpret_cast<uintptr_t>(record.ExceptionAddress);
    for (Target& target : trace.targets) {
        const auto base = target.dll ? trace.dll_base : trace.exe_base;
        if (!base || base + target.rva != address) continue;
        if (trace.stepping_thread) fail("overlapping breakpoint");
        HANDLE thread = trace.threads.at(thread_id);
        CONTEXT context{};
        context.ContextFlags = CONTEXT_CONTROL | CONTEXT_INTEGER;
        if (!GetThreadContext(thread, &context)) fail("read guest callback registers");
        const auto caller = read_value<uintptr_t>(trace.process, context.Rsp);
        const bool crt_call = caller - trace.exe_base < trace.exe_size || caller - trace.dll_base < trace.dll_size;
        const char* kind = target.entry ? "PL_DLL" : crt_call ? "PL_CRT_TLS" : "PL_TLS";
        std::fprintf(stderr, "%s %s %llu %lu %llx %llx %llx\n",
                     kind, target.dll ? "fixture.dll" : "fixture.exe",
                     context.Rdx, thread_id, context.Rcx, (unsigned long long)address, context.R8);
        for (const auto& [id, other] : trace.threads)
            if (id != thread_id && SuspendThread(other) == DWORD(-1)) fail("pause guest thread");
        write_byte(trace.process, address, target.original);
        context.Rip = address;
        context.EFlags |= 0x100;
        if (!SetThreadContext(thread, &context)) fail("step guest callback");
        trace.stepping_thread = thread_id;
        trace.stepping_address = address;
        return DBG_CONTINUE;
    }
    if (trace.initial_breakpoint) return DBG_EXCEPTION_NOT_HANDLED;
    trace.initial_breakpoint = true;
    return DBG_CONTINUE;
}

}  // namespace

int wmain(int argc, wchar_t** argv) {
    if (argc != 8) return 2;
    Trace trace;
    for (int i = 2; i < argc; ++i) {
        wchar_t* end = nullptr;
        const uintptr_t rva = std::wcstoull(argv[i], &end, 16);
        if (!rva || *end) return 2;
        trace.targets.push_back({i >= 5, i == 7, rva});
    }
    STARTUPINFOW startup{};
    startup.cb = sizeof(startup);
    PROCESS_INFORMATION process{};
    if (!CreateProcessW(argv[1], nullptr, nullptr, nullptr, TRUE, DEBUG_ONLY_THIS_PROCESS,
                        nullptr, nullptr, &startup, &process)) fail("start original fixture");
    CloseHandle(process.hThread);
    CloseHandle(process.hProcess);
    while (true) {
        DEBUG_EVENT event{};
        if (!WaitForDebugEvent(&event, 20000)) fail("wait for fixture trace event");
        DWORD status = DBG_CONTINUE;
        switch (event.dwDebugEventCode) {
        case CREATE_PROCESS_DEBUG_EVENT:
            trace.process = event.u.CreateProcessInfo.hProcess;
            trace.exe_base = reinterpret_cast<uintptr_t>(event.u.CreateProcessInfo.lpBaseOfImage);
            trace.exe_size = image_size(trace.process, trace.exe_base);
            trace.threads.emplace(event.dwThreadId, event.u.CreateProcessInfo.hThread);
            set_breakpoints(trace, trace.exe_base, false);
            if (event.u.CreateProcessInfo.hFile) CloseHandle(event.u.CreateProcessInfo.hFile);
            break;
        case LOAD_DLL_DEBUG_EVENT:
            if (is_fixture_dll(event.u.LoadDll.hFile)) {
                trace.dll_base = reinterpret_cast<uintptr_t>(event.u.LoadDll.lpBaseOfDll);
                trace.dll_size = image_size(trace.process, trace.dll_base);
                set_breakpoints(trace, trace.dll_base, true);
            }
            if (event.u.LoadDll.hFile) CloseHandle(event.u.LoadDll.hFile);
            break;
        case CREATE_THREAD_DEBUG_EVENT:
            trace.threads.emplace(event.dwThreadId, event.u.CreateThread.hThread);
            break;
        case EXIT_THREAD_DEBUG_EVENT:
            trace.threads.erase(event.dwThreadId);
            break;
        case EXCEPTION_DEBUG_EVENT:
            status = exception(trace, event);
            break;
        case EXIT_PROCESS_DEBUG_EVENT:
            if (!ContinueDebugEvent(event.dwProcessId, event.dwThreadId, status)) fail("finish fixture trace");
            if (!trace.dll_base) fail("locate fixture DLL");
            std::fprintf(stderr, "PL_RESULT %lu\n", event.u.ExitProcess.dwExitCode);
            return int(event.u.ExitProcess.dwExitCode);
        default:
            break;
        }
        if (!ContinueDebugEvent(event.dwProcessId, event.dwThreadId, status)) fail("continue fixture trace");
    }
}
