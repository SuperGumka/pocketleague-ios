#include <windows.h>
#include <emmintrin.h>
#include <cstdio>
#include <cstdlib>
#include <cwchar>

extern "C" __declspec(dllimport) int fixture_transform(int);

static volatile int constructor_value;
struct Initialize {
    Initialize() { constructor_value = 11; }
};
static Initialize initialization;

static thread_local int thread_value = 7;
static volatile LONG process_callbacks, thread_callbacks;
static void NTAPI fixture_tls(PVOID, DWORD reason, PVOID) {
    if (reason == DLL_PROCESS_ATTACH) InterlockedIncrement(&process_callbacks);
    if (reason == DLL_THREAD_ATTACH) InterlockedIncrement(&thread_callbacks);
}
extern "C" {
__attribute__((section(".CRT$XLB"), used))
PIMAGE_TLS_CALLBACK fixture_callback = fixture_tls;
}

static DWORD WINAPI worker(LPVOID event) {
    if (thread_value != 7) return 1;
    thread_value = 19;
    return SetEvent(event) ? 0 : 2;
}

static bool module_services() {
    HMODULE loaded = LoadLibraryExW(L"fixture.dll", nullptr, 0);
    if (!loaded || GetModuleHandleW(L"FIXTURE.DLL") != loaded) return false;
    FARPROC named = GetProcAddress(loaded, "fixture_transform");
    FARPROC ordinal = GetProcAddress(loaded, MAKEINTRESOURCEA(1));
    if (!named || named != ordinal || reinterpret_cast<int (*)(int)>(named)(3) != 14) return false;
    HMODULE from_address = nullptr;
    if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCWSTR>(named), &from_address) || from_address != loaded) return false;
    wchar_t file[260]{};
    const DWORD length = GetModuleFileNameW(loaded, file, 260);
    if (length < 11 || length >= 260 || std::wcscmp(file + length - 11, L"fixture.dll")) return false;
    wchar_t short_name[2]{};
    if (GetModuleFileNameW(loaded, short_name, 2) != 2 || GetLastError() != ERROR_INSUFFICIENT_BUFFER || short_name[1]) return false;
    if (GetProcAddress(loaded, "pocket_expected_missing") || GetLastError() != ERROR_PROC_NOT_FOUND) return false;
    if (LoadLibraryW(L"pocket_expected_missing.dll") || GetLastError() != ERROR_MOD_NOT_FOUND) return false;
    return FreeLibrary(loaded) && GetModuleHandleW(L"fixture.dll") == loaded;
}

static bool memory_services() {
    constexpr SIZE_T page = 4096, reservation = 65536;
    auto* range = static_cast<unsigned char*>(VirtualAlloc(nullptr, reservation, MEM_RESERVE, PAGE_READWRITE));
    if (!range) return false;
    MEMORY_BASIC_INFORMATION info{};
    bool ok = VirtualQuery(range, &info, sizeof info) == sizeof info && info.State == MEM_RESERVE &&
              VirtualAlloc(range + 3, 17, MEM_COMMIT, PAGE_READWRITE) == range;
    if (ok) {
        range[3] = 51;
        DWORD previous = 0;
        ok = VirtualProtect(range, page, PAGE_READONLY, &previous) && previous == PAGE_READWRITE &&
             VirtualQuery(range, &info, sizeof info) == sizeof info && info.Protect == PAGE_READONLY && range[3] == 51 &&
             !VirtualFree(range, page, MEM_RELEASE) && GetLastError() == ERROR_INVALID_PARAMETER &&
             VirtualFree(range, page, MEM_DECOMMIT) && VirtualAlloc(range, page, MEM_COMMIT, PAGE_READWRITE) == range &&
             range[3] == 0;
    }
    if (!VirtualFree(range, 0, MEM_RELEASE) || !ok) return false;
    HANDLE heap = HeapCreate(0, 0, 0);
    if (!heap || heap == GetProcessHeap()) return false;
    void* block = HeapAlloc(heap, HEAP_ZERO_MEMORY, 41);
    ok = block && HeapSize(heap, 0, block) >= 41 && HeapFree(heap, 0, block);
    return HeapDestroy(heap) && ok;
}

static bool process_environment() {
    if (!GetCurrentProcessId() || !GetCurrentThreadId() || !GetCommandLineW() || !GetCommandLineA()) return false;
    if (!SetEnvironmentVariableW(L"PocketFixtureTemp", L"ready")) return false;
    wchar_t value[6]{};
    char narrow[6]{};
    const bool valid = GetEnvironmentVariableW(L"POCKETFIXTURETEMP", nullptr, 0) == 6 &&
        GetEnvironmentVariableW(L"pocketfixturetemp", value, 6) == 5 && !std::wcscmp(value, L"ready") &&
        GetEnvironmentVariableA("PocketFixtureTemp", narrow, 6) == 5 && narrow[0] == 'r';
    if (!SetEnvironmentVariableW(L"PocketFixtureTemp", nullptr) || !valid) return false;
    return GetEnvironmentVariableW(L"PocketFixtureTemp", value, 6) == 0 && GetLastError() == ERROR_ENVVAR_NOT_FOUND;
}

int main() {
    if (constructor_value != 11 || process_callbacks != 1 || thread_value != 7) return 1;
    thread_value = 13;
    HANDLE event = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!event) return 2;
    HANDLE thread = CreateThread(nullptr, 0, worker, event, 0, nullptr);
    if (!thread) { CloseHandle(event); return 3; }
    DWORD signaled = WaitForSingleObject(event, 5000);
    DWORD joined = WaitForSingleObject(thread, 5000);
    DWORD worker_exit = 1;
    if (joined == WAIT_OBJECT_0) GetExitCodeThread(thread, &worker_exit);
    CloseHandle(thread);
    CloseHandle(event);
    if (signaled != WAIT_OBJECT_0 || joined != WAIT_OBJECT_0 || worker_exit ||
        thread_callbacks != 1 || thread_value != 13) return 4;

    auto *values = static_cast<int *>(std::malloc(4 * sizeof(int)));
    if (!values) return 5;
    int (*volatile transform)(int) = fixture_transform;
    for (int i = 0; i < 4; ++i) values[i] = transform(i + 1);
    __m128i vector = _mm_loadu_si128(reinterpret_cast<const __m128i *>(values));
    vector = _mm_add_epi32(vector, _mm_set1_epi32(constructor_value));
    _mm_storeu_si128(reinterpret_cast<__m128i *>(values), vector);
    int sum = values[0] + values[1] + values[2] + values[3];
    std::free(values);

    FILE *file = std::tmpfile();
    if (!file) return 6;
    int retrieved = 0;
    bool ok = std::fwrite(&sum, sizeof sum, 1, file) == 1 &&
              std::fseek(file, 0, SEEK_SET) == 0 &&
              std::fread(&retrieved, sizeof retrieved, 1, file) == 1;
    int closed = std::fclose(file);
    volatile double scale = 0.5;
    double score = retrieved * scale;
    if (!ok || closed || retrieved != 94 || score != 47.0) return 7;
    if (!module_services()) return 8;
    if (!memory_services()) return 9;
    if (!process_environment()) return 10;
    std::puts("{\"constructor\":11,\"dll\":true,\"tls_process\":1,\"tls_thread\":1,"
              "\"main_tls\":13,\"worker_exit\":0,\"sum\":94,\"score\":47}");
    return 0;
}
