#include <windows.h>
#include <emmintrin.h>
#include <cstdio>
#include <cstdlib>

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
    std::puts("{\"constructor\":11,\"dll\":true,\"tls_process\":1,\"tls_thread\":1,"
              "\"main_tls\":13,\"worker_exit\":0,\"sum\":94,\"score\":47}");
    return 0;
}
