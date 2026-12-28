#include "runtime/runtime.h"

#include <cstdio>
#include <filesystem>
#include <string_view>

int main(int argc, char** argv) {
    const bool stream = argc == 3 && std::string_view(argv[2]) == "--stream-check";
    if (argc != 2 && !stream) return 2;
    const auto exe = std::filesystem::absolute(argv[1]);
    recomp::GameConfig config{};
    config.id = "pocketleague-scene";
    config.guest_dir = "C:\\PocketFixture";
    config.exe_name = exe.filename().string();
    config.exe_base = recomp::kPocketExeBase;
    config.static_startup = true;
    config.restartable = stream;
    const int result = recomp::RunProcess(config, exe.string(), exe.parent_path().string(), stream ? "--stream-check" : "--reference");
    std::fprintf(stderr, "PL_RESULT %d\n", result);
    if (stream && (!recomp::WaitForProcessWorkers(2000) || !recomp::ReclaimProcess().released)) return 4;
    return result;
}
