#define RECOMP_LIFT_X64 1
#include "runtime/lifted.h"

extern "C" int pocket_experimental_leaf(uint64_t guest_va) {
    if (recomp::kLiftedFunctionCount != 1 ||
        recomp::kLiftedFunctions[0].va != guest_va) return -1;
    recomp::Ctx state{};
    state.rsp = 0x1000;
    recomp::kLiftedFunctions[0].fn(state);
    return state.rsp == 0x1008 && state.rax == 42 ? 42 : -2;
}

int main() {
    if (recomp::kLiftedFunctionCount != 1) return 1;
    auto entry = recomp::kLiftedFunctions[0].va;
    return pocket_experimental_leaf(entry) == 42 &&
           pocket_experimental_leaf(entry + 1) == -1 ? 0 : 2;
}
