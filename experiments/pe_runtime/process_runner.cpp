#include "runtime/runtime.h"

#include <cstdio>
#include <filesystem>
#include <string_view>

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    std::string_view mode = argv[2];
    if (mode != "normal" && mode != "reject-init" && mode != "reject-thread") return 2;
    const auto exe = std::filesystem::absolute(argv[1]);
    recomp::GameConfig config{};
    config.id = "pocketleague-fixture";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = exe.filename().string();
    config.exe_base = recomp::kPocketExeBase;
    config.lifted_dlls.push_back({"fixture.dll", recomp::kPocketDllBase});
    config.static_startup = true;
    config.reject_initialization = mode == "reject-init";
    config.reject_worker = mode == "reject-thread";
    int result = recomp::RunProcess(config, exe.string(), exe.parent_path().string(), "");
    std::fprintf(stderr, "PL_RESULT %d\n", result);
    return result;
}
