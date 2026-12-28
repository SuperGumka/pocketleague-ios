#include "runtime/runtime.h"

#include <cstdio>
#include <filesystem>

int main(int argc, char** argv) {
    if (argc != 2) return 2;
    const auto exe = std::filesystem::absolute(argv[1]);
    recomp::GameConfig config{};
    config.id = "pocketleague-scene";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = exe.filename().string();
    config.exe_base = recomp::kPocketExeBase;
    config.static_startup = true;
    const int result = recomp::RunProcess(config, exe.string(), exe.parent_path().string(), "--reference");
    std::fprintf(stderr, "PL_RESULT %d\n", result);
    return result;
}
