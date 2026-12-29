#include "runtime/runtime.h"

#include <cstdio>
#include <filesystem>
#include <string_view>
#include <array>

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    std::string_view mode = argv[2];
    const auto exe = std::filesystem::absolute(argv[1]);
    if (mode == "validate-image") {
        recomp::GuestMemory memory;
        if (!memory.Reserve(recomp::kArenaBits64)) return 4;
        recomp::PeImage image;
        std::string error;
        const bool ok = image.Load(exe.string(), memory, &error, recomp::kPocketExeBase,
                                   [](const auto&, const auto&) { return recomp::kThunkBase64; });
        const uint64_t committed = memory.committed_bytes();
        const bool released = memory.Release();
        if (!released || (!ok && committed)) return 4;
        std::fprintf(stderr, "PL_IMAGE %s%s\n", ok ? "validated" : "rejected: ", error.c_str());
        return ok ? 0 : 1;
    }
    if (mode != "normal" && mode != "reject-init" && mode != "reject-thread" && mode != "restart-stress") return 2;
    recomp::GameConfig config{};
    config.id = "pocketleague-fixture";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = exe.filename().string();
    config.exe_base = recomp::kPocketExeBase;
    config.lifted_dlls.push_back({"fixture.dll", recomp::kPocketDllBase});
    config.static_startup = true;
    if (mode == "restart-stress") {
        config.restartable = true;
        constexpr std::array statuses{0, 1114, 0, 3};
        const auto exe_path = exe.string(), root = exe.parent_path().string();
        for (unsigned index = 0; index < 100; ++index) {
            const int expected = statuses[index % statuses.size()];
            config.reject_initialization = expected == 1114;
            config.reject_worker = expected == 3;
            std::fprintf(stderr, "PL_RESTART begin %u\n", index + 1);
            const int status = recomp::RunProcess(config, exe_path, root, "");
            std::fprintf(stderr, "PL_RESULT %d\n", status);
            if (!recomp::WaitForProcessWorkers(2000)) return 4;
            const auto cleanup = recomp::ReclaimProcess();
            if (status != expected || !cleanup.released || cleanup.files || cleanup.streams || recomp::g_proc) return 4;
            std::fprintf(stderr, "PL_RESTART reclaimed %zu %zu %llu\n", cleanup.retired_threads, cleanup.retired_modules,
                         static_cast<unsigned long long>(cleanup.committed_bytes));
        }
        return 0;
    }
    config.reject_initialization = mode == "reject-init";
    config.reject_worker = mode == "reject-thread";
    int result = recomp::RunProcess(config, exe.string(), exe.parent_path().string(), "");
    std::fprintf(stderr, "PL_RESULT %d\n", result);
    return result;
}
