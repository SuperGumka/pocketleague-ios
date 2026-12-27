#include <windows.h>

static int attached;

BOOL WINAPI DllMain(HINSTANCE, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) attached = 5;
    return TRUE;
}

extern "C" __declspec(dllexport) int fixture_transform(int value) {
    return value * 3 + attached;
}
